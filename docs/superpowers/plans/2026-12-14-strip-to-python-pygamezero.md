# Strip to Python + Pygame Zero Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Delete Mu's eight non-Python/Pygame-Zero modes and everything only they used, leaving a picker with exactly Python and Pygame Zero (Debugger internal to Python), with no orphaned tests, resources, or references.

**Architecture:** Mu modes are plug-ins registered in `setup_modes()` (`mu/app.py`) and the picker/editor are generic over that dict, so the strip is: shrink the registry, delete the mode/API/contrib/resource files, split the shared `mu/modes/base.py`, unwind core references (micro:bit session/logic, dialogs), drop now-unused packages, and delete/update the tests and docs that referenced the removed modes. The static `mu/modes/api/` lists for the *kept* modes stay until Plan 2 (Jedi completion) replaces them.

**Tech Stack:** Python 3.8-class (Mu's existing pinned range, see Global Constraints), PyQt5/QScintilla (unchanged), pytest.

**Spec:** `docs/superpowers/specs/2026-12-14-strip-to-python-pygamezero-design.md` (Plan 2 of 2; this plan is Phase 1 + the Phase 0 environment setup from §7.2 of the spec)

## Global Constraints

- The mode picker shows exactly two modes: Python (`python`) and Pygame Zero (`pygamezero`). The Debugger (`debugger`) remains registered internally for Python mode's debug feature and is never a picker entry.
- **Keep what Mu already does (owner decision D1):** no host-stack modernisation, no dropped OS/Python support, no install-model change. `setup.py` keeps `python_requires=">=3.5,<3.9"` and the existing PyQt5/QScintilla/qtconsole/ipykernel pins; `mu/wheels/__init__.py` keeps the `pygame<2.1.3` pin. All new/kept code must run on a Python 3.8-class interpreter.
- QScintilla editor widget, themes, highlighting, and debugger markers are untouched except where a deleted mode forced a reference.
- No rebrand; Python and Pygame Zero stay separate modes (no merge).
- **Owner condition (2026-12-14): remove all traces of the removed modes' tests and crap** — their test files, fixtures, icons, examples, templates, contrib code, and references are deleted, not left orphaned in the repo.
- Every task ends with the app/test suite in its stated state and a commit. Work is pushed to `origin` (`Land64/mu`) at the end of Task 6.

## Review Focus

1. A saved session naming a deleted mode (e.g. `"microbit"`) opens in Python mode — no crash, no mode-picker popup. Exercised in Task 2.
2. Python mode's Debug button still enters the (internal) Debugger after the `base.py` split. Exercised in Task 3 (kept-mode tests) and Task 6 (manual smoke).
3. Pygame Zero Play still launches the game after `base.py`/contrib deletions. Exercised in Task 4 (kept-mode tests) and Task 6 (manual smoke).
4. The picker never offers Debugger as a third entry. Exercised in Task 2.
5. No import/reference to a deleted module remains anywhere in `mu/` or `tests/` (a stray reference is a startup crash). Exercised by the Task 6 grep gates.

---

### Task 1: Development environment and baseline

**Files:**
- Create: (outside the repo) a Python 3.8-class virtualenv for running Mu/tests
- Modify: none

**Interfaces:**
- Consumes: nothing.
- Produces: a working interpreter+venv path used by every later task's test commands (recorded in the task/PR notes, not committed).

- [ ] **Step 1: Find or install a Python 3.8-class interpreter**

Try in order: `py -3.8 --version`, then `uv python find 3.8`, then `uv python install 3.8`. Expected: one prints a 3.8.x version. If none succeeds, record that as a Task 1 blocker in the PR notes and stop — do not silently substitute Python 3.11 for Mu itself (its pins require `<3.9`); 3.11 remains only the owner's unrelated user environment.

- [ ] **Step 2: Create the dev venv and install Mu with tests extra**

```powershell
uv venv --seed --python 3.8 C:\Users\root\AppData\Local\Temp\opencode\mu38
C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pip install -e ".[tests]"
```
Run from the repo root. Expected: install completes using the existing pins in `setup.py` (no pin changes).

- [ ] **Step 3: Record the baseline for kept-mode tests**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/modes/test_python3.py tests/modes/test_pygamezero.py tests/modes/test_debug.py tests/test_app.py -q`
Expected: pass, or a small recorded set of pre-existing failures. Write the outcome in the PR/task notes; do not fix unrelated failures in this plan.

- [ ] **Step 4: Confirm the tree is untouched**

Run: `git status --short`
Expected: clean (the venv lives outside the repo). No commit for this task.

### Task 2: Mode registry, picker exclusion, session fallback

**Files:**
- Modify: `mu/app.py:50-62` (imports), `mu/app.py:247-266` (`setup_modes`)
- Modify: `mu/modes/__init__.py` (exports)
- Modify: `mu/logic.py:905-911` (`Editor.restore_session` unknown-mode branch)
- Modify: the `Editor.select_mode` method in `mu/logic.py` (grep `def select_mode` for the exact site) — filter internal modes out of the dict passed to the view
- Test: `tests/test_app.py` (setup-modes expectation), `tests/test_logic.py` (restore-session tests)

**Interfaces:**
- Consumes: `setup_modes(editor, view) -> dict[str, BaseMode]` returning exactly `{"python", "pygamezero", "debugger"}`.
- Produces: `Editor.modes` with those three keys; `restore_session` sets `self.mode = "python"` for any unknown saved mode; the view's mode picker receives a dict without `"debugger"`.

- [ ] **Step 1: Write/adjust the failing tests**

In `tests/test_app.py`, assert (adjusting the existing setup-modes test): `set(setup_modes(mock_editor, mock_view)) == {"python", "pygamezero", "debugger"}`. In `tests/test_logic.py`, add/adjust a restore-session test: with `settings.session = {"mode": "microbit", ...}` (mirroring existing restore fixtures), `editor.restore_session()` results in `editor.mode == "python"` and the view's `select_mode` is not called. Add/adjust a select-mode test: the dict passed to `view.select_mode` has no `"debugger"` key.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/test_app.py tests/test_logic.py -q -k "mode or session"`
Expected: FAIL (registry still has 11 modes; unknown mode still opens the picker).

- [ ] **Step 3: Shrink the registry**

`mu/app.py`: remove imports of `CircuitPythonMode, MicrobitMode, ESPMode, WebMode, PyboardMode, LegoMode, PicoMode, SnekMode`; `setup_modes()` returns only `python`, `debugger`, `pygamezero`. `mu/modes/__init__.py`: export only `PythonMode, DebugMode, PyGameZeroMode`. `mu/logic.py` `restore_session`: replace the unknown-mode picker branch with `self.mode = "python"`. `Editor.select_mode`: pass `{k: v for k, v in self.modes.items() if not v.is_debugger}` to the view (DebugMode already sets `is_debugger = True`).

- [ ] **Step 4: Run the tests to verify they pass**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/test_app.py tests/test_logic.py -q`
Expected: PASS (other failures only if recorded as baseline in Task 1).

- [ ] **Step 5: Commit**

```bash
git add mu/app.py mu/modes/__init__.py mu/logic.py tests/test_app.py tests/test_logic.py
git commit -m "feat: reduce mode registry to Python and Pygame Zero"
```

### Task 3: Delete mode and API implementations; split base.py

**Files:**
- Delete: `mu/modes/snek.py`, `mu/modes/circuitpython.py`, `mu/modes/microbit.py`, `mu/modes/esp.py`, `mu/modes/web.py`, `mu/modes/pyboard.py`, `mu/modes/lego.py`, `mu/modes/pico.py`
- Delete: `mu/modes/api/snek.py`, `mu/modes/api/microbit.py`, `mu/modes/api/esp.py`, `mu/modes/api/flask.py`, `mu/modes/api/adafruit.py`, `mu/modes/api/pyboard.py`, `mu/modes/api/lego.py`
- Modify: `mu/modes/api/__init__.py` (remove deleted exports; keep `PYTHON3_APIS`, `SHARED_APIS`, `PI_APIS`, `PYGAMEZERO_APIS` — still used by kept modes until Plan 2)
- Modify: `mu/modes/base.py` (remove the MicroPython serial base class, ~line 374 to end of the class definitions that only deleted modes use; remove imports only it used — `from mu.contrib import microfs`, `from serial import Serial`, and QtSerialPort names — *only* if a grep proves no kept code uses them)
- Modify: `tests/virtual_environment/test_virtual_environment.py:447` (remove `web` from the imported-modes list: `[pygamezero, python3, web, debugger, dialogs, app, logic]` → without `web`)

**Interfaces:**
- Consumes: registry from Task 2.
- Produces: `mu/modes/base.py` exporting only what `python3.py`, `pygamezero.py`, `debugger.py` import; no module in `mu/` imports a deleted mode/API module.

- [ ] **Step 1: Delete the files and split base.py**

Delete the 15 files listed. In `mu/modes/api/__init__.py` remove the seven deleted imports/exports. In `mu/modes/base.py`, delete the MicroPython serial class (the class after `BaseMode` that deleted modes subclassed) and then grep the file for each of its imports (`microfs`, `Serial`, `QSerialPort`); remove an import only if the remaining file text has no other use.

- [ ] **Step 2: Fix the one kept test that imported a deleted mode**

Edit `tests/virtual_environment/test_virtual_environment.py` line 447 list as specified above.

- [ ] **Step 3: Verify no dangling imports in mu/**

Run: `python -c "import mu.modes, mu.app"` (py38 venv) and:
`git grep -nE "modes\.(snek|circuitpython|microbit|esp|web|pyboard|lego|pico)|api\.(snek|microbit|esp|flask|adafruit|pyboard|lego)" -- mu/`
Expected: import succeeds; grep returns nothing.

- [ ] **Step 4: Run kept-mode tests**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/modes/test_python3.py tests/modes/test_pygamezero.py tests/modes/test_debug.py tests/modes/test_base.py tests/virtual_environment/ -q`
Expected: PASS (modulo Task 1 baseline).

- [ ] **Step 5: Commit**

```bash
git add -A mu tests/virtual_environment/test_virtual_environment.py
git commit -m "refactor: delete removed mode implementations and MicroPython base"
```

### Task 4: Core unwiring (logic, interface, dialogs) and contrib deletion

**Files:**
- Modify: `mu/logic.py` — remove `EXPANDED_IMPORT`/microbit regex block (~lines 57-63), the `from microbit import *` handling in the flake-code path (~lines 392-404), `self.microbit_runtime` init (~line 800), its session restore (~lines 937-945), and its session/settings writes (~lines 1425, 1460, 1481-1493). Grep `microbit` in the file first; every hit goes.
- Modify: `mu/interface/main.py` — delete `get_microbit_path` (~line 446) and any caller.
- Modify: `mu/interface/dialogs.py` — delete the esptool packaging flow around line 458 (`"-mmu.contrib.esptool"`) and anything only it calls.
- Delete: `mu/contrib/esptool.py`, `mu/contrib/uflash.py`, `mu/contrib/microfs.py`, `mu/contrib/__init__.py` (package becomes empty)
- Modify: `setup.py` packages list — remove `"mu.contrib"` (done here so the tree stays installable)
- Test: `tests/test_logic.py` — delete the micro:bit flake-expansion test cases

**Interfaces:**
- Consumes: Task 3 state (no mode imports contrib anymore — verify by grep before deleting).
- Produces: no `microbit_runtime` in session/settings handling; no `mu.contrib` package; `setup.py` packages list matches the directories that remain.

- [ ] **Step 1: Prove contrib is orphaned, then delete it**

Run: `git grep -n "contrib" -- mu/`
Expected before deletion: only `mu/interface/dialogs.py` (handled below) and the already-deleted modes. Remove the dialogs esptool flow first, re-run the grep (expected: no hits in `mu/`), then delete the four `mu/contrib/` files and remove `"mu.contrib"` from `setup.py`.

- [ ] **Step 2: Unwire logic.py and main.py**

Delete every `microbit` reference in `mu/logic.py` listed above and `get_microbit_path` in `mu/interface/main.py`. If a settings default exists for `microbit_runtime` in `mu/settings.py`, delete it too (grep to confirm).

- [ ] **Step 3: Delete the now-dead logic tests**

In `tests/test_logic.py`, delete the test cases covering the microbit import expansion/flake handling removed in Step 2 (per the owner condition: no traces of removed modes' tests). Leave all other logic tests untouched.

- [ ] **Step 4: Run tests**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/test_logic.py tests/test_app.py tests/interface/ -q`
Expected: PASS (modulo baseline). Also `git grep -ni microbit -- mu/` returns nothing (historical mentions in `mu/locale/*.po` are out of scope and may remain).

- [ ] **Step 5: Commit**

```bash
git add -A mu setup.py tests/test_logic.py
git commit -m "refactor: remove microbit core wiring, dialogs flow and contrib package"
```

### Task 5: Packages, resources, and setup cleanup

**Files:**
- Modify: `mu/wheels/__init__.py:39-57` — remove the `flask` entry from `mode_packages` (keep `pgzero`, `ipykernel`, `ipython_genutils` and the `pygame<2.1.3` pin unchanged, per D1)
- Modify: `mu/virtual_environment.py` — update the stale "web mode needs Flask" comment (~line 961); no behaviour change (`ensure_key_modules` iterates `mode_packages`)
- Modify: `setup.py` — remove `adafruit-board-toolkit` (only `mu/modes/circuitpython.py` imported it) and `pyserial` and `requests` *only if* the Step 1 grep proves no kept code imports them
- Delete: `mu/resources/images/circuitpython.png`, `circuitpython.svg`, `esp.png`, `lego.png`, `microbit.png`, `pico.png`, `pyboard.png`, `snek.svg`, `web.png`
- Delete: `mu/resources/web/` (whole directory — Flask templates for the deleted Web mode)
- Modify: `MANIFEST.in` — remove lines covering only deleted files/dirs (keep `mu/resources/pygamezero/*`)

**Interfaces:**
- Consumes: Tasks 3–4 (nothing in `mu/` imports flask/serial/adafruit/requests for deleted modes).
- Produces: `wheels.mode_packages` = pgzero, ipykernel, ipython_genutils only; `setup.py` install deps have no deleted-mode-only entries.

- [ ] **Step 1: Prove which setup.py deps are now unused**

Run: `git grep -nE "adafruit_board_toolkit|import serial|from serial|import requests|from requests" -- mu/`
Expected: no hits outside `mu/contrib/` (already deleted). Any hit in kept code means keep that dep and note why in the commit message.

- [ ] **Step 2: Apply the deletions/edits**

Apply every file change listed above.

- [ ] **Step 3: Verify**

Run: `git grep -nE "flask|adafruit" -- mu/wheels/__init__.py setup.py` (expected: nothing) and `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/virtual_environment/ tests/modes/test_pygamezero.py -q` (expected: PASS modulo baseline — `test_pygamezero` proves the pgzero wheels entry survived intact).

- [ ] **Step 4: Commit**

```bash
git add -A mu setup.py MANIFEST.in
git commit -m "refactor: drop deleted-mode packages, icons and web resources"
```

### Task 6: Remove deleted-mode tests and docs traces; final gates

**Files:**
- Delete: `tests/modes/test_snek.py`, `test_circuitpython.py`, `test_microbit.py`, `test_esp.py`, `test_web.py`, `test_pyboard.py`, `test_lego.py`, `test_pico.py`
- Modify: `docs/modes.rst` (remove deleted-mode sections; keep Python, Pygame Zero, Debugger), `docs/api.rst` (remove automodule entries for deleted api modules), `CHANGES.rst` (add an entry describing the fork's mode removal, mirroring the existing format)
- Modify: any remaining kept test/doc file the Step 1 grep flags

**Interfaces:**
- Consumes: Tasks 2–5.
- Produces: test suite contains only kept-mode/core tests; docs describe only kept modes.

- [ ] **Step 1: Grep gates**

Run:
`git grep -niE "circuitpython|microbit|snek|pyboard|lego|\\bpico\\b" -- mu/ tests/` (expected: nothing)
`git grep -nE "\\b(esp|web)\\b" -- tests/modes/` (expected: nothing; word-boundary hits in unrelated kept tests are fixed individually if real mode references)
Expected: both empty after fixes. (`mu/locale/` and historical `CHANGES.rst` upstream entries are out of scope.)

- [ ] **Step 2: Delete the eight test files and trim docs**

Delete the files listed; edit `docs/modes.rst`, `docs/api.rst`, `CHANGES.rst` as specified.

- [ ] **Step 3: Run the full kept test suite**

Run: `C:\Users\root\AppData\Local\Temp\opencode\mu38\Scripts\python -m pytest tests/ -q`
Expected: PASS except failures already recorded in the Task 1 baseline.

- [ ] **Step 4: Manual smoke checklist (record results in the PR)**

Using the py38 venv: (1) launch Mu from source — picker shows only Python and Pygame Zero; (2) Python mode: run a script, use the REPL, set a breakpoint and debug; (3) Pygame Zero mode: run a sample game with Play, asset buttons open the right folders; (4) open a crafted session with `"mode": "microbit"` — opens in Python mode.

- [ ] **Step 5: Commit and push**

```bash
git add -A tests docs CHANGES.rst
git commit -m "chore: remove deleted-mode tests and docs traces"
git push origin HEAD
```
(`origin` is the fork, `Land64/mu`; branch is whatever Task 2's execution started on — push that branch.)

## Self-review notes

- Spec §7.2 coverage: registry/picker/session → Task 2; mode+API deletion → Task 3; base split → Task 3; core unwiring → Task 4; packages/resources → Task 5; tests/docs traces → Task 6; exit criteria (smoke + grep-clean) → Task 6 Steps 1/3/4. Spec §8 automated checks for this phase are the kept-suite runs; the completion-specific new tests belong to Plan 2.
- Owner condition ("remove all traces of the removed modes' tests and crap") is implemented as Tasks 3–6 deletions plus the Step 1 grep gates; kept modes' tests are *updated*, not deleted.
- No step renames an interface defined in an earlier task: `setup_modes` dict keys, `mode_packages`, and `restore_session` fallback are consistent throughout.
