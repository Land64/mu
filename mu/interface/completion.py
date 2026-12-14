"""
Jedi-backed completion and signature help for the Mu editor.

This module is a thin, synchronous wrapper around the Jedi library
(an existing autocompletion engine for Python — Mu does not ship its
own implementation of one). Given the text of the active tab, a path,
a cursor position and a mode ("python" or "pygamezero"), it asks Jedi
what should complete at the cursor and what signature is active, and
returns plain namedtuples the editor widget can display.

In Pygame Zero mode a virtual preamble import of mu_pgzero_globals
(a stub declaring the globals Pygame Zero injects into games) is
prepended to the analysed code, and the stub's directory is put on
Jedi's project sys_path, so bare names like Actor/screen and user
objects like ``alien = Actor(...)`` complete correctly.

Every public function is failure-proof: Jedi errors (broken code
being typed, missing venv, unsaved buffers) degrade to an empty
result rather than an exception reaching the editor.
"""
import glob
import html
import logging
import os
import re
from typing import NamedTuple, Tuple

import jedi

logger = logging.getLogger(__name__)

# Directory containing mu_pgzero_globals.py (this file's directory).
STUB_DIR = os.path.dirname(os.path.abspath(__file__))

_PGZERO_PREAMBLE = "from mu_pgzero_globals import *\n"

_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

# Pygame Zero lifecycle function templates offered as completions
# when typing a bare identifier (not after a dot).
_PGZERO_SNIPPETS = (
    ("draw", "def draw():\n    "),
    ("update", "def update(dt):\n    "),
    ("on_key_down", "def on_key_down(key):\n    "),
    ("on_mouse_down", "def on_mouse_down(pos, button):\n    "),
    ("on_mouse_move", "def on_mouse_move(pos):\n    "),
)


class CompletionItem(NamedTuple):
    """One completion candidate, with the detail the popup shows."""

    name: str
    insert_text: str
    kind: str
    module_name: str
    description: str
    docstring: str
    signature: str


class SignatureInfo(NamedTuple):
    """The signature of the call the cursor is currently inside."""

    name: str
    signature: str
    params: Tuple[str, ...]
    current_index: int
    docstring: str


def _venv_site_packages(venv_root):
    """Return the site-packages dir inside a venv root, or None."""
    if not venv_root or not os.path.isdir(venv_root):
        return None
    candidates = [os.path.join(venv_root, "Lib", "site-packages")]
    candidates += glob.glob(
        os.path.join(venv_root, "lib", "python*", "site-packages")
    )
    for candidate in candidates:
        if os.path.isdir(candidate):
            return candidate
    return None


def _make_script(code, path, mode, venv_root):
    """Build a jedi.Script for code, honouring the Pygame Zero stub."""
    if mode == "pygamezero":
        analysed = _PGZERO_PREAMBLE + code
        offset = 1
    else:
        analysed = code
        offset = 0
    if path:
        project_dir = os.path.dirname(os.path.abspath(path))
    else:
        project_dir = os.getcwd()
    sys_path = [STUB_DIR]
    site_packages = _venv_site_packages(venv_root)
    if site_packages:
        sys_path.append(site_packages)
    project = jedi.Project(project_dir, sys_path=sys_path)
    script = jedi.Script(analysed, path=path, project=project)
    return script, offset


def _safe_docstring(obj):
    try:
        return obj.docstring() or ""
    except Exception:
        return ""


def _signature_text(signature):
    to_string = getattr(signature, "to_string", None)
    if callable(to_string):
        try:
            return to_string()
        except Exception:
            pass
    return str(signature)


def _completion_signature(completion):
    get_signatures = getattr(completion, "get_signatures", None)
    if not callable(get_signatures):
        return ""
    try:
        signatures = get_signatures()
    except Exception:
        return ""
    if not signatures:
        return ""
    return _signature_text(signatures[0])


def get_completions(code, path, line, column, mode, venv_root=None):
    """
    Return CompletionItems for the cursor at (line, column), both
    1-based as in Jedi. Returns [] on any Jedi failure.
    """
    try:
        script, offset = _make_script(code, path, mode, venv_root)
        completions = script.complete(line + offset, column)
    except Exception:
        logger.debug("completion failed", exc_info=True)
        return []
    items = []
    seen = set()
    for completion in completions:
        name = completion.name
        if not name or name.startswith("_") or name in seen:
            continue
        seen.add(name)
        items.append(
            CompletionItem(
                name=name,
                insert_text=getattr(completion, "complete", None) or name,
                kind=getattr(completion, "type", "") or "",
                module_name=getattr(completion, "module_name", "") or "",
                description=getattr(completion, "description", "") or "",
                docstring=_safe_docstring(completion),
                signature=_completion_signature(completion),
            )
        )
    if mode == "pygamezero":
        lines = code.splitlines()
        line_text = lines[line - 1] if 1 <= line <= len(lines) else ""
        before_cursor = line_text[:column]
        match = re.search(r"[A-Za-z_][A-Za-z0-9_]*$", before_cursor)
        if match:
            prefix = match.group(0)
            preceded_by_dot = (
                match.start() > 0 and before_cursor[match.start() - 1] == "."
            )
            if prefix and not preceded_by_dot:
                for name, template in _PGZERO_SNIPPETS:
                    if name.startswith(prefix) and name not in seen:
                        seen.add(name)
                        items.append(
                            CompletionItem(
                                name=name,
                                insert_text=template,
                                kind="snippet",
                                module_name="",
                                description="",
                                docstring="",
                                signature="",
                            )
                        )
    return items


def get_signatures(code, path, line, column, mode, venv_root=None):
    """
    Return SignatureInfo for the call at (line, column), or None if
    the cursor is not inside a call or Jedi fails.
    """
    try:
        script, offset = _make_script(code, path, mode, venv_root)
        get_sigs = getattr(script, "get_signatures", None) or getattr(
            script, "call_signatures", None
        )
        if get_sigs is None:
            return None
        signatures = get_sigs(line + offset, column)
    except Exception:
        logger.debug("signature lookup failed", exc_info=True)
        return None
    if not signatures:
        return None
    signature = signatures[0]
    try:
        params = tuple(p.name for p in signature.params)
    except Exception:
        params = ()
    current_index = getattr(signature, "index", 0) or 0
    return SignatureInfo(
        name=getattr(signature, "name", "") or "",
        signature=_signature_text(signature),
        params=params,
        current_index=current_index,
        docstring=_safe_docstring(signature),
    )


def document_words(code, prefix):
    """
    Fallback completions: identifiers already present in the document
    that start with prefix (kind="word"). Empty prefix yields [].
    """
    if not prefix:
        return []
    items = []
    seen = set()
    for match in _IDENTIFIER_RE.finditer(code):
        word = match.group(0)
        if word.startswith(prefix) and word not in seen:
            seen.add(word)
            items.append(
                CompletionItem(
                    name=word,
                    insert_text=word,
                    kind="word",
                    module_name="",
                    description="",
                    docstring="",
                    signature="",
                )
            )
    return items


def format_signature_html(info):
    """
    Render a SignatureInfo as rich text for a tooltip: the whole
    signature HTML-escaped, with the current parameter in <b>…</b>.
    """
    signature = info.signature or ""
    if not info.params or not (0 <= info.current_index < len(info.params)):
        return html.escape(signature)
    param = info.params[info.current_index]
    start = signature.find(param)
    if start >= 0:
        end = start + len(param)
    else:
        match = re.search(r"\b%s\b" % re.escape(param), signature)
        if not match:
            return html.escape(signature)
        start, end = match.start(), match.end()
    return (
        html.escape(signature[:start])
        + "<b>"
        + html.escape(signature[start:end])
        + "</b>"
        + html.escape(signature[end:])
    )


def should_apply_result(request_generation, current_generation):
    """A completion result is stale unless its generation is current."""
    return request_generation == current_generation
