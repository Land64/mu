"""
UI related capabilities for the text editor widget embedded in each tab in Mu.

Copyright (c) 2015-2017 Nicholas H.Tollervey and others (see the AUTHORS file).

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""
import keyword
import os
import re
import logging
import os.path
from collections import defaultdict
from PyQt5.Qsci import (
    QsciScintilla,
    QsciLexerPython,
    QsciLexerHTML,
    QsciLexerCSS,
)
from PyQt5.QtCore import (
    Qt,
    QObject,
    QPoint,
    QRunnable,
    QThreadPool,
    QTimer,
    pyqtSignal,
)
from PyQt5.QtWidgets import (
    QApplication,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)
from mu.interface.completion import (
    document_words,
    format_signature_html,
    get_completions,
    get_signatures,
    should_apply_result,
)
from mu.interface.themes import Font, DayTheme
from mu.logic import NEWLINE


# Regular Expression for valid individual code 'words'
RE_VALID_WORD = re.compile(r"^\w+$")


logger = logging.getLogger(__name__)


class PythonLexer(QsciLexerPython):
    """
    A Python specific "lexer" that's used to identify keywords of the Python
    language so the editor can do syntax highlighting.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setHighlightSubidentifiers(False)

    def keywords(self, flag):
        """
        Returns a list of Python keywords.
        """
        if flag == 1:
            kws = keyword.kwlist + ["self", "cls"]
        elif flag == 2:
            kws = __builtins__.keys()
        else:
            return None
        return " ".join(kws)


class CssLexer(QsciLexerCSS):
    """
    Fixes problems with comments in CSS.
    """

    def description(self, style):
        """
        Ensures "Comment" is returned when the lexer encounters a comment (this
        is due to a bug in the base class, for which this is a work around).
        """
        if style == QsciLexerCSS.Comment:
            return "Comment"
        return super().description(style)


class _CompletionBridge(QObject):
    """
    Carries completion/signature results from worker threads back to
    the editor widget (which lives on the GUI thread).
    """

    completions_ready = pyqtSignal(int, object)
    signature_ready = pyqtSignal(int, object)


class _CompletionRunnable(QRunnable):
    """
    Runs a completion engine call off the UI thread and emits the
    result, tagged with its request generation, via the bridge.
    """

    def __init__(self, generation, func, args, bridge, is_signature=False):
        super().__init__()
        self._generation = generation
        self._func = func
        self._args = args
        self._bridge = bridge
        self._is_signature = is_signature

    def run(self):
        try:
            result = self._func(*self._args)
        except Exception:
            result = None if self._is_signature else []
        if self._is_signature:
            self._bridge.signature_ready.emit(self._generation, result)
        else:
            self._bridge.completions_ready.emit(self._generation, result)


class EditorPane(QsciScintilla):
    """
    Represents the text editor.
    """

    # Signal fired when a script or hex is dropped on this editor.
    open_file = pyqtSignal(str)
    # Signal fired when a context menu is requested.
    context_menu = pyqtSignal()

    def __init__(self, path, text, newline=NEWLINE):
        super().__init__()
        self.setUtf8(True)
        self.path = path
        self.setText(text)
        self.newline = newline
        self.check_indicators = {  # IDs are arbitrary
            "error": {"id": 19, "markers": {}},
            "style": {"id": 20, "markers": {}},
        }
        self.search_indicators = {"selection": {"id": 21, "positions": []}}
        self.DEBUG_INDICATOR = 22  # Arbitrary
        self.BREAKPOINT_MARKER = 23  # Arbitrary
        self.previous_selection = {
            "line_start": 0,
            "col_start": 0,
            "line_end": 0,
            "col_end": 0,
        }
        if self.path:
            if self.path.endswith(".css"):
                self.lexer = CssLexer()
            elif self.path.endswith(".html") or self.path.endswith(".htm"):
                self.lexer = QsciLexerHTML()
                self.lexer.setDjangoTemplates(True)
            else:
                self.lexer = PythonLexer()
        else:
            self.lexer = PythonLexer()
        # Jedi completion state (see mu.interface.completion).
        self.completion_engine = get_completions
        self.signature_engine = get_signatures
        self._completion_mode = "python"
        self._venv_root = None
        self._completion_generation = 0
        self._signature_generation = 0
        self._completion_items = []
        self._displayed_completion_items = []
        self._suppressed_word = None
        self._current_signature = None
        self._last_completion_request = None
        self._completion_bridge = _CompletionBridge()
        self._completion_bridge.completions_ready.connect(
            self._apply_completions
        )
        self._completion_bridge.signature_ready.connect(self._apply_signature)
        self._debounce = QTimer()
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(100)
        self._debounce.timeout.connect(self._schedule_completion)
        self._signature_debounce = QTimer()
        self._signature_debounce.setSingleShot(True)
        self._signature_debounce.setInterval(200)
        self._signature_debounce.timeout.connect(self._schedule_signature)
        self._completion_popup = None
        self._completion_list = None
        self._completion_doc = None
        self.has_annotations = False
        self.setModified(False)
        self.breakpoint_handles = set()
        self.configure()

    def contextMenuEvent(self, event):
        """
        A context menu (right click) has been actioned.
        """
        self.context_menu.emit()

    def wheelEvent(self, event):
        """
        Stops QScintilla from doing the wrong sort of zoom handling.
        """
        if not QApplication.keyboardModifiers():
            super().wheelEvent(event)

    def dropEvent(self, event):
        """
        Run by Qt when *something* is dropped on this editor
        """

        # Does the drag event have any urls?
        # Files are transferred as a url (by path not value)
        if event.mimeData().hasUrls():
            # Qt doesn't seem to have an 'open' action,
            # this seems the most appropriate
            event.setDropAction(Qt.CopyAction)
            # Valid links
            links = []
            # Iterate over each of the urls attached to the event
            for url in event.mimeData().urls():
                # Check the url is to a local file
                # (not a webpage for example)
                if url.isLocalFile():
                    # Grab a 'real' path from the url
                    path = url.toLocalFile()
                    # Add it to the list of valid links
                    links.append(path)

            # Did we get any?
            if len(links) > 0:
                # Only accept now we actually know we can do
                # something with the drop event
                event.accept()
                for link in links:
                    # Start bubbling an open file request
                    self.open_file.emit(link)

        # If the event wasn't handled let QsciScintilla have a go
        if not event.isAccepted():
            super().dropEvent(event)

    def configure(self):
        """
        Set up the editor component.
        """
        # Font information
        font = Font().load()
        self.setFont(font)
        # Generic editor settings
        self.setUtf8(True)
        self.setAutoIndent(True)
        self.setIndentationsUseTabs(False)
        self.setIndentationWidth(4)
        self.setIndentationGuides(True)
        self.setBackspaceUnindents(True)
        self.setTabWidth(4)
        self.setEdgeColumn(79)
        self.setMarginLineNumbers(0, True)
        self.setMarginWidth(0, 50)
        self.setBraceMatching(QsciScintilla.SloppyBraceMatch)
        self.SendScintilla(QsciScintilla.SCI_SETHSCROLLBAR, 0)
        self.set_theme()
        # Markers and indicators
        self.setMarginSensitivity(0, True)
        self.markerDefine(self.Circle, self.BREAKPOINT_MARKER)
        self.setMarginSensitivity(1, True)
        # Additional dummy margin to prevent accidental breakpoint toggles when
        # trying to position the edit cursor to the left of the first column,
        # using the mouse and not being 100% accurate. This margin needs to be
        # set with "sensitivity on": otherwise clicking it would select the
        # whole text line, per QsciScintilla's behaviour. It is up to the
        # click handler to ignore clicks on this margin: self.connect_margin.
        self.setMarginWidth(4, 8)
        self.setMarginSensitivity(4, True)
        # Indicators
        self.setIndicatorDrawUnder(True)
        for type_ in self.check_indicators:
            self.indicatorDefine(
                self.SquiggleIndicator, self.check_indicators[type_]["id"]
            )
        for type_ in self.search_indicators:
            self.indicatorDefine(
                self.StraightBoxIndicator, self.search_indicators[type_]["id"]
            )
        self.indicatorDefine(self.FullBoxIndicator, self.DEBUG_INDICATOR)
        self.setAnnotationDisplay(self.AnnotationBoxed)
        self.selectionChanged.connect(self.selection_change_listener)
        self.set_zoom()

    def connect_margin(self, func):
        """
        Connect clicking the margin to the passed in handler function, via a
        filtering handler that ignores clicks on margin 4.
        """
        # Margin 4 motivation in self.configure comments.
        def func_ignoring_margin_4(margin, line, modifiers):
            if margin != 4:
                func(margin, line, modifiers)

        self.marginClicked.connect(func_ignoring_margin_4)

    def set_theme(self, theme=DayTheme):
        """
        Connect the theme to a lexer and return the lexer for the editor to
        apply to the script text.
        """
        theme.apply_to(self.lexer)
        self.lexer.setDefaultPaper(theme.Paper)
        self.setCaretForegroundColor(theme.Caret)
        self.setIndicatorForegroundColor(
            theme.IndicatorError, self.check_indicators["error"]["id"]
        )
        self.setIndicatorForegroundColor(
            theme.IndicatorStyle, self.check_indicators["style"]["id"]
        )
        self.setIndicatorForegroundColor(
            theme.DebugStyle, self.DEBUG_INDICATOR
        )
        for type_ in self.search_indicators:
            self.setIndicatorForegroundColor(
                theme.IndicatorWordMatch, self.search_indicators[type_]["id"]
            )
        self.setMarkerBackgroundColor(
            theme.BreakpointMarker, self.BREAKPOINT_MARKER
        )
        # QScintilla's builtin completion is replaced by the Jedi
        # completion popup (see mu.interface.completion).
        self.setAutoCompletionSource(QsciScintilla.AcsNone)
        self.setLexer(self.lexer)
        self.setMarginsBackgroundColor(theme.Margin)
        self.setMarginsForegroundColor(theme.Caret)
        self.setMatchedBraceBackgroundColor(theme.BraceBackground)
        self.setMatchedBraceForegroundColor(theme.BraceForeground)
        self.setUnmatchedBraceBackgroundColor(theme.UnmatchedBraceBackground)
        self.setUnmatchedBraceForegroundColor(theme.UnmatchedBraceForeground)

    def set_completion_context(self, mode, venv_root=None):
        """
        Tell the Jedi completion engine which mode context (and venv,
        if any) completions should be computed against.
        """
        self._completion_mode = mode
        self._venv_root = venv_root

    def _identifier_before_cursor(self, line_text, column):
        """Return (identifier, preceded_by_dot) ending at column."""
        match = re.search(r"[A-Za-z_][A-Za-z0-9_]*$", line_text[:column])
        if not match:
            return "", False
        before = line_text[match.start() - 1] if match.start() > 0 else ""
        return match.group(0), before == "."

    def _current_word_key(self):
        """(line, start_column) identifying the word at the cursor."""
        line, column = self.getCursorPosition()
        identifier, _ = self._identifier_before_cursor(
            self.text(line), column
        )
        return (line, column - len(identifier))

    def _dismiss_completions(self):
        """
        Dismiss the popup for the current word: invalidate pending
        results, stop the debounce timer, and suppress automatic
        retriggering until the cursor starts a different word.
        """
        self._suppressed_word = self._current_word_key()
        self._completion_generation += 1
        self._debounce.stop()
        self.hide_completions()

    def _inside_call_at_cursor(self):
        """
        Simple backwards paren scan over the whole document text
        before the cursor: is the cursor inside a call's parens?
        (String/comment contents are not treated specially.)
        """
        line, column = self.getCursorPosition()
        pos = self.positionFromLineIndex(line, column)
        depth = 0
        for char in reversed(self.text()[:pos]):
            if char == ")":
                depth += 1
            elif char == "(":
                if depth == 0:
                    return True
                depth -= 1
        return False

    def keyPressEvent(self, event):
        """
        While the completion popup is visible, Up/Down navigate, Tab
        accepts, and Enter/Esc dismiss. Otherwise let QScintilla
        handle the key first (existing behaviour), then schedule
        Jedi completion/signature requests triggered by the key just
        typed.
        """
        if self._completion_popup_visible():
            key = event.key()
            if key in (Qt.Key_Up, Qt.Key_Down):
                row = self._completion_list.currentRow()
                row += 1 if key == Qt.Key_Down else -1
                row = max(0, min(row, self._completion_list.count() - 1))
                self._completion_list.setCurrentRow(row)
                event.accept()
                return
            if key == Qt.Key_Tab:
                if 0 <= self._completion_list.currentRow() < len(
                    self._displayed_completion_items
                ):
                    item = self._displayed_completion_items[
                        self._completion_list.currentRow()
                    ]
                    self.accept_completion_item(item)
                event.accept()
                return
            if key in (Qt.Key_Return, Qt.Key_Enter):
                # Enter must insert a newline: dismiss the popup
                # (invalidating any pending result) and fall through
                # to normal editor handling below.
                self._dismiss_completions()
            if key == Qt.Key_Escape:
                self._dismiss_completions()
                event.accept()
                return
            if key in (
                Qt.Key_Left,
                Qt.Key_Right,
                Qt.Key_Home,
                Qt.Key_End,
                Qt.Key_PageUp,
                Qt.Key_PageDown,
            ):
                self.hide_completions()
        super().keyPressEvent(event)
        if (
            event.key() == Qt.Key_Space
            and event.modifiers() & Qt.ControlModifier
        ):
            self._schedule_completion()
            return
        text = event.text()
        line, column = self.getCursorPosition()
        line_text = self.text(line)
        identifier, _after_dot = self._identifier_before_cursor(
            line_text, column
        )
        word_key = (line, column - len(identifier))
        suppressed = word_key == self._suppressed_word
        if text == ".":
            # A dot starts a new member-completion context.
            if not suppressed:
                self._debounce.start(0)
        elif event.key() == Qt.Key_Backspace:
            if self._completion_popup_visible():
                self._filter_local_completions(identifier)
            elif identifier and len(identifier) == 1 and not suppressed:
                self._debounce.start()
        elif text and (text[-1].isalnum() or text[-1] == "_"):
            if self._completion_popup_visible():
                # Later keys in the same word only filter locally.
                self._filter_local_completions(identifier)
            elif identifier and len(identifier) == 1 and not suppressed:
                # First key of a word: ask Jedi once. Further keys
                # (len > 1) never re-query while in the same word.
                self._debounce.start()
        if text or event.key() in (Qt.Key_Backspace, Qt.Key_Delete):
            # Refresh signature help while inside a call (including
            # multi-line calls); also re-check when a signature is
            # showing so leaving the call hides it via a None result.
            if self._inside_call_at_cursor() or (
                self._current_signature is not None
            ):
                self._signature_debounce.start()

    def _schedule_completion(self):
        """Ask the completion engine (in a worker thread) for items."""
        self._completion_generation += 1
        generation = self._completion_generation
        line, column = self.getCursorPosition()
        code = self.text()
        identifier, _ = self._identifier_before_cursor(
            self.text(line), column
        )
        self._last_completion_request = (code, identifier)
        runnable = _CompletionRunnable(
            generation,
            self.completion_engine,
            (
                code,
                self.path,
                line + 1,
                column,
                self._completion_mode,
                self._venv_root,
            ),
            self._completion_bridge,
        )
        QThreadPool.globalInstance().start(runnable)

    def _schedule_signature(self):
        """Ask the engine (in a worker thread) for signature help."""
        self._signature_generation += 1
        generation = self._signature_generation
        line, column = self.getCursorPosition()
        runnable = _CompletionRunnable(
            generation,
            self.signature_engine,
            (
                self.text(),
                self.path,
                line + 1,
                column,
                self._completion_mode,
                self._venv_root,
            ),
            self._completion_bridge,
            is_signature=True,
        )
        QThreadPool.globalInstance().start(runnable)

    def _apply_completions(self, generation, items):
        """
        Apply a worker's completion result if it is still current;
        fall back to document words when Jedi returned nothing.
        """
        if not should_apply_result(generation, self._completion_generation):
            return
        if not items and self._last_completion_request:
            code, prefix = self._last_completion_request
            items = document_words(code, prefix)
        self._completion_items = list(items or [])
        show = getattr(self, "show_completions", None)
        if callable(show):
            show(self._completion_items)

    def _apply_signature(self, generation, info):
        """Apply a worker's signature result if it is still current."""
        if not should_apply_result(generation, self._signature_generation):
            return
        self._current_signature = info
        show = getattr(self, "show_signature", None)
        if callable(show):
            show(info)

    def _completion_popup_visible(self):
        return (
            self._completion_popup is not None
            and self._completion_popup.isVisible()
        )

    def _ensure_completion_popup(self):
        """Create the completion popup widget on first use."""
        if self._completion_popup is not None:
            return
        popup = QWidget(self)
        layout = QVBoxLayout(popup)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._completion_list = QListWidget(popup)
        self._completion_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAlwaysOff
        )
        self._completion_list.currentRowChanged.connect(
            self._update_completion_doc
        )
        self._completion_list.itemClicked.connect(
            self._on_completion_item_activated
        )
        self._completion_list.itemDoubleClicked.connect(
            self._on_completion_item_activated
        )
        layout.addWidget(self._completion_list)
        self._completion_doc = QLabel(popup)
        self._completion_doc.setWordWrap(True)
        self._completion_doc.setMaximumHeight(110)
        layout.addWidget(self._completion_doc)
        popup.setLayout(layout)
        popup.hide()
        self._completion_popup = popup

    def _on_completion_item_activated(self, list_item):
        row = self._completion_list.row(list_item)
        if 0 <= row < len(self._displayed_completion_items):
            self.accept_completion_item(
                self._displayed_completion_items[row]
            )

    def _update_completion_doc(self, row):
        """Refresh the doc pane for the currently highlighted item."""
        if not (0 <= row < len(self._displayed_completion_items)):
            self._completion_doc.setText("")
            self._completion_doc.hide()
            return
        item = self._displayed_completion_items[row]
        heading = item.signature or item.description or ""
        doc = (item.docstring or "").strip().split("\n\n")[0].strip()
        text = heading
        if doc and doc != heading:
            text = "{}\n\n{}".format(heading, doc) if heading else doc
        if len(text) > 400:
            text = text[:397] + "..."
        self._completion_doc.setText(text)
        self._completion_doc.setVisible(bool(text))

    def _populate_completion_list(self, displayed):
        """Rebuild the popup list from the displayed items."""
        self._displayed_completion_items = list(displayed)
        self._completion_list.clear()
        for item in self._displayed_completion_items:
            label = item.name
            if item.kind:
                label = "{}   ({})".format(item.name, item.kind)
            self._completion_list.addItem(QListWidgetItem(label))
        if self._displayed_completion_items:
            self._completion_list.setCurrentRow(0)
            self._update_completion_doc(0)
        else:
            self._update_completion_doc(-1)

    def _filter_local_completions(self, prefix):
        """
        Filter the current full result set by prefix locally,
        without asking Jedi again (the first-key-only rule).
        """
        lowered = prefix.lower()
        displayed = [
            item
            for item in self._completion_items
            if item.name.lower().startswith(lowered)
        ]
        self._populate_completion_list(displayed)
        if displayed:
            self._completion_popup.show()
            self._completion_popup.raise_()
        else:
            self.hide_completions()

    def _cursor_widget_position(self):
        """Pixel position of the cursor within this editor widget."""
        line, column = self.getCursorPosition()
        pos = self.positionFromLineIndex(line, column)
        x = self.SendScintilla(
            QsciScintilla.SCI_POINTXFROMPOSITION, 0, pos
        )
        y = self.SendScintilla(
            QsciScintilla.SCI_POINTYFROMPOSITION, 0, pos
        )
        return x, y

    def show_completions(self, items):
        """Show the completion popup for items at the cursor."""
        self._completion_items = list(items or [])
        self._suppressed_word = None
        if not self._completion_items:
            self.hide_completions()
            return
        QToolTip.hideText()
        self._ensure_completion_popup()
        self._populate_completion_list(self._completion_items)
        popup = self._completion_popup
        row_height = max(18, self.fontMetrics().height())
        self._completion_list.setMaximumHeight(row_height * 10 + 4)
        x, y = self._cursor_widget_position()
        popup_width = max(320, self._completion_list.sizeHint().width())
        popup_width = min(popup_width, max(200, self.width()))
        popup_height = (
            min(
                row_height * 10 + 4,
                row_height * self._completion_list.count() + 4,
            )
            + (self._completion_doc.height() if self._completion_doc.text() else 0)
        )
        popup.resize(popup_width, popup_height)
        x = max(0, min(x, max(0, self.width() - popup_width)))
        below = y + row_height
        if below + popup_height > self.height():
            below = max(0, y - popup_height)
        popup.move(x, below)
        popup.show()
        popup.raise_()

    def hide_completions(self):
        """Hide the completion popup if it is showing."""
        if self._completion_popup is not None:
            self._completion_popup.hide()

    def accept_completion_item(self, item):
        """
        Replace the identifier being typed with item.insert_text,
        then hide the popup.
        """
        line, column = self.getCursorPosition()
        identifier, _ = self._identifier_before_cursor(
            self.text(line), column
        )
        start_pos = self.positionFromLineIndex(
            line, column - len(identifier)
        )
        end_pos = self.positionFromLineIndex(line, column)
        self.SendScintilla(QsciScintilla.SCI_SETSEL, start_pos, end_pos)
        self.SendScintilla(
            QsciScintilla.SCI_REPLACESEL, 0, item.insert_text.encode("utf-8")
        )
        self.hide_completions()
        self.setFocus()

    def show_signature(self, info):
        """Show (or hide, if info is None) signature help as a tooltip."""
        if info is None:
            QToolTip.hideText()
            return
        x, y = self._cursor_widget_position()
        point = self.mapToGlobal(QPoint(x, max(0, y - 40)))
        QToolTip.showText(point, format_signature_html(info), self)

    def focusOutEvent(self, event):
        """Hide completion UI when the editor loses focus."""
        self._dismiss_completions()
        self._signature_generation += 1
        self._signature_debounce.stop()
        QToolTip.hideText()
        super().focusOutEvent(event)

    def set_zoom(self, size="m"):
        """
        Sets the font zoom to the specified base point size for all fonts given
        a t-shirt size.
        """
        sizes = {
            "xs": -4,
            "s": -2,
            "m": 1,
            "l": 4,
            "xl": 8,
            "xxl": 16,
            "xxxl": 48,
        }
        self.zoomTo(sizes[size])
        margins = {
            "xs": 30,
            "s": 35,
            "m": 45,
            "l": 50,
            "xl": 60,
            "xxl": 75,
            "xxxl": 85,
        }
        # Make the margin left of line numbers follow zoom level
        self.setMarginWidth(0, margins[size])
        # Make margins around debugger-marker follow zoom level
        self.setMarginWidth(1, int(margins[size] * 0.25))
        self.setMarginWidth(4, int(margins[size] * 0.1))

    @property
    def label(self):
        """
        The label associated with this editor widget (usually the filename of
        the script we're editing).
        """
        if self.path:
            label = os.path.basename(self.path)
        else:
            label = _("untitled")
        return label

    @property
    def title(self):
        """
        The title associated with this editor widget (usually the filename of
        the script we're editing).

        If the script has been modified since it was last saved, the label will
        end with an asterisk.
        """
        if self.isModified():
            return self.label + " •"
        return self.label

    def reset_annotations(self):
        """
        Clears all the assets (indicators, annotations and markers).
        """
        self.clearAnnotations()
        self.markerDeleteAll()
        self.reset_search_indicators()
        self.reset_check_indicators()

    def reset_check_indicators(self):
        """
        Clears all the text indicators related to the check code functionality.
        """
        for indicator in self.check_indicators:
            for _, markers in self.check_indicators[indicator][
                "markers"
            ].items():
                line_no = markers[0]["line_no"]  # All markers on same line.
                self.clearIndicatorRange(
                    line_no,
                    0,
                    line_no,
                    999999,
                    self.check_indicators[indicator]["id"],
                )
            self.check_indicators[indicator]["markers"] = {}

    def reset_search_indicators(self):
        """
        Clears all the text indicators from the search functionality.
        """
        for indicator in self.search_indicators:
            for position in self.search_indicators[indicator]["positions"]:
                self.clearIndicatorRange(
                    position["line_start"],
                    position["col_start"],
                    position["line_end"],
                    position["col_end"],
                    self.search_indicators[indicator]["id"],
                )
            self.search_indicators[indicator]["positions"] = []

    def annotate_code(self, feedback, annotation_type="error"):
        """
        Given a list of annotations add them to the editor pane so the user can
        act upon them.
        """
        indicator = self.check_indicators[annotation_type]
        for line_no, messages in feedback.items():
            indicator["markers"][line_no] = messages
            for message in messages:
                col = message.get("column", 0)
                if col:
                    col_start = col - 1
                    col_end = col + 1
                    self.fillIndicatorRange(
                        line_no, col_start, line_no, col_end, indicator["id"]
                    )
        if feedback:
            # Ensure the first line with a problem is visible.
            first_problem_line = sorted(feedback.keys())[0]
            self.ensureLineVisible(first_problem_line)

    def debugger_at_line(self, line):
        """
        Set the line to be highlighted with the DEBUG_INDICATOR.
        """
        self.reset_debugger_highlight()
        # Calculate the line length & account for \r\n giving ObOE.
        line_length = len(self.text(line).rstrip())
        self.fillIndicatorRange(
            line, 0, line, line_length, self.DEBUG_INDICATOR
        )
        self.ensureLineVisible(line)

    def reset_debugger_highlight(self):
        """
        Reset all the lines so the DEBUG_INDICATOR is no longer displayed.

        We need to check each line since there's no way to tell what the
        currently highlighted line is. This approach also has the advantage of
        resetting the *whole* editor pane.
        """
        for i in range(self.lines()):
            line_length = len(self.text(i))
            self.clearIndicatorRange(
                i, 0, i, line_length, self.DEBUG_INDICATOR
            )

    def show_annotations(self):
        """
        Display all the messages to be annotated to the code.
        """
        lines = defaultdict(list)
        for indicator in self.check_indicators:
            markers = self.check_indicators[indicator]["markers"]
            for k, marker_list in markers.items():
                for m in marker_list:
                    lines[m["line_no"]].append("\u2191 " + m["message"])
        for line, messages in lines.items():
            text = "\n".join(messages).strip()
            if text:
                self.annotate(line, text, self.annotationDisplay())

    def find_next_match(
        self,
        text,
        from_line=-1,
        from_col=-1,
        case_sensitive=True,
        wrap_around=True,
    ):
        """
        Finds the next text match from the current cursor, or the given
        position, and selects it (the automatic selection is the only available
        QsciScintilla behaviour).
        Returns True if match found, False otherwise.
        """
        return self.findFirst(
            text,  # Text to find,
            False,  # Treat as regular expression
            case_sensitive,  # Case sensitive search
            True,  # Whole word matches only
            wrap_around,  # Wrap search
            forward=True,  # Forward search
            line=from_line,  # -1 starts at current position
            index=from_col,  # -1 starts at current position
            show=False,  # Unfolds found text
            posix=False,
        )  # More POSIX compatible RegEx

    def range_from_positions(self, start_position, end_position):
        """Given a start-end pair, such as are provided by a regex match,
        return the corresponding Scintilla line-offset pairs which are
        used for searches, indicators etc.

        NOTE: Arguments must be byte offsets into the underlying text bytes.
        """
        start_line, start_offset = self.lineIndexFromPosition(start_position)
        end_line, end_offset = self.lineIndexFromPosition(end_position)
        return start_line, start_offset, end_line, end_offset

    def highlight_selected_matches(self):
        """
        Checks the current selection, if it is a single word it then searches
        and highlights all matches.

        Since we're interested in exactly one word:
        * Ignore an empty selection
        * Ignore anything which spans more than one line
        * Ignore more than one word
        * Ignore anything less than one word
        """
        selected_range = line0, col0, line1, col1 = self.getSelection()
        #
        # If there's no selection, do nothing
        #
        if selected_range == (-1, -1, -1, -1):
            return

        #
        # Ignore anything which spans two or more lines
        #
        if line0 != line1:
            return

        #
        # Ignore if no text is selected or the selected text is not at most one
        # valid identifier-type word.
        #
        selected_text = self.selectedText()
        if not RE_VALID_WORD.match(selected_text):
            return

        #
        # Ignore anything which is not a whole word.
        # NB Although Scintilla defines a SCI_ISRANGEWORD message,
        # it's not exposed by QSciScintilla. Instead, we
        # ask Scintilla for the start end end position of
        # the word we're in and test whether our range end points match
        # those or not.
        #
        pos0 = self.positionFromLineIndex(line0, col0)
        word_start_pos = self.SendScintilla(
            QsciScintilla.SCI_WORDSTARTPOSITION, pos0, 1
        )
        _, start_offset = self.lineIndexFromPosition(word_start_pos)
        if col0 != start_offset:
            return

        pos1 = self.positionFromLineIndex(line1, col1)
        word_end_pos = self.SendScintilla(
            QsciScintilla.SCI_WORDENDPOSITION, pos1, 1
        )
        _, end_offset = self.lineIndexFromPosition(word_end_pos)
        if col1 != end_offset:
            return

        #
        # For each matching word within the editor text, add it to
        # the list of highlighted indicators and fill it according
        # to the current theme.
        #
        indicators = self.search_indicators["selection"]
        encoding = "utf8" if self.isUtf8() else "latin1"
        text_bytes = self.text().encode(encoding)
        selected_text_bytes = selected_text.encode(encoding)
        for match in re.finditer(selected_text_bytes, text_bytes):
            range = self.range_from_positions(*match.span())
            #
            # Don't highlight the text we've selected
            #
            if range == selected_range:
                continue

            line_start, col_start, line_end, col_end = range
            indicators["positions"].append(
                {
                    "line_start": line_start,
                    "col_start": col_start,
                    "line_end": line_end,
                    "col_end": col_end,
                }
            )
            self.fillIndicatorRange(
                line_start, col_start, line_end, col_end, indicators["id"]
            )

    def selection_change_listener(self):
        """
        Runs every time the text selection changes. This could get triggered
        multiple times while the mouse click is down, even if selection has not
        changed in itself.
        If there is a new selection is passes control to
        highlight_selected_matches.
        """
        # Get the current selection, exit if it has not changed
        line_from, index_from, line_to, index_to = self.getSelection()
        if (
            self.previous_selection["col_end"] != index_to
            or self.previous_selection["col_start"] != index_from
            or self.previous_selection["line_start"] != line_from
            or self.previous_selection["line_end"] != line_to
        ):
            self.previous_selection["line_start"] = line_from
            self.previous_selection["col_start"] = index_from
            self.previous_selection["line_end"] = line_to
            self.previous_selection["col_end"] = index_to
            # Highlight matches
            self.reset_search_indicators()
            self.highlight_selected_matches()

    def toggle_line(self, raw_line):
        """
        Given a raw_line, will return the toggled version of it.
        """
        clean_line = raw_line.strip()
        if not clean_line or clean_line.startswith("##"):
            # Ignore whitespace-only lines and compact multi-commented lines
            return raw_line

        if clean_line.startswith("#"):
            # It's a comment line, so replace only the first "# " or "#":
            if clean_line.startswith("# "):
                return raw_line.replace("# ", "", 1)
            else:
                return raw_line.replace("#", "", 1)
        else:
            # It's a normal line of code.
            return "# " + raw_line

    def toggle_comments(self):
        """
        Iterate through the selected lines and toggle their comment/uncomment
        state. So, lines that are not comments become comments and vice versa.
        """
        if self.hasSelectedText():
            # Toggle currently selected text.
            logger.info("Toggling comments")
            line_from, index_from, line_to, index_to = self.getSelection()
            selected_text = self.selectedText()
            lines = selected_text.split("\n")
            toggled_lines = []
            for line in lines:
                toggled_lines.append(self.toggle_line(line))
            new_text = "\n".join(toggled_lines)
            self.replaceSelectedText(new_text)
            # Ensure the new text is also selected.
            last_newline = toggled_lines[-1]
            last_oldline = lines[-1]

            # Adjust the selection based on whether the last line got
            # longer, shorter, or stayed the same
            delta = len(last_newline) - len(last_oldline)
            index_to += delta
            self.setSelection(line_from, index_from, line_to, index_to)
        else:
            # Toggle the line currently containing the cursor.
            line_number, column = self.getCursorPosition()
            logger.info("Toggling line {}".format(line_number))
            # Replace CRLF line endings that we add when run on Windows
            line_content = self.text(line_number).replace("\r\n", "\n")
            new_line = self.toggle_line(line_content)
            self.setSelection(line_number, 0, line_number, len(line_content))
            self.replaceSelectedText(new_line)
            self.setSelection(line_number, 0, line_number, len(new_line) - 1)
