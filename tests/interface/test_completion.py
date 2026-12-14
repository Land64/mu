"""Tests for the Jedi-backed completion engine (mu.interface.completion)."""

import mu.i18n  # noqa: F401  (installs gettext _ builtin, as other interface tests do)

from mu.interface.completion import (
    SignatureInfo,
    get_completions,
    get_signatures,
)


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
