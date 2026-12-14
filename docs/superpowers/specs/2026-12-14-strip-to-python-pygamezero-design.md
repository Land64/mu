# Strip Mu to Python + Pygame Zero, and Replace Completion with Jedi — Design

Date: 2026-12-14
Status: Draft for approval (nothing is built until this is approved)
Fork: https://github.com/Land64/mu (origin), upstream https://github.com/mu-editor/mu (upstream)

## 1. Intent and why

This fork of Mu will only ever be used for two things: plain **Python 3** and
**Pygame Zero** games. Everything else Mu ships — hardware/microcontroller
modes and the Flask web mode — is dead weight: more code to break, more
dependencies to pin, more surface area in the mode picker that serves no
purpose here.

Within those two modes, the single biggest problem is the editor's
autocomplete ("auto-fill"). In the owner's words it is terrible, it barely
does anything, it is missing a lot of detail, and it is not very user
friendly. Fixing completion — to standards a modern editor sets — matters
more than any Pygame Zero runner nicety, and the strip-down should happen
first so that work is done on the smallest possible codebase.

## 2. Goals

1. The mode picker offers exactly two modes: **Python** and **Pygame Zero**.
2. All other modes and everything only they use are deleted from the fork
   (code, API lists, venv packages, icons/examples, contrib libraries,
   tests, docs references).
3. Autocomplete is replaced with a context-aware engine (Jedi) that:
   - triggers immediately after `.` and while typing identifiers;
   - understands the file being edited (imports, variables, own
     functions/classes) and the packages available in Mu's venv;
   - understands Pygame Zero's injected globals (`Actor`, `screen`,
     `keyboard`, `clock`, `images`, `sounds`, `music`, `animate`, `Rect`,
     `ZRect`, `mouse`, `keys`, `keymods`, `exit`), so that e.g. after
     `alien = Actor('alien', (100, 100))`, typing `alien.` suggests
     Actor members;
   - shows detail: kind of symbol, signature, and docstring/doc summary
     in the completion popup and in signature help while typing `(...)`;
   - never blocks typing (results computed off the UI thread, stale
     results discarded);
   - supports manual trigger (Ctrl+Space), Esc to dismiss, and
     Enter/Tab/click to accept only while the popup is open.
4. Python mode keeps working end-to-end (run, REPL, and the visual
   debugger), and Pygame Zero mode keeps working end-to-end (Play runs
   the game with `python -m pgzero` in Mu's venv, asset-folder buttons
   remain).
5. Code from upstream `master` that is kept should stay recognisable,
   so future upstream fixes can still be merged where sensible.
6. The app keeps running on any machine it already runs on: Mu's
   existing operating-system and Python support, and its way of
   working/installing (including a bundled interpreter in official
   installers), are unchanged by this project.

## 3. Non-goals and anti-goals

Non-goals (explicitly out of this project):

- Merging Python and Pygame Zero into a single mode. They stay two
  picker entries, as today.
- Replacing the QScintilla editor widget, moving to PyQt6, or adopting
  an LSP client framework (see Approaches).
- A Pygame Zero asset manager/preview UI, or other Pygame Zero runner
  improvements beyond what completion needs. (Possible future project.)
- Rebranding the app. It stays "Mu" in this project.
- Regenerating translations/locales. New strings may be untranslated
  initially; locale files are left alone.
- Installer/packaging redesign beyond removing what deleted modes
  needed (e.g. Flask wheels).

Anti-goals (things that would make this a failure even if it "works"):

- Python debugging or the Python REPL breaking as a side effect of
  deleting modes.
- Typing lag or freezes caused by synchronous completion.
- Shipping a completion popup that is the old static list in disguise:
  suggestions that ignore the code being written.
- A strip so aggressive that kept code is restructured gratuitously,
  making future upstream merges painful.
- Old saved Mu sessions (which may name a deleted mode) crashing on
  startup instead of falling back to Python mode.
- Narrowing where Mu runs: dropping any currently supported OS or
  Python version, or requiring a newer host stack than Mu already
  uses, as a side effect of this work.

## 4. Constraints and current state (verified in the code)

- Modes are plug-ins registered in one dict, `setup_modes()` in
  `mu/app.py` (11 entries today: python, snek, circuitpython, microbit,
  esp, web, pyboard, debugger, pygamezero, lego, pico). The picker
  (`mu/interface/main.py: select_mode` / `ModeSelector`) is built from
  that dict, so stripping is mostly deletion plus unwiring.
- The 8 modes to delete total **10,277 lines across 23 files**
  (`mu/modes/<mode>.py`, `mu/modes/api/<api>.py`,
  `tests/modes/test_<mode>.py`), before counting `mu/contrib/`
  (esptool, microfs, uflash — used only by hardware modes, with one
  import from `mu/modes/base.py`), mode icons and example files under
  `mu/resources/`, and micro:bit-specific code in `mu/logic.py`
  (`microbit_runtime` session/setting handling and the
  `from microbit import *` flake8 expansion).
- `mu/modes/base.py` is shared: it contains `BaseMode` (used by the
  keepers) and a MicroPython serial base class (used only by deleted
  modes, ~from line 374 on). The strip must split these, keeping only
  what Python/PygameZero/Debugger use.
- The Debugger is not a user-facing mode in this design: Python mode
  has `has_debugger = True` and switches into `DebugMode`
  (`mu/modes/python3.py` `debug()`), so the debugger code stays as
  Python's internal feature and must not appear as a third picker
  entry.
- Completion today is QScintilla's static lists only:
  `mu/interface/editor.py` sets `setAutoCompletionThreshold(2)` and
  `AcsAll`, and `set_api()` loads `QsciAPIs` from each mode's `api()`
  list (`mu/modes/api/*.py`, generated years ago:
  `utils/pgzero_api.py` etc.). There is no Jedi/LSP/introspection
  anywhere in the codebase. The Pygame Zero list is module-qualified
  (`actor.Actor(...)`, `clock.schedule(...)`) and contains scraped junk
  (`clock.heapq`, `actor.cos`), while real Pygame Zero code uses bare
  injected globals and the user's own objects — which a static list
  can never resolve. `mu/interface/main.py: change_mode` re-applies
  `mode.api()` to every tab on mode switch; this contract is what the
  new engine replaces.
- Mu's user venv is created from the host interpreter
  (`mu/virtual_environment.py create_venv`, and a version check
  enforces host version == venv version). Baseline packages installed
  into it come from `mu/wheels/__init__.py: mode_packages`
  (pgzero+pygame pin, flask, ipykernel, ipython_genutils);
  `ensure_key_modules()` imports each entry's module name to verify.
  Removing Web mode therefore also removes the flask entry; Python's
  REPL still needs ipykernel.
- The pinned stack is vintage: `setup.py` requires Python `>=3.5,<3.9`,
  PyQt5 `==5.13.2`, QScintilla `==2.11.3`, qtconsole `==4.7.7`,
  ipykernel `<6`, and `mu/wheels` pins `pygame<2.1.3` (a macOS 10.x
  workaround, issue #2423). The development machine for this fork runs
  Python 3.11.6 with pgzero 1.2.1, pygame 2.6.1 and jedi 0.20.0
  already installed and importable, i.e. Mu as pinned cannot be
  installed on it directly; development/testing therefore needs its
  own environment matching Mu's existing stack (§7.1), while the
  shipped app's support stays exactly what upstream Mu already
  offers. The owner has decided this explicitly: this project does
  not modernise the host stack or narrow supported machines (§6, D1).
- Upstream Mu's HEAD commit is "Mark project as no longer maintained",
  so there is no upstream momentum to wait for; this fork steers.

## 5. Approaches considered

### Approach 1 — Strip, then Jedi-backed completion (CHOSEN)

Delete the 8 modes, then replace QScintilla's static `QsciAPIs` lists
with a Jedi-backed completer running against the code in the active
tab plus a shipped Pygame Zero stub that declares the injected
globals. Trade-off: the only approach that fixes "missing detail /
not user friendly" at the root (context, signatures, docs, your own
objects), at the cost of the most new code and an async design.

### Approach 2 — Strip, then hand-fix the static lists (rejected)

Curate correct Python/Pygame Zero API lists with bare-global names,
clean the junk, improve call-tip text. Cheapest and works on the
vintage stack, but still cannot understand the user's code:
`alien.`, locals and library imports complete badly forever. It
papers over the complaint instead of fixing it.

### Approach 3 — Strip, then replace the editor with an LSP-based one (rejected)

Largest and riskiest: fighting Mu's highlighting/themes/debugger
markers and rebuilding editor behaviour for marginal gain over
Approach 1 in a two-mode fork. Rejected for this project; nothing
prevents revisiting it later.

## 6. Decisions made

- **Chosen approach: 1**, sequenced strip-first (user's pick, 2026-12-14).
- The two kept modes stay separate picker entries; no merge, no rename.
- Debugger stays, as Python mode's internal feature only, excluded
  from picker entries.
- QScintilla, PyQt5, themes, highlighting and debugger markers are
  untouched by this project (host stack frozen per D1).
- Work lands on the fork in reviewable phases (§7), each phase leaving
  the app runnable, and is pushed to `Land64/mu`.
- **D1 decided by the owner (2026-12-14): keep Mu's existing stack and
  machines.** No host-stack modernisation, no dropped OS/Python
  support, no change to how Mu already runs/installs. New code (Jedi
  integration included) must work within Mu's existing pinned range
  (Python `<3.9`, etc.); any future stack change is a separate,
  explicit decision, not a side effect of this project.

## 7. Design

### 7.1 Phase 0 — Environment spike, within the frozen host stack (Decision D1, decided)

Before Phase 2 can be planned properly, a short spike (throwaway code
allowed, conclusions written into the implementation plan) must settle:

1. Can Mu's editor run/test in a development environment matching
   Mu's existing pinned stack (a Python 3.8-class interpreter, since
   `python_requires` is `<3.9`), separate from the dev machine's
   Python 3.11 installation? The shipped stack itself is not changed.
2. QScintilla integration route for the completion popup: driving the
   built-in autocompletion by rebuilding a `QsciAPIs` per query, vs a
   custom popup widget owned by the editor widget. Pick whichever
   spike proves can do: `.`-trigger, keyboard/mouse acceptance, doc
   pane, and no interference with Enter/Esc.
3. Jedi injection of Pygame Zero globals: ship a stub module declaring
   the injected names (types/signatures for `Actor`, `screen`,
   `keyboard`, `clock`, `images`, `sounds`, `music`, `animate`, …,
   sourced from the installed pgzero's real signatures where
   practical), and make Jedi see it — e.g. a generated preamble import
   in the analysed source (with line-offset correction) and/or the
   stub's directory on Jedi's project path. Fallback if Jedi inference
   through the stub fails for instance attributes: merge a small
   static set of Pygame Zero global/member completions with Jedi
   results. The spike must demonstrate `alien.` → Actor members.
4. Where Jedi looks: the file's path plus Mu's venv site-packages
   (completed against the packages the game/Python code will actually
   run with), falling back to the host environment before the venv
   exists.

**Decision D1 — host stack (decided by the owner, 2026-12-14): keep
what Mu already does.** Mu keeps running on any machine it already
runs on, with its existing supported OS/Python range and its existing
pins/install model unchanged (`python_requires >=3.5,<3.9`, PyQt5/
QScintilla/qtconsole/ipykernel pins, `pygame<2.1.3` wheels pin,
bundled-interpreter installers). The earlier draft's suggestion to
modernise the stack for the dev machine's Python 3.11 is withdrawn.
Consequences the spike must work within, not around:

- Jedi must be a release compatible with Mu's frozen host Python
  (3.8-class in practice), and all new code must run on that Python
  (no newer-only syntax/APIs). The dev machine's separate Python
  3.11 + jedi 0.20.0 + pygame 2.6.1 installation is that machine's
  own user environment, not a target.
- Development/testing of Mu itself uses a matching 3.8-class
  environment on the dev machine; creating/using it is Phase 0
  plumbing, not a shipped change.
- If no frozen-stack-compatible Jedi can deliver the required
  behaviours (§7.1 items 2–3), Phase 0 stops and escalates to the
  owner. Narrowing supported machines or bumping the stack is the
  owner's separate future decision, never a unilateral side effect.

### 7.2 Phase 1 — Strip to Python + Pygame Zero (+ internal Debugger)

Delete, in one reviewable change-set (separate commits per logical
chunk are fine):

- Registrations/imports: `mu/app.py` `setup_modes()` and imports;
  `mu/modes/__init__.py` exports. Picker then shows Python and
  Pygame Zero only; ensure the Debugger is excluded from picker
  entries wherever `ModeSelector` is populated.
- Mode files: `mu/modes/{snek,circuitpython,microbit,esp,web,pyboard,
  lego,pico}.py` and `mu/modes/api/{snek,microbit,esp,flask,adafruit,
  pyboard,lego}.py` (api `__init__` updated accordingly; remaining api
  modules are removed in Phase 2 when the engine lands).
- Shared-base surgery: `mu/modes/base.py` keeps `BaseMode` as used by
  Python/PygameZero/Debugger; the MicroPython serial base class and
  the `microfs`/`serial` plumbing only it (and deleted modes) used
  are removed.
- Core unwiring: `mu/logic.py` micro:bit runtime setting/session keys
  and import-expansion hack; `mu/interface/main.py`
  `get_microbit_path`; any dialogs in `mu/interface/dialogs.py`
  referencing deleted hardware flows (the esptool packaging helper).
  Builder greps for every deleted short-name and proves no dangling
  references outside docs/locale/tests-to-delete.
- Packages: `mu/wheels/__init__.py` drops the flask entry (keeps
  pgzero, ipykernel, ipython_genutils; pygame pin per D1);
  `mu/virtual_environment.py` comments updated; `setup.py`
  dependencies only used by deleted modes removed (e.g.
  adafruit-board-toolkit if now unused — builder verifies by import
  grep, and does not remove anything still imported by kept code).
- Contrib/resources: `mu/contrib/` modules only used by deleted modes
  (esptool, uflash, microfs if orphaned) deleted; dead mode icons and
  per-mode example/template resources under `mu/resources/` deleted
  (notably the web templates); `MANIFEST.in`/`setup.py` package data
  adjusted if a package disappears entirely.
- Session safety: restoring a session whose saved mode no longer
  exists falls back to Python mode (test included).
- Tests/docs: delete `tests/modes/test_<deleted>.py`; update kept
  tests that referenced deleted modes (e.g.
  `tests/virtual_environment/` mode imports, `tests/test_logic.py`
  micro:bit flake cases, `tests/test_app.py` mode-dict expectations);
  trim `docs/modes.rst`/`docs/api.rst` to the kept modes (full docs
  rewrite is out of scope).

Exit criteria: app starts, picker shows exactly Python + Pygame Zero,
Python run/REPL/debug and Pygame Zero Play smoke checks pass, relevant
test suite passes, grep gate finds no references to deleted modes in
`mu/` (docs/locale may lag).

### 7.3 Phase 2 — Jedi completion with Pygame Zero stub

Replace the static-list contract end-to-end:

- **Engine module** (placement is builder's call; suggested
  `mu/interface/completion.py`): given (tab text, file path, cursor
  line/col, mode context), returns completions via Jedi
  (`Script.complete`) and signature help via Jedi's signature API.
  Runs off the UI thread (thread pool/`QRunnable`); each request
  carries a generation number and stale results are dropped; a short
  debounce while typing. Jedi environment/project is pointed at Mu's
  venv site-packages when present (§7.1 spike).
- **Mode context** replaces `mode.api()`: Python mode context = plain
  Jedi. Pygame Zero context = Jedi + the stub from §7.1 declared
  injected globals, so bare `Actor(`, `screen.`, `keyboard.`,
  `images.` and instances (`alien.`) complete with detail. The old
  `mu/modes/api/` lists and `EditorWidget.set_api()` are deleted once
  the new path covers both modes (`Window.change_mode` and
  `Editor.setup` wiring updated to set completion context instead).
- **Editor integration** (per spike outcome): popup with symbol kind,
  name, and a detail pane (signature + docstring summary from Jedi);
  signature help while inside a call, current parameter emphasised
  where Jedi provides it; triggers on `.` and on identifier typing
  (1+ chars — builder picks final threshold), Ctrl+Space manual;
  Esc closes; Enter/Tab accept only when popup visible; mouse click
  accepts; accepting never inserts for `alien.`-style qualified names
  beyond the member name. Fallback static word-from-document
  suggestions may remain under the same popup if trivial.
- **Snippets (small, builder's call on final list):** Pygame Zero
  lifecycle templates (`def draw():`, `def update():`,
  `def on_key_down(key):`, `def on_mouse_down(pos):`) offered as
  completions. Keep the list tiny and predictable.
- **Failure behaviour:** any Jedi error, missing venv, or unsaved
  scratch buffer degrades to document-word completion, never to a
  crash or a frozen UI; errors are logged.

Exit criteria are the measurable behaviours in §2/§8.

### 7.4 Explicitly left to the builder

- Exact module/class layout for the engine and popup; thread-pool
  sizing, debounce interval, thresholds.
- Stub file location/format and generation approach (hand-written
  `.py` stub vs `.pyi`), as long as spike-proven behaviour holds.
- Final snippet list; whether document-word fallback is included.
- Commit slicing within phases and PR/branch mechanics on the fork.
- Version bump/changelog wording.

## 8. Verification

Automated:

- Kept test suite passes (editor/logic/app/modes python3+pygamezero+
  debug, virtual_environment), with deleted-mode tests removed and
  references updated — no skipped-to-pass cheating.
- New unit tests: mode registry = {python, pygamezero, debugger};
  session restore with a deleted mode name falls back to Python;
  completion engine against temporary files — `import math` →
  `math.` members; `x = []` → list methods; own function/variable
  names; Pygame Zero stub cases (`Actor(`, `screen.`,
  `alien = Actor(...)` then `alien.` → Actor members) with a fake or
  real Jedi as the spike dictates; stale-result discarding.

Manual smoke checklist (Windows dev machine, recorded in the PR):

1. Launch Mu from source; picker shows only Python and Pygame Zero.
2. Python mode: run a script, use the REPL, set a breakpoint and
   debug (proves internal Debugger intact).
3. Pygame Zero mode: open/run a sample game with Play; asset buttons
   still open the right folders.
4. Completion: `screen.` lists drawing members with docs; `Actor(`
   shows signature help; `alien.` suggests Actor members; Ctrl+Space
   forces the popup; Esc dismisses; Enter accepts only when open;
   typing stays responsive in a large file.
5. Open a crafted old session naming e.g. `microbit` mode → opens in
   Python mode, no crash.

## 9. Risks

- **Frozen-stack Jedi may be limited (D1).** The Jedi release that
  supports Mu's existing Python range is older and may lack newer
  APIs/behaviour. Mitigated by the Phase 0 spike proving the required
  behaviours on that stack first, with the merged-static fallback
  (§7.1 item 3) and a stop-and-escalate rule: any stack change comes
  back to the owner as a separate decision.
- **Jedi stub injection doesn't infer instance types** for injected
  globals. Mitigated by the §7.1 spike demonstrating `alien.` first,
  with the merged-static fallback defined.
- **QScintilla popup limits** (no doc pane / awkward acceptance keys).
  Mitigated by spike choosing between built-in API-driven completion
  and a custom popup before Phase 2 is planned in detail.
- **Performance**: Jedi on every keystroke in big files. Mitigated by
  debounce, off-thread execution, generation discarding, and the
  manual smoke check in a large file.
- **Deleting too much**: shared helpers in `base.py`/`logic.py` used
  by kept modes. Mitigated by grep gates, kept-mode smoke checks
  (run/REPL/debug/Play) at Phase 1 exit, and upstream remaining
  available as `upstream` remote for diffing/restoring snippets.

## 10. Decisions closed

- **D1 (host stack, §7.1): decided by the owner — keep what Mu
  already does.** Existing OS/Python support, pins and install model
  are unchanged; the draft's Python 3.11 modernisation suggestion is
  withdrawn. Everything else in this design is either decided above
  or explicitly left to the builder in §7.4, pending the builder
  check and the owner's approval of this document.
