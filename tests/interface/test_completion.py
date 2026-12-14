"""Tests for the Jedi-backed completion engine (mu.interface.completion)."""

import os

import mu.i18n  # noqa: F401  (installs gettext _ builtin, as other interface tests do)

from mu.interface.completion import (
    CompletionItem,
    SignatureInfo,
    document_words,
    format_signature_html,
    get_completions,
    get_signatures,
    should_apply_result,
)
from mu.interface.editor import EditorPane


def test_python_module_completion(tmp_path):
    code = "import math\nmath."
    items = get_completions(code, str(tmp_path / "a.py"), 2, 5, "python")
    assert "sqrt" in [i.name for i in items]


def test_pygamezero_instance_completion_from_other_folder(tmp_path):
    game = tmp_path / "game.py"  # stub lives in mu/interface/, NOT here
    code = "alien = Actor('alien', (100, 100))\nalien."
    items = get_completions(code, str(game), 2, 6, "pygamezero")
    names = [i.name for i in items]
    assert {"pos", "angle", "image", "move", "draw"} <= set(names)


def test_pygamezero_screen_and_bare_globals(tmp_path):
    items = get_completions(
        "screen.", str(tmp_path / "g.py"), 1, 7, "pygamezero"
    )
    assert "draw" in [i.name for i in items]
    items = get_completions("Act", str(tmp_path / "g.py"), 1, 3, "pygamezero")
    assert "Actor" in [i.name for i in items]


def test_unsaved_buffer_and_broken_code_do_not_raise(tmp_path):
    assert isinstance(
        get_completions("import ma", None, 1, 9, "python"), list
    )
    broken = get_completions(
        "def broken(:\n  alien.", str(tmp_path / "g.py"), 2, 8, "pygamezero"
    )
    assert isinstance(broken, list)  # must simply not raise
    sig = get_signatures("print(", None, 1, 6, "python")
    assert sig is None or isinstance(sig, SignatureInfo)


def test_signature_for_actor(tmp_path):
    code = "Actor('alien', (100, 100), "
    sig = get_signatures(code, str(tmp_path / "g.py"), 1, len(code), "pygamezero")
    assert sig is not None and sig.signature.startswith("Actor(image")


def test_should_apply_result():
    assert should_apply_result(3, 3) is True
    assert should_apply_result(2, 3) is False


def test_document_words_fallback():
    items = document_words("alien velocity\nali", "ali")
    names = [i.name for i in items]
    assert "alien" in names
    assert "velocity" not in names
    assert all(i.kind == "word" for i in items)


def test_editor_pane_completion_context_and_stale_results():
    pane = EditorPane(None, "")
    assert pane.completion_engine is get_completions
    pane.set_completion_context("pygamezero", "/some/venv")
    assert pane._completion_mode == "pygamezero"
    assert pane._venv_root == "/some/venv"
    item = CompletionItem("Actor", "Actor", "class", "m", "", "", "")
    pane._apply_completions(pane._completion_generation, [item])
    assert pane._completion_items == [item]
    # A stale generation must not overwrite current results.
    stale = CompletionItem("Stale", "Stale", "class", "m", "", "", "")
    pane._apply_completions(pane._completion_generation - 1, [stale])
    assert pane._completion_items == [item]
    _cleanup_pane(pane)


def test_format_signature_html_bolds_current_param():
    info = SignatureInfo(
        "Actor",
        "Actor(image, pos=None, anchor=None)",
        ("image", "pos=None", "anchor=None"),
        1,
        "",
    )
    assert (
        format_signature_html(info)
        == "Actor(image, <b>pos=None</b>, anchor=None)"
    )


def test_editor_pane_completion_popup_accepts_item():
    pane = EditorPane(None, "Act")
    pane.resize(600, 400)
    pane.show()
    pane.setCursorPosition(0, 3)
    item = CompletionItem("Actor", "Actor", "class", "m", "", "", "")
    pane.show_completions([item])
    assert pane._completion_popup_visible()
    pane.accept_completion_item(item)
    assert pane.text() == "Actor"
    assert not pane._completion_popup_visible()
    _cleanup_pane(pane)


def test_pygamezero_snippets_bare_only(tmp_path):
    items = get_completions("dr", str(tmp_path / "g.py"), 1, 2, "pygamezero")
    snippets = [i for i in items if i.kind == "snippet"]
    draw = [i for i in snippets if i.name == "draw"]
    assert draw and draw[0].insert_text == "def draw():\n    "
    # Not after "def " (that would duplicate it) and not after a dot.
    items = get_completions(
        "def dr", str(tmp_path / "g.py"), 1, 6, "pygamezero"
    )
    assert not any(i.kind == "snippet" for i in items)
    items = get_completions(
        "screen.dr", str(tmp_path / "g.py"), 1, 9, "pygamezero"
    )
    assert not any(i.kind == "snippet" for i in items)


def test_accepting_real_item_after_prefix(tmp_path):
    """Regression: Jedi's `complete` is a suffix; accepting a real
    item after a typed prefix must yield the full correct name."""
    pane = EditorPane(None, "import math\nmath.sq")
    pane.resize(600, 400)
    pane.show()
    pane.setCursorPosition(1, 7)
    items = get_completions(pane.text(), None, 2, 7, "python")
    sqrt_items = [i for i in items if i.name == "sqrt"]
    assert sqrt_items and sqrt_items[0].insert_text == "sqrt"
    pane.show_completions(items)
    pane.accept_completion_item(sqrt_items[0])
    assert pane.text() == "import math\nmath.sqrt"


def test_snippet_acceptance_at_line_start():
    pane = EditorPane(None, "dr")
    pane.resize(600, 400)
    pane.show()
    pane.setCursorPosition(0, 2)
    items = get_completions("dr", None, 1, 2, "pygamezero")
    draw = [i for i in items if i.kind == "snippet" and i.name == "draw"][0]
    pane.show_completions(items)
    pane.accept_completion_item(draw)
    assert pane.text() == "def draw():\n    "


def test_completion_and_signature_generations_are_separate():
    pane = EditorPane(None, "print(")
    info = SignatureInfo("print", "print(*values)", ("values",), 0, "")
    pane._signature_generation = 5
    pane._apply_signature(5, info)
    assert pane._current_signature is info
    # A completion request/result cycle must not invalidate signatures.
    pane._completion_generation = 9
    info2 = SignatureInfo("print", "print(x)", ("x",), 0, "")
    pane._apply_signature(5, info2)
    assert pane._current_signature is info2
    # And a stale completion generation is still dropped.
    item = CompletionItem("Actor", "Actor", "class", "m", "", "", "")
    pane._apply_completions(9, [item])
    assert pane._completion_items == [item]
    pane._apply_completions(8, [item])
    assert pane._completion_items == [item]
    _cleanup_pane(pane)


def test_esc_dismissal_sticks_against_pending_result():
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest

    pane = EditorPane(None, "screen.")
    pane.resize(600, 400)
    pane.show()
    pane.setFocus()
    item = CompletionItem("fill", "fill", "function", "m", "", "", "")
    pane.show_completions([item])
    assert pane._completion_popup_visible()
    QTest.keyClick(pane, Qt.Key_Escape)
    assert not pane._completion_popup_visible()
    # A result requested before Esc arrives afterwards: must not
    # resurrect the popup.
    pane._apply_completions(pane._completion_generation - 1, [item])
    assert not pane._completion_popup_visible()
    _cleanup_pane(pane)


def test_inside_call_multiline():
    pane = EditorPane(None, "print(\n    1,\n    ")
    pane.setCursorPosition(2, 4)
    assert pane._inside_call_at_cursor() is True
    pane.setText("print()\n")
    pane.setCursorPosition(0, 7)
    assert pane._inside_call_at_cursor() is False
    _cleanup_pane(pane)


def test_engine_degrades_without_jedi(monkeypatch):
    import mu.interface.completion as completion

    monkeypatch.setattr(completion, "jedi", None)
    assert completion.get_completions("import ma", None, 1, 9, "python") == []
    assert completion.get_signatures("print(", None, 1, 6, "python") is None


def test_embedded_stub_source_matches_stub_file():
    import mu.interface.completion as completion

    stub_path = os.path.join(
        os.path.dirname(os.path.abspath(completion.__file__)),
        "mu_pgzero_globals.py",
    )
    with open(stub_path, encoding="utf-8") as f:
        file_source = f.read()
    assert completion._STUB_SOURCE.rstrip() == file_source.rstrip()
    assert "class Actor" in completion._STUB_SOURCE


def test_stub_dir_fallback_materializes(tmp_path, monkeypatch):
    import mu.interface.completion as completion

    monkeypatch.setattr(completion, "STUB_DIR", str(tmp_path / "missing"))
    monkeypatch.setattr(completion, "_RESOLVED_STUB_DIR", None)
    resolved = completion._ensure_stub_dir()
    assert os.path.isfile(os.path.join(resolved, "mu_pgzero_globals.py"))


def test_screen_draw_text_signature_lists_all_args(tmp_path):
    code = "screen.draw.text('hi', (0, 0), "
    sig = get_signatures(code, str(tmp_path / "g.py"), 1, len(code), "pygamezero")
    assert sig is not None
    for param in ("fontname", "fontsize", "color", "align", "anchor", "alpha"):
        assert param in sig.signature, param
    assert sig.current_index == 2


def test_screen_draw_textbox_signature_lists_args(tmp_path):
    code = "screen.draw.textbox('hi', Rect(0, 0, 10, 10), "
    sig = get_signatures(code, str(tmp_path / "g.py"), 1, len(code), "pygamezero")
    assert sig is not None
    assert "fontname" in sig.signature
    assert "lineheight" in sig.signature


def test_tab_accepts_completion_enter_inserts_newline():
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest

    pane = EditorPane(None, "screen.")
    pane.resize(600, 400)
    pane.show()
    pane.setFocus()
    pane.setCursorPosition(0, 7)
    item = CompletionItem("fill", "fill", "function", "m", "", "", "")
    pane.show_completions([item])
    assert pane._completion_popup_visible()
    QTest.keyClick(pane, Qt.Key_Tab)
    assert pane.text() == "screen.fill"
    assert not pane._completion_popup_visible()

    pane.setText("screen.")
    pane.setCursorPosition(0, 7)
    pane.show_completions([item])
    assert pane._completion_popup_visible()
    QTest.keyClick(pane, Qt.Key_Return)
    assert pane.text().replace("\r\n", "\n") == "screen.\n"
    assert not pane._completion_popup_visible()
    _cleanup_pane(pane)


def _wait_until(condition, timeout=3.0):
    import time

    from PyQt5.QtWidgets import QApplication

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    return condition()


def _cleanup_pane(pane):
    """Destroy an orphan test pane now, not at interpreter shutdown."""
    from PyQt5.QtWidgets import QApplication

    pane.hide()
    pane.deleteLater()
    QApplication.processEvents()


def _type_char(pane, char):
    """Send a synthetic character keypress (no QTest keyboard grab)."""
    from PyQt5.QtCore import QEvent, Qt
    from PyQt5.QtGui import QKeyEvent

    key = getattr(Qt, "Key_" + char.upper())
    pane.keyPressEvent(
        QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, char)
    )


def test_first_key_triggers_later_keys_filter_locally():
    from PyQt5.QtCore import Qt

    calls = []

    def fake_engine(code, path, line, column, mode, venv_root):
        calls.append(code)
        return [
            CompletionItem("math", "math", "module", "m", "", "", ""),
            CompletionItem("max", "max", "function", "m", "", "", ""),
            CompletionItem("zebra", "zebra", "class", "m", "", "", ""),
        ]

    pane = EditorPane(None, "")
    pane.resize(600, 400)
    pane.show()
    pane.setFocus()
    pane.completion_engine = fake_engine
    pane._debounce.setInterval(1)

    _type_char(pane, "m")
    assert _wait_until(lambda: pane._completion_popup_visible())
    assert len(calls) == 1

    # Subsequent keys filter locally: no new engine call.
    _type_char(pane, "a")
    assert _wait_until(
        lambda: [i.name for i in pane._displayed_completion_items]
        == ["math", "max"]
    )
    _type_char(pane, "x")
    assert _wait_until(
        lambda: [i.name for i in pane._displayed_completion_items] == ["max"]
    )
    assert len(calls) == 1

    # Backspace widens the local filter again, still no new call.
    from PyQt5.QtCore import QEvent
    from PyQt5.QtGui import QKeyEvent

    pane.keyPressEvent(
        QKeyEvent(QEvent.KeyPress, Qt.Key_Backspace, Qt.NoModifier, "")
    )
    assert _wait_until(
        lambda: [i.name for i in pane._displayed_completion_items]
        == ["math", "max"]
    )
    assert len(calls) == 1
    pane.hide_completions()
    from PyQt5.QtCore import QThreadPool

    assert QThreadPool.globalInstance().waitForDone(2000)


def test_no_retrigger_same_word_after_dismiss():
    import time

    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest

    calls = []

    def fake_engine(code, path, line, column, mode, venv_root):
        calls.append(code)
        return [CompletionItem("fill", "fill", "function", "m", "", "", "")]

    pane = EditorPane(None, "screen.")
    pane.resize(600, 400)
    pane.show()
    pane.setFocus()
    pane.setCursorPosition(0, 7)
    pane.completion_engine = fake_engine
    pane._debounce.setInterval(1)
    item = CompletionItem("fill", "fill", "function", "m", "", "", "")
    pane.show_completions([item])
    assert pane._completion_popup_visible()
    QTest.keyClick(pane, Qt.Key_Escape)
    assert not pane._completion_popup_visible()

    # Typing more of the same word must not resurrect the popup.
    _type_char(pane, "f")
    time.sleep(0.3)
    from PyQt5.QtWidgets import QApplication

    QApplication.processEvents()
    assert not pane._completion_popup_visible()
    assert calls == []
    _cleanup_pane(pane)


def test_format_signature_html_escapes_params():
    info = SignatureInfo("f", "f(x<1, y)", ("x<1", "y"), 0, "")
    out = format_signature_html(info)
    stripped = out.replace("<b>", "").replace("</b>", "")
    assert "<" not in stripped
    assert "&lt;" in out
