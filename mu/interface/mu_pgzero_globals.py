"""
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
