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
import tempfile
from typing import NamedTuple, Tuple

try:
    import jedi
except Exception:  # pragma: no cover - protects against broken envs
    jedi = None

logger = logging.getLogger(__name__)

# Directory containing mu_pgzero_globals.py (this file's directory).
STUB_DIR = os.path.dirname(os.path.abspath(__file__))

_PGZERO_PREAMBLE = "from mu_pgzero_globals import *\n"

# Embedded copy of mu_pgzero_globals.py (kept in sync by
# test_embedded_stub_source_matches_stub_file); used to materialize
# the stub where the .py file is absent (e.g. frozen installers).
_STUB_SOURCE = '''"""
Pygame Zero globals stub for Jedi completion.

This module is NEVER imported by Mu at runtime. It exists so the Jedi
completion engine (mu/interface/completion.py) can understand the
names Pygame Zero injects into user games (see pgzero/builtins.py in
pgzero 1.2.1: Actor, Rect, ZRect, animate, clock, music, tone,
keyboard, images, sounds, mouse, keys, keymods, exit — plus screen,
which the pgzero runner sets on the game module).

Signatures/member lists mirror the real pgzero 1.2.1 implementations
(pgzero/actor.py, screen.py, clock.py, loaders.py, music.py,
animation.py, rect.py). Bodies are inert on purpose.
"""

# Only the names pgzero actually injects into games (pgzero/builtins.py
# plus screen, set by the runner) are exported by ``import *``.
__all__ = [
    "Actor",
    "Rect",
    "ZRect",
    "animate",
    "clock",
    "exit",
    "images",
    "keyboard",
    "keymods",
    "keys",
    "mouse",
    "music",
    "screen",
    "sounds",
    "tone",
]


class Rect:
    """A rectangle, as in pgzero.rect.Rect."""

    def __init__(self, left, top, width, height):
        self.left = left
        self.top = top
        self.width = width
        self.height = height
        self.right = left + width
        self.bottom = top + height
        self.centerx = left + width // 2
        self.centery = top + height // 2
        self.center = (self.centerx, self.centery)
        self.topleft = (left, top)
        self.topright = (self.right, top)
        self.bottomleft = (left, self.bottom)
        self.bottomright = (self.right, self.bottom)
        self.midtop = (self.centerx, top)
        self.midbottom = (self.centerx, self.bottom)
        self.midleft = (left, self.centery)
        self.midright = (self.right, self.centery)
        self.size = (width, height)

    def move(self, x, y):
        """Return a copy of the rect moved by (x, y)."""
        pass

    def move_ip(self, x, y):
        """Move the rect by (x, y) in place."""
        pass

    def copy(self):
        """Return a copy of the rect."""
        pass

    def collidepoint(self, *args):
        """Test whether a point is inside the rect."""
        pass

    def colliderect(self, other):
        """Test whether this rect collides with another rect."""
        pass

    def collidelist(self, others):
        """Return the index of the first rect in others that collides."""
        pass

    def clamp(self, *other):
        """Return a copy clamped inside another rect."""
        pass

    def clip(self, *other):
        """Return the intersection with another rect."""
        pass

    def union(self, *other):
        """Return the smallest rect covering this and another rect."""
        pass

    def inflate(self, x, y):
        """Return a copy inflated by (x, y)."""
        pass

    def contains(self, *other):
        """Test whether another rect is fully inside this one."""
        pass


class ZRect(Rect):
    """A floating-point friendly rect, as in pgzero.rect.ZRect."""

    pass


class Actor:
    """
    A sprite in a Pygame Zero game: an image with a position, anchor
    and angle. Extra positional keyword arguments such as topleft=,
    bottomright=, midtop= ... are also accepted.
    """

    def __init__(self, image, pos=None, anchor=None, **kwargs):
        self.image = image
        self.pos = pos
        self.anchor = anchor
        self.x = 0
        self.y = 0
        self.angle = 0
        self.width = 0
        self.height = 0
        self.top = 0
        self.bottom = 0
        self.left = 0
        self.right = 0
        self.centerx = 0
        self.centery = 0
        self.center = (0, 0)
        self.topleft = (0, 0)
        self.topright = (0, 0)
        self.bottomleft = (0, 0)
        self.bottomright = (0, 0)
        self.midtop = (0, 0)
        self.midbottom = (0, 0)
        self.midleft = (0, 0)
        self.midright = (0, 0)
        self.size = (0, 0)

    def draw(self):
        """Draw the actor on the screen."""
        pass

    def angle_to(self, target):
        """Return the angle from this actor's position to target, in degrees."""
        pass

    def distance_to(self, target):
        """Return the distance from this actor's pos to target, in pixels."""
        pass

    def move(self, x, y):
        """Return a copy of this actor's rect moved by (x, y)."""
        pass

    def move_ip(self, x, y):
        """Move this actor by (x, y)."""
        pass

    def collidepoint(self, *args):
        """Test whether a point is inside the actor."""
        pass

    def colliderect(self, other):
        """Test whether this actor collides with another rect/actor."""
        pass

    def collidelist(self, others):
        """Return the index of the first item in others that collides."""
        pass

    def copy(self):
        """Return a copy of the actor's rect."""
        pass


class _SurfacePainter:
    """screen.draw — drawing primitives bound to the screen surface."""

    def line(self, start, end, color):
        """Draw a line from start to end."""
        pass

    def circle(self, pos, radius, color):
        """Draw a circle."""
        pass

    def filled_circle(self, pos, radius, color):
        """Draw a filled circle."""
        pass

    def rect(self, rect, color):
        """Draw a rectangle outline. Takes a Rect object."""
        pass

    def filled_rect(self, rect, color):
        """Draw a filled rectangle. Takes a Rect object."""
        pass

    def text(
        self,
        text,
        pos=None,
        fontname=None,
        fontsize=None,
        sysfontname=None,
        antialias=True,
        bold=None,
        italic=None,
        underline=None,
        color=None,
        background=None,
        top=None,
        left=None,
        bottom=None,
        right=None,
        topleft=None,
        bottomleft=None,
        topright=None,
        bottomright=None,
        midtop=None,
        midleft=None,
        midbottom=None,
        midright=None,
        center=None,
        centerx=None,
        centery=None,
        width=None,
        widthem=None,
        lineheight=None,
        strip=None,
        align=None,
        owidth=None,
        ocolor=None,
        shadow=None,
        scolor=None,
        gcolor=None,
        alpha=1.0,
        anchor=None,
        angle=0,
    ):
        """Draw text. Keyword arguments are pgzero's ptext options
        (fontname/fontsize/color/align/anchor/alpha and friends)."""
        pass

    def textbox(
        self,
        text,
        rect,
        fontname=None,
        sysfontname=None,
        lineheight=None,
        anchor=None,
        bold=None,
        italic=None,
        underline=None,
        strip=None,
        **kwargs
    ):
        """Draw text sized to fit the given rect. Remaining keyword
        arguments are pgzero's ptext options."""
        pass


class _Screen:
    """Interface to the game screen (the injected ``screen`` global)."""

    def __init__(self):
        self.width = 0
        self.height = 0
        self.surface = None
        self.draw = _SurfacePainter()

    def clear(self):
        """Clear the screen to black."""
        pass

    def fill(self, color):
        """Fill the screen with a colour."""
        pass

    def blit(self, image, pos):
        """Draw an image or surface at pos."""
        pass


screen = _Screen()


class _Clock:
    """A clock used for event scheduling (the injected ``clock`` global)."""

    def schedule(self, callback, delay):
        """Schedule callback to be called once, after delay seconds."""
        pass

    def schedule_unique(self, callback, delay):
        """Schedule callback once, cancelling any existing identical event."""
        pass

    def schedule_interval(self, callback, delay):
        """Schedule callback to be called repeatedly every delay seconds."""
        pass

    def unschedule(self, callback):
        """Remove a scheduled callback."""
        pass

    def each_tick(self, callback):
        """Schedule callback to be called every tick."""
        pass

    def tick(self, dt):
        """Update the clock time and fire all scheduled events."""
        pass


clock = _Clock()


class _Keyboard:
    """Current keyboard state: each attribute is True while pressed."""

    a = False
    b = False
    c = False
    d = False
    e = False
    f = False
    g = False
    h = False
    i = False
    j = False
    k = False
    l = False
    m = False
    n = False
    o = False
    p = False
    q = False
    r = False
    s = False
    t = False
    u = False
    v = False
    w = False
    x = False
    y = False
    z = False
    zero = False
    one = False
    two = False
    three = False
    four = False
    five = False
    six = False
    seven = False
    eight = False
    nine = False
    space = False
    up = False
    down = False
    left = False
    right = False
    returning = False
    escape = False
    lshift = False
    rshift = False
    lctrl = False
    rctrl = False
    lalt = False
    ralt = False


keyboard = _Keyboard()


class _Loader:
    """Resource loader used for images and sounds."""

    def load(self, name, *args, **kwargs):
        """Load and return the named resource."""
        pass


images = _Loader()
sounds = _Loader()


class _Music:
    """Music playback (the injected ``music`` module global)."""

    def play(self, name):
        """Play a music file from the music folder, looping."""
        pass

    def play_once(self, name):
        """Play a music file once."""
        pass

    def queue(self, name):
        """Queue a music file to play after the current one."""
        pass

    def is_playing(self, name):
        """Return True if the named track is playing."""
        pass

    def pause(self):
        """Pause music playback."""
        pass

    def unpause(self):
        """Resume music playback."""
        pass

    def fadeout(self, seconds):
        """Fade music out over the given number of seconds."""
        pass

    def stop(self):
        """Stop music playback."""
        pass

    def get_volume(self):
        """Return the current music volume."""
        pass

    def set_volume(self, volume):
        """Set the music volume (0.0 to 1.0)."""
        pass

    def get_pos(self):
        """Return the current playback position in milliseconds."""
        pass

    def set_pos(self, pos):
        """Set the playback position in milliseconds."""
        pass


music = _Music()


class _Tone:
    """Simple tone generation (the injected ``tone`` global)."""

    def play(self, pitch, duration):
        """Play a pitch (note name or frequency) for duration seconds."""
        pass


tone = _Tone()


class Animation:
    """An animation manager for object attribute animations."""

    def __init__(self, object, tween="linear", duration=1, on_finished=None, **targets):
        pass

    def update(self, dt):
        """Advance all tweens in this animation by dt seconds."""
        pass

    def stop(self, complete=False):
        """Stop the animation."""
        pass


def animate(object, tween="linear", duration=1, on_finished=None, **targets):
    """
    Animate object attributes over time. Each keyword argument is a
    target attribute to tween to its given value.
    """
    pass


class _Mouse:
    """Mouse button constants (the injected ``mouse`` global)."""

    LEFT = 1
    MIDDLE = 2
    RIGHT = 3


mouse = _Mouse()


class _Keys:
    """Key constants (the injected ``keys`` global)."""

    a = 0
    b = 0
    c = 0
    d = 0
    e = 0
    f = 0
    g = 0
    h = 0
    i = 0
    j = 0
    k = 0
    l = 0
    m = 0
    n = 0
    o = 0
    p = 0
    q = 0
    r = 0
    s = 0
    t = 0
    u = 0
    v = 0
    w = 0
    x = 0
    y = 0
    z = 0
    space = 0
    up = 0
    down = 0
    left = 0
    right = 0
    returning = 0
    escape = 0


keys = _Keys()


class _Keymods:
    """Keyboard modifier constants (the injected ``keymods`` global)."""

    shift = 0
    ctrl = 0
    alt = 0
    meta = 0


keymods = _Keymods()


def exit():
    """Exit the game."""
    pass
'''

_RESOLVED_STUB_DIR = None


def _ensure_stub_dir():
    """
    Return a directory containing mu_pgzero_globals.py for Jedi.

    Normally that is this module's own directory. In frozen/bundled
    builds the .py file may not exist on disk (it is never imported),
    so materialize the embedded copy into a temp cache directory.
    """
    global _RESOLVED_STUB_DIR
    if _RESOLVED_STUB_DIR is not None:
        return _RESOLVED_STUB_DIR
    stub_path = os.path.join(STUB_DIR, "mu_pgzero_globals.py")
    if os.path.isfile(stub_path):
        _RESOLVED_STUB_DIR = STUB_DIR
        return _RESOLVED_STUB_DIR
    cache_dir = os.path.join(
        tempfile.gettempdir(), "mu-pgzero-stub"
    )
    os.makedirs(cache_dir, exist_ok=True)
    with open(os.path.join(cache_dir, "mu_pgzero_globals.py"), "w") as f:
        f.write(_STUB_SOURCE)
    _RESOLVED_STUB_DIR = cache_dir
    return _RESOLVED_STUB_DIR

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
    sys_path = [_ensure_stub_dir()]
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
    if jedi is None:
        return []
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
        # NOTE: Jedi's completion.complete is only the suffix to
        # append; acceptance replaces the whole typed identifier, so
        # insert_text must be the full name (as for words/snippets).
        items.append(
            CompletionItem(
                name=name,
                insert_text=name,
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
            # Only offer snippets when the identifier is the first
            # token on its line, so accepting e.g. after "def " can
            # never duplicate the keyword.
            at_line_start = before_cursor.lstrip() == prefix
            if prefix and at_line_start:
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
    if jedi is None:
        return None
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
