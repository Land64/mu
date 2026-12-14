# Jedi Completion for Python and Pygame Zero Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace Mu's static QScintilla completion lists with a Jedi-backed completion and signature-help engine, including a Pygame Zero stub so injected globals and user objects (`alien = Actor(...)`) complete with detail in both kept modes.

**Architecture:** A new synchronous engine module (`mu/interface/completion.py`) wraps Jedi: it builds a `jedi.Script` from the tab text (with a virtual `from mu_pgzero_globals import *` preamble in Pygame Zero mode), points Jedi at Mu's venv site-packages and the stub directory, and returns plain namedtuples. The QScintilla editor widget calls it off the UI thread (debounced `QThreadPool` work, generation-tagged results), shows results in a small custom popup with a doc pane, and shows signature help via a rich-text tooltip. Mode `api()` lists and `EditorWidget.set_api()` are removed; modes instead expose a `completion_mode` string.

**Tech Stack:** Python 3.8-class (frozen stack, see Global Constraints), Jedi (existing MIT-licensed library by David Halter — *not* written by this project; only a version compatible with Python 3.8 is used), PyQt5/QScintilla (unchanged widget), pytest.

**Spec:** `docs/superpowers/specs/2026-12-14-strip-to-python-pygamezero-design.md` (§7.1 spike items 2–4, §7.3, §8). **Prerequisite:** `docs/superpowers/plans/2026-12-14-strip-to-python-pygamezero.md` completed (modes reduced to Python/Pygame Zero/Debugger-internal).

## Global Constraints

- **Jedi is an existing library, not written from scratch.** This plan adds only Mu-side glue: the engine wrapper, the editor popup/signature UI, and the Pygame Zero stub file. Jedi is added as a normal dependency.
- **Keep what Mu already does (D1):** no host-stack modernisation. The chosen Jedi release must support the frozen host Python range (`python_requires >=3.5,<3.9` — 3.8-class in practice); all new code must run on Python 3.8 (no 3.9+-only syntax/APIs — e.g. use `typing.NamedTuple`, not dataclasses-with-slots tricks that need newer versions). The dev machine's Python 3.11/jedi 0.20.0 install is unrelated and is not the target.
- QScintilla widget, themes, highlighting, debugger markers untouched.
- Completion never blocks the UI thread and never crashes the editor: Jedi errors, a missing venv, or an unsaved buffer degrade to document-word fallback or to no popup.
- Trigger behaviour (locked): `.` immediately; identifier typing at ≥2 chars (bare) or ≥1 char after `.`; Ctrl+Space manually; Esc dismisses; Enter/Tab/click accept only while the popup is visible.
- Owner condition (2026-12-14): the static `mu/modes/api/` lists that this replaces are deleted outright — no traces left behind.

## Review Focus

1. A Pygame Zero file in a *different folder* than the stub still completes `Actor`, `screen.` and `alien.` (stub found via Jedi project sys_path, not by sitting next to the game file). Exercised in Task 2.
2. An unsaved scratch tab (`path is None`) completes without crashing. Exercised in Task 2.
3. Half-typed/syntactically broken code (the normal state while typing) yields empty/fallback results, never an exception reaching the editor. Exercised in Task 2.
4. Fast typing: a slow, stale Jedi result must not overwrite/close a newer popup. Exercised in Task 3.
5. First run before Mu's venv exists: completion falls back to the host/stdlib environment and document words instead of failing. Exercised in Task 2 (venv_root=None) and Task 6 (smoke).

---

### Task 1: Freeze the Jedi version on the 3.8-class stack and finish the spike

**Files:**
- Modify: none committed (spike scripts live in `%TEMP%\opencode\jedi_spike\`, outside the repo)
- Produces: the exact Jedi version string recorded for Task 6's `setup.py` pin, and spike evidence for items 2–3 below

**Interfaces:**
- Consumes: the py38 venv from Plan 1 Task 1.
- Produces: `JEDI_PIN` (exact version specifier to add in Task 6) chosen in Step 1.

- [ ] **Step 1: Pick and install the frozen-compatible Jedi**

In the py38 venv: `pip install "jedi>=0.17,<0.20"` then `pip show jedi`. Record the resolved exact version as `JEDI_PIN`. Expected: installs and imports on Python 3.8. (0.18.x/0.19.x are the expected candidates; the resolved version is whatever the 3.8 resolver accepts — record it, don't guess it in advance.)

- [ ] **Step 2: Re-run the stub spike on that Jedi**

Adapt the throwaway spike (already proven on Jedi 0.20/Python 3.11) into the py38 venv: stub module `mu_pgzero_globals.py` with `Actor`/`screen`, preamble `from mu_pgzero_globals import *`, then assert: bare `Act` completes `Actor`; `screen.` lists stub methods; `alien = Actor('alien', (100, 100))` then `alien.` lists `angle`, `draw`, `image`, `move`, `pos`; `Actor('alien', (100, 100), ` yields a signature whose text starts `Actor(image, pos=None, anchor=None`. Also verify the signature API name on this version: prefer `Script.get_signatures()` if present, else `Script.call_signatures()` — record which exists. Expected: all four pass; if the *different-folder* variant in Step 3 fails, that failure is the input to Task 2's sys_path handling, not a reason to change the stack.

- [ ] **Step 3: Different-folder check**

Move the game snippet to a different temp directory than the stub and retry `alien.` with the stub directory passed via `jedi.Project(<game dir>, sys_path=[<stub dir>])` (or the older-Jedi equivalent the spike confirms). Expected: still completes Actor members. Record the exact construction that worked; Task 2 uses it verbatim.

- [ ] **Step 4: Record and stop/escalate rule**

Write the spike outcomes (JEDI_PIN, signature API name, Project/sys_path construction) into the PR/task notes. If Step 2 or 3 cannot pass on any 3.8-compatible Jedi, **stop and escalate to the owner** (per spec §7.1) — do not modernise Mu's stack unilaterally. No commit (spike is throwaway, outside the repo).

### Task 2: Synchronous completion engine and Pygame Zero stub

**Files:**
- Create: `mu/interface/completion.py`
- Create: `mu/interface/mu_pgzero_globals.py` (stub; analysis-only, never imported by Mu at runtime)
- Test: `tests/interface/test_completion.py` (new)

**Interfaces:**
- Consumes: `JEDI_PIN` and the Project construction from Task 1; stored stub directory = `os.path.dirname(os.path.abspath(__file__))` of `completion.py`.
- Produces (exact signatures Tasks 3–5 rely on):
  - `CompletionItem(NamedTuple)`: `name: str`, `insert_text: str`, `kind: str`, `module_name: str`, `description: str`, `docstring: str`, `signature: str` (`""` when unknown).
  - `SignatureInfo(NamedTuple)`: `name: str`, `signature: str`, `params: tuple`, `current_index: int`, `docstring: str`.
  - `get_completions(code: str, path, line: int, column: int, mode: str, venv_root=None) -> list` of `CompletionItem` — `line`/`column` are 1-based (Jedi convention); `mode` is `"python"` or `"pygamezero"`; `path` may be `None`.
  - `get_signatures(code: str, path, line: int, column: int, mode: str, venv_root=None)` → `SignatureInfo` or `None`.
  - `document_words(code: str, prefix: str) -> list` of `CompletionItem` (fallback; `kind="word"`).
  - `should_apply_result(request_generation: int, current_generation: int) -> bool`.

- [ ] **Step 1: Write the failing tests**

```python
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
    items = get_completions("screen.", str(tmp_path / "g.py"), 1, 7, "pygamezero")
    assert "draw" in [i.name for i in items]
    items = get_completions("Act", str(tmp_path / "g.py"), 1, 3, "pygamezero")
    assert "Actor" in [i.name for i in items]

def test_unsaved_buffer_and_broken_code_do_not_raise(tmp_path):
    assert isinstance(get_completions("import ma", None, 1, 9, "python"), list)
    broken = get_completions("def broken(:\n  alien.", str(tmp_path / "g.py"), 2, 8, "pygamezero")
    assert isinstance(broken, list)  # must simply not raise
    sig = get_signatures("print(", None, 1, 6, "python")
    assert sig is None or isinstance(sig, SignatureInfo)

def test_signature_for_actor(tmp_path):
    code = "Actor('alien', (100, 100), "
    sig = get_signatures(code, str(tmp_path / "g.py"), 1, len(code), "pygamezero")
    assert sig is not None and sig.signature.startswith("Actor(image")
```

(The broken-code assertion is a no-raise/type check — the point is the call returns a list while the code is mid-edit.)

- [ ] **Step 2: Run the tests to verify they fail**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/interface/test_completion.py -q`
Expected: FAIL (module does not exist).

- [ ] **Step 3: Implement `mu/interface/completion.py` and the stub**

`completion.py` (Python 3.8-compatible): preamble = `"from mu_pgzero_globals import *\n"` only for `mode == "pygamezero"`, adjusting the queried line by +1 when a preamble is prepended. Build Jedi with the Task 1 Project construction: project dir = `os.path.dirname(path)` or `os.getcwd()`; `sys_path` = `[stub_dir]` + (`[venv_site_packages]` if `venv_root` and it exists — venv site dir is `venv_root/Lib/site-packages` on Windows, `venv_root/lib/python3.8/site-packages` otherwise; find the existing one, don't assume). Map Jedi completions to `CompletionItem` (`name`, `complete`→`insert_text`, `type`→`kind`, `module_name`, `description`, `docstring()` guarded by try/except → `""`, first signature line → `signature`); **filter out names starting with `_`** (dunder/private noise, proven noisy in the spike). `get_signatures` uses the Task 1 API name (`get_signatures` preferred, `call_signatures` fallback via `getattr`), returning `current_index` from the Jedi signature object. All Jedi calls wrapped so exceptions return `[]`/`None`. `document_words`: regex `r"[A-Za-z_][A-Za-z0-9_]*"` over the code, unique, prefix-filtered, `kind="word"`, other fields `""` except `name==insert_text`.

Stub `mu/interface/mu_pgzero_globals.py`: declare, mirroring pgzero 1.2.1's real signatures (read them from the py38 venv's installed `pgzero/actor.py`, `screen.py`, `keyboard.py`, `clock.py`, `loaders.py`):
`Actor` (attrs `image,pos,anchor,x,y,width,height,angle`, methods `move,move_ip,draw,collidepoint,collidelist`), `Rect`, `ZRect`, `animate`, `exit`, objects `screen` (with nested `draw` object exposing `text,textbox,circle,filled_circle,rect,filled_rect,line,blit`, plus `fill,clear,blit`), `keyboard` (common key attrs as plain attributes), `clock` (`schedule,schedule_interval,schedule_unique,unschedule,tick`), `images` (`load,load_alpha`), `sounds` (`load`), `music` (`load,play,queue,fadeout,stop`), `mouse` (`visible,pos`), `keys`, `keymods`. Bodies are `pass`/attribute assignments only — this file is never executed by Mu.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/interface/test_completion.py -q`
Expected: PASS, including the different-folder and unsaved-buffer cases.

- [ ] **Step 5: Commit**

```bash
git add mu/interface/completion.py mu/interface/mu_pgzero_globals.py tests/interface/test_completion.py
git commit -m "feat: add Jedi completion engine and Pygame Zero stub"
```

### Task 3: Async wiring and typing triggers in the editor widget

**Files:**
- Modify: `mu/interface/editor.py` (add trigger/key handling + async plumbing to `EditorWidget`; it currently has no `keyPressEvent` override and no `set_api` replacement yet — `set_api` removal happens in Task 5)
- Test: `tests/interface/test_completion.py` (add generation/fallback tests), existing editor tests in `tests/interface/`

**Interfaces:**
- Consumes: `get_completions(...)`, `get_signatures(...)`, `document_words(...)`, `should_apply_result(...)` from Task 2; a widget attribute `completion_engine` (callable, default `get_completions`) as the test seam.
- Produces: `EditorWidget.set_completion_context(mode: str, venv_root=None)` (called by Task 5 wiring); internal `_schedule_completion()` / `_apply_completions(generation, items)` used by Task 4's popup methods.

- [ ] **Step 1: Write the failing tests**

`test_should_apply_result`: `should_apply_result(3, 3) is True`, `should_apply_result(2, 3) is False`. Document-words fallback test: `document_words("alien velocity\nali", "ali")` → names contain `alien` and not `velocity`, all `kind == "word"`.

- [ ] **Step 2: Run to verify failure**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/interface/test_completion.py -q`
Expected: FAIL for the new tests (Tasks 2 tests still pass).

- [ ] **Step 3: Implement async triggers**

In `EditorWidget`: store `self._completion_mode = "python"`, `self._venv_root = None`, `self._generation = 0`, `self._debounce = QTimer(singleShot=True, interval=200ms)` connected to `_schedule_completion`. Override `keyPressEvent`: always call `super()` first (existing behaviour preserved); then decide from the text before the cursor on the current line (use existing helpers/`text()`, `getCursorPosition()`): trigger immediately after a typed `.`; after identifier chars when the current identifier (regex `[A-Za-z_][A-Za-z0-9_]*$` before cursor) has length ≥2, or ≥1 when preceded by `.`; Ctrl+Space forces a request. `_schedule_completion` increments `_generation`, snapshots `(text, path, line, col, mode, venv_root)`, and submits a `QRunnable` to the global `QThreadPool` that calls `self.completion_engine(...)` **in the worker**; results return via a `pyqtSignal` bridge object owned by the widget, and `_apply_completions` drops the result unless `should_apply_result(gen, self._generation)` is true. If the engine returns `[]`, apply `document_words(...)` instead (same generation check). Signature requests reuse the same generation counter when the cursor is inside `(`…`)` (simple scan of the current line) — Task 4 renders them.

- [ ] **Step 4: Run tests**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/interface/test_completion.py tests/interface/ -q`
Expected: PASS; editor launches offscreen in existing interface tests without errors.

- [ ] **Step 5: Commit**

```bash
git add mu/interface/editor.py tests/interface/test_completion.py
git commit -m "feat: request Jedi completions asynchronously while typing"
```

### Task 4: Completion popup with doc pane and signature help

**Files:**
- Modify: `mu/interface/editor.py` (popup widget + `show_completions`/`hide_completions`/`accept_completion_item`, key handling while visible, signature tooltip)
- Modify: `mu/interface/completion.py` (add `format_signature_html(info: SignatureInfo) -> str` — HTML-escaped signature with the current parameter wrapped in `<b>…</b>`)
- Test: `tests/interface/test_completion.py` (popup-formatting unit test)

**Interfaces:**
- Consumes: `CompletionItem`, `SignatureInfo`, `format_signature_html` from Tasks 2–3.
- Produces: `EditorWidget.show_completions(items: list)`, `hide_completions()`, `accept_completion_item(item)`; while the popup is visible, Up/Down navigate, Enter/Tab/click accept, Esc hides, and ordinary typing filters by re-querying (Task 3) rather than filtering locally.

- [ ] **Step 1: Write the failing test**

`test_format_signature_html_bolds_current_param`: build `SignatureInfo("Actor", "Actor(image, pos=None, anchor=None)", ("image", "pos=None", "anchor=None"), 1, "")` and assert output contains `<b>pos=None</b>` and equals the escaped signature with only that span bolded. Also assert a param containing `<` is escaped (no raw `<` except the `<b>` tags).

- [ ] **Step 2: Run to verify failure**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/interface/test_completion.py -q -k signature`
Expected: FAIL (function missing).

- [ ] **Step 3: Implement the popup**

A borderless `QListWidget` created lazily as a child of the editor, positioned at the cursor (use `SendScintilla(QsciScintilla.SCI_GETCARETPOSITION)`/`SCI_POINTXFROMPOSITION`-style calls available in the pinned QScintilla, falling back to `cursorRect()`-equivalent font-metrics positioning if a call is unavailable — verify by running, not by assumption), width ≥ 320px, max height ~10 rows, clamped to the widget. Each row shows `name` with `kind` in a muted suffix; the doc pane below the list shows the selected item's `signature` (or `description`) and the first paragraph of its `docstring`, word-wrapped. `accept_completion_item`: replace the current identifier suffix (text after the last `.` or whitespace/`(` on the line, up to the cursor) with `item.insert_text` via `SendScintilla(SCI_REPLACESEL, ...)` after selecting that range with `SendScintilla(SCI_SETSEL, ...)`; then hide. While visible, intercept Up/Down/Enter/Tab/Esc in `keyPressEvent` *before* the Task 3 trigger logic; when hidden, none of those keys change behaviour. Signature help: when Task 3's signature request returns `SignatureInfo`, show its `format_signature_html` via `QToolTip.showText` at the cursor position; hide the tooltip when the popup shows, the cursor leaves the call, or a new signature arrives.

- [ ] **Step 4: Run tests + offscreen launch check**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/interface/ -q` and launch Mu offscreen (`QT_QPA_PLATFORM=offscreen`) far enough to create an editor widget without errors. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mu/interface/editor.py mu/interface/completion.py tests/interface/test_completion.py
git commit -m "feat: completion popup with docs and signature help"
```

### Task 5: Mode context wiring; delete the static API lists

**Files:**
- Modify: `mu/modes/base.py` (add class attribute `completion_mode = "python"` to `BaseMode`), `mu/modes/pygamezero.py` (`completion_mode = "pygamezero"`), `mu/modes/python3.py` / `mu/modes/debugger.py` (rely on the base default; remove their `api()` overrides)
- Modify: `mu/interface/editor.py` — delete `set_api()` (line ~271), remove the `QsciAPIs` construction; completion context is set only via `set_completion_context` (Task 3)
- Modify: every call site of `.api()` / `set_api` in `mu/` — enumerate with `git grep -nE "\\.api\\(\\)|set_api" -- mu/` before editing (known sites: `mu/interface/main.py` `change_mode` ~line 1198, `mu/logic.py` tab-creation paths that pass `mode.api()` into `add_tab`, `mu/modes/pygamezero.py`/`python3.py`/`debugger.py` `api()` definitions). Replace each with: on mode change, for each widget call `widget.set_completion_context(mode.completion_mode, venv_root)` where `venv_root` is `mu.virtual_environment.venv.path` if that directory exists else `None`; tab creation passes no api argument (remove/ignore the parameter at the `add_tab` definition in `mu/interface/main.py` if it becomes unused).
- Delete: `mu/modes/api/` (whole package: `__init__.py`, `shared.py`, `python3.py`, `pi.py`, `pygamezero.py`)
- Modify: `setup.py` packages list (remove `"mu.modes.api"`), `docs/api.rst` (remove the `mu.modes.api` automodule section)
- Test: `tests/test_logic.py`, `tests/interface/` (update api-related expectations), `tests/modes/test_pygamezero.py` / `test_python3.py` (remove `api()` assertions)

**Interfaces:**
- Consumes: `set_completion_context(mode, venv_root)` (Task 3), `mu.virtual_environment.venv` (existing singleton; `venv.path` attribute — confirm by grep `venv\\.path` in `mu/`).
- Produces: no `api()` method needed by core code; `BaseMode.completion_mode` is `"python"` by default and `"pygamezero"` only on `PyGameZeroMode`.

- [ ] **Step 1: Enumerate and update the failing tests first**

Run the grep above and record every site. Update tests that assert on `mode.api()` contents or `widget.set_api` (delete api-content assertions — per owner condition, no traces of the static lists in tests either). Run: `pytest tests/modes/test_pygamezero.py tests/modes/test_python3.py tests/test_logic.py tests/interface/ -q`. Expected: FAIL at the api assertions before the code change.

- [ ] **Step 2: Rewire modes and core call sites**

Apply the edits listed above exactly; `Debugger` inherits `"python"` context from `BaseMode`.

- [ ] **Step 3: Delete the api package and fix packaging/docs**

Delete `mu/modes/api/`; remove `"mu.modes.api"` from `setup.py` packages; trim the `mu.modes.api` section from `docs/api.rst`. Run: `git grep -nE "modes\\.api|set_api|\\.api\\(\\)" -- mu/ tests/` — expected: nothing in `mu/` or `tests/`.

- [ ] **Step 4: Run tests**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/ -q`
Expected: PASS modulo Plan 1 baseline failures.

- [ ] **Step 5: Commit**

```bash
git add -A mu setup.py docs/api.rst tests
git commit -m "refactor: replace static API lists with Jedi completion context"
```

### Task 6: Snippets, dependency, docs, and final smoke verification

**Files:**
- Modify: `mu/interface/completion.py` (append snippet items in `get_completions` for `mode == "pygamezero"` when the prefix is a bare identifier, i.e. the char before the identifier is not `.`)
- Modify: `setup.py` (add the Task 1 `JEDI_PIN` to `install_requires`, e.g. `"jedi==0.19.2"` with the exact resolved specifier)
- Modify: `docs/modes.rst` (short completion paragraph per kept mode), `CHANGES.rst` (entry mirroring existing format)
- Test: `tests/interface/test_completion.py` (snippet test)

**Interfaces:**
- Consumes: Tasks 2–5.
- Produces: snippet `CompletionItem`s with `kind="snippet"` and these exact `insert_text` templates: `def draw():\n    `, `def update(dt):\n    `, `def on_key_down(key):\n    `, `def on_mouse_down(pos, button):\n    `, `def on_mouse_move(pos):\n    ` (names: `draw`, `update`, `on_key_down`, `on_mouse_down`, `on_mouse_move`).

- [ ] **Step 1: Write the failing snippet test**

Assert: `get_completions("def dr", <tmp>/g.py, 1, 6, "pygamezero")` contains a `kind="snippet"` item named `draw`; and `get_completions("screen.dr", ..., "pygamezero")` contains **no** snippet items. Run it; expected FAIL.

- [ ] **Step 2: Implement snippets + dependency + docs**

Append the five snippet items (filtered by the current prefix inside `get_completions`, after Jedi results, deduplicated by name with the snippet losing to a real Jedi item of the same name). Add `JEDI_PIN` to `setup.py`. Update `docs/modes.rst` and `CHANGES.rst`.

- [ ] **Step 3: Run the full suite**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/ -q`
Expected: PASS modulo Plan 1 baseline.

- [ ] **Step 4: Manual smoke checklist (record in the PR)**

In the py38 venv build: (1) Python mode — `import math` then `math.` lists members with docs; own function names complete; `Actor`-free signature help inside `print(`; (2) Pygame Zero mode — `screen.` lists `draw`/`fill` with docs, `Actor(` shows signature help bolding the current parameter, `alien = Actor(...)` then `alien.` suggests Actor members (`pos`, `angle`, `move`, …), `def dr` offers the `draw` snippet; (3) Ctrl+Space forces the popup, Esc dismisses, Enter accepts only when open; (4) unsaved tab completes; (5) rename Mu's venv folder away temporarily — completion still works from the host environment, then restore; (6) type in a large file — no visible lag/freeze; (7) Play a Pygame Zero sample and run/debug a Python sample (regression check).

- [ ] **Step 5: Commit and push**

```bash
git add -A mu setup.py docs CHANGES.rst tests
git commit -m "feat: Pygame Zero completion snippets and Jedi dependency"
git push origin HEAD
```

## Self-review notes

- Spec §7.3 coverage: engine+async → Tasks 2–3; popup/detail/signature → Task 4; stub → Task 2 (spike-verified in Task 1); mode-context replacement of `api()` → Task 5; snippets (builder's-call list, locked here) → Task 6; degradation behaviour → Tasks 2–3 + Review Focus tests; spec §8 smoke items → Task 6 Step 4.
- Type consistency: `CompletionItem`/`SignatureInfo` fields, `get_completions`/`get_signatures` argument order, `set_completion_context(mode, venv_root)`, and `completion_mode` values (`"python"`/`"pygamezero"`) are identical in every task that mentions them.
- Proportion: bodies are given only where the spec fixes exact values (popup triggers, snippet texts, stub member lists); algorithms the tests determine (Jedi mapping/filtering internals) are described as behaviour, leaving the implementer one reasonable way to write them.
- Owner condition check: Task 5 deletes the entire static `mu/modes/api/` package and its test assertions — no traces of the replaced system remain (grep gate in Task 5 Step 3).
