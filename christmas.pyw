"""Christmas lights for a Razer Huntsman Tournament Edition.

Five scenes take turns, each fading into the next:

    tree       O Christmas Tree: twinkling baubles under a gold star on the
               F-keys, presents beneath, snow falling all around
    snow       Let It Snow: snow drifting down a moonlit sky, blown about now
               and then, and settling along the bottom row
    fireplace  stockings hung over a fire in the fire profile's own colours,
               a garland along the F-keys, a little tree over the arrow keys
    lights     a string of big old-fashioned Christmas lights winding across
               the board, changing how it twinkles every few seconds
    candy      candy-cane stripes rolling by

Every minute or two Santa's sleigh flies across, Rudolph's nose leading the way
(more often on Christmas Eve and Christmas Day), and every key you press gives
off a little gold sparkle.

While TF2 is busy the show steps aside: the board fades to the TF2 emblem and
stays still, the key watching for the sparkles stops, and all that is left is
one look every 2 s at how much CPU TF2 has had, from the list of processes
Windows keeps (as Task Manager does; the game is never opened or touched).
Benchmarked on this PC with fps_max 60: TF2 on screen takes 23-33% of a core
averaged over 6 s, in the menu or in achievement_idle alike, and 5-14% when
it is in the background, again in the menu or a map.  So "busy" is TF2 on
screen, and once you alt-tab away Christmas comes back.

Uses openrazer-win's device layer directly (no daemon), as fire.pyw does.  Edit
the settings below, then stop and restart the script.  It takes the same lock as
fire.pyw, so only one of them runs at a time.

Test run, which ends by itself:  christmas.pyw <seconds> [scene ...] [sleigh] [tf2]
(tf2 pretends TF2 is busy from the 4th second to the 14th.)
"""
import collections
import ctypes
import datetime
import logging
import math
import os
import random
import sys
import time

from openrazer_win.core.manager import DeviceManager
from openrazer_win.effects.frame import Frame, keymap_for
from openrazer_win.effects.keyboard_hook import KeyboardHook

# --- settings --------------------------------------------------------------
SCENES = ['tree', 'snow', 'fireplace', 'lights', 'candy']   # in the order they play
SCENE_SECONDS = 40          # how long each scene lasts
FADE_SECONDS = 3            # how long one scene takes to fade into the next
SLEIGH_SECONDS = (60, 120)  # Santa flies over every 60 to 120 s; None = never
TYPING_SPARKLES = True      # pressed keys sparkle (presses are only watched, never changed)
BRIGHTNESS = 1.0            # 0..1
FRAME_SECONDS = 0.04        # smaller = smoother, for a little more CPU
TF2_LOGO = True             # step aside for TF2 while it is busy, showing its emblem
TF2_BUSY = 20               # TF2 is busy once its CPU, averaged over 6 s, reaches this % of a core,
TF2_IDLE = 16               # and idle again once it falls below this
# ---------------------------------------------------------------------------

PID = 0x0243
log = logging.getLogger('christmas')
log.setLevel(logging.INFO)          # its own news in the log, without the library's chatter

# --- colours ---------------------------------------------------------------
NIGHT = (0, 4, 30)
SNOW = (190, 210, 255)
WHITE = (255, 255, 255)
WARM_WHITE = (255, 190, 110)
RED = (255, 0, 0)
GREEN = (0, 190, 0)
PINE = (0, 90, 6)
GOLD = (255, 150, 0)
BLUE = (0, 40, 255)
PURPLE = (150, 0, 255)
PINK = (255, 0, 110)
TRUNK = (80, 24, 0)
REINDEER = (130, 48, 4)
BRICK = (22, 5, 0)
CANE_RED = (255, 0, 10)
CANE_WHITE = (235, 215, 210)
EMBER, MIDDLE, TIP = (180, 0, 0), (255, 60, 0), (255, 170, 0)     # fire.pyw's flame
BAUBLES = (RED, GOLD, BLUE, PURPLE, WARM_WHITE, PINK)
TF2_ORANGE = (255, 85, 5)
TEAM_RED, TEAM_BLU = (46, 10, 10), (15, 28, 50)     # dim, so the keys can still be read

# --- the board -------------------------------------------------------------
# Matrix (row, column) -> the middle of that key, in key widths from the left
# edge of a tenkeyless board.  ISO-only keys are in too: on an ANSI board they
# are simply not there to light.
ROW_X = (
    {1: 0.5, 3: 2.5, 4: 3.5, 5: 4.5, 6: 5.5, 7: 7.0, 8: 8.0, 9: 9.0, 10: 10.0,
     11: 11.5, 12: 12.5, 13: 13.5, 14: 14.5, 15: 15.75, 16: 16.75, 17: 17.75},
    {**{c: c - 0.5 for c in range(1, 14)}, 14: 14.0, 15: 15.75, 16: 16.75, 17: 17.75},
    {1: 0.75, **{c: float(c) for c in range(2, 14)}, 14: 14.25,
     15: 15.75, 16: 16.75, 17: 17.75},
    {1: 0.875, **{c: c + 0.25 for c in range(2, 14)}, 14: 13.875},
    {1: 1.125, 2: 1.75, **{c: c - 0.25 for c in range(3, 13)}, 14: 13.625, 16: 16.75},
    {1: 0.625, 2: 1.875, 3: 3.125, 7: 6.875, 11: 10.625, 12: 11.875, 13: 13.125,
     14: 14.375, 15: 15.75, 16: 16.75, 17: 17.75},
)
WIDTH, HEIGHT = 18.25, 6.0
KEYS = [(row, column, x, row + 0.5)          # each row is a key high
        for row, xs in enumerate(ROW_X) for column, x in sorted(xs.items())]
INDEX = {(row, column): i for i, (row, column, _, _) in enumerate(KEYS)}
ROWS = [[(i, x) for i, (r, _, x, _) in enumerate(KEYS) if r == row] for row in range(6)]
NEIGHBOURS = [[j for j, (_, _, x2, y2) in enumerate(KEYS)
               if 0 < math.hypot(x2 - x, y2 - y) < 1.6] for _, _, x, y in KEYS]


def mix(a, b, t):
    """`a` taken a fraction `t` of the way to `b`."""
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def dim(colour, k):
    return (colour[0] * k, colour[1] * k, colour[2] * k)


def clamp(value, low=0.0, high=1.0):
    return low if value < low else high if value > high else value


def wave(t, period, phase=0.0):
    """From 0 up to 1 and back, once every `period` seconds."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * (t / period + phase))


def flame(heat):
    """fire.pyw's colour for a heat in 0..1."""
    low, high, t = (EMBER, MIDDLE, heat * 2) if heat < 0.5 else (MIDDLE, TIP, heat * 2 - 1)
    return mix(low, high, t)


def splat(x, y, radius=0.75):
    """(key, weight) for each key a light at (x, y) falls on: 1 under it, 0 at `radius`."""
    hits = []
    for row in range(max(0, math.ceil(y - 0.5 - radius)),
                     min(5, math.floor(y - 0.5 + radius)) + 1):
        across = 1 - ((row + 0.5 - y) / radius) ** 2
        for i, kx in ROWS[row]:
            dx = (kx - x) / radius
            if dx * dx < 1:
                hits.append((i, across * (1 - dx * dx)))
    return hits


class Snowfall:
    """Snowflakes drifting down the board."""

    def __init__(self, per_second):
        self.per_second = per_second
        self.wind = 0.0             # key widths a second; + blows to the right
        self.flakes = []            # [x, y, falling speed, sway phase, brightness]
        self._due = 0.0
        for _ in range(round(per_second * HEIGHT / 1.1)):     # already snowing
            self._add(random.uniform(-0.5, HEIGHT))

    def _add(self, y=-0.6):
        upwind = 5 * self.wind      # in a gust, snow blows in from off the board
        self.flakes.append([random.uniform(-1.0, WIDTH + 1.0) - upwind, y,
                            random.uniform(0.8, 1.4), random.uniform(0, 2 * math.pi),
                            random.uniform(0.5, 1.0)])

    def step(self, t, dt, ground=None):
        """Move the flakes on; return the x of each that came to rest on `ground`."""
        self._due += self.per_second * dt
        while self._due >= 1:
            self._due -= 1
            self._add()
        landed, kept = [], []
        for flake in self.flakes:
            flake[0] += (self.wind + 0.4 * math.sin(1.3 * t + flake[3])) * dt
            flake[1] += flake[2] * dt
            if ground is not None and flake[1] >= ground(flake[0]):
                landed.append(flake[0])
            elif flake[1] < HEIGHT + 0.8 and -8 < flake[0] < WIDTH + 8:
                kept.append(flake)
        self.flakes = kept
        return landed

    def glow(self):
        """How much snow is in front of each key, 0..1."""
        light = [0.0] * len(KEYS)
        for x, y, _, _, bright in self.flakes:
            for i, weight in splat(x, y):
                light[i] += weight * bright
        return [min(value, 1.0) for value in light]


# --- the scenes: each draws one frame for `t` seconds after it began --------
class Tree:
    """O Christmas Tree."""

    def __init__(self):
        self.snow = Snowfall(per_second=2.0)
        self.tree = [i for i, (row, _, x, _) in enumerate(KEYS)
                     if 1 <= row <= 4 and abs(x - 7.0) <= 0.6 + 1.3 * (row - 1)]
        self.star = INDEX[0, 7]                             # F5
        self.rays = (INDEX[0, 6], INDEX[0, 8])              # F4, F6
        self.trunk = INDEX[5, 7]                            # the space bar
        self.presents = {INDEX[5, 2]: GOLD, INDEX[5, 3]: RED,       # Windows, left Alt
                         INDEX[5, 11]: BLUE, INDEX[5, 12]: PURPLE}  # right Alt, Fn
        self.ground = [i for i, (row, _, _, _) in enumerate(KEYS)
                       if row == 5 and i != self.trunk and i not in self.presents]
        self.baubles = {}       # key -> (colour, hung, taken down, twinkle period, phase)
        for _ in range(8):
            self._hang(-random.uniform(0.0, 4.0))
        self.flash, self.next_flash = -9.0, 1.0

    def _hang(self, t):
        key = random.choice([i for i in self.tree if i not in self.baubles])
        self.baubles[key] = (random.choice(BAUBLES), t, t + random.uniform(4.0, 9.0),
                             random.uniform(0.9, 2.2), random.random())

    def render(self, t, dt):
        self.snow.step(t, dt)
        snow = self.snow.glow()
        out = [mix(NIGHT, SNOW, s) for s in snow]
        for i in self.ground:
            out[i] = mix(dim(SNOW, 0.4), SNOW, 0.6 * snow[i])
        sweep = (t % 7.0) * 3.5 - 1.0       # a shimmer of gold runs down the tree every 7 s
        for i in self.tree:
            _, _, x, y = KEYS[i]
            needles = dim(PINE, 0.75 + 0.25 * wave(t, 3.0, i * 0.37))
            off = (y - sweep - 0.35 * (x - 7.0)) / 0.8
            if off * off < 1:
                needles = mix(needles, GOLD, 0.7 * (1 - off * off))
            out[i] = needles
        for key, (colour, hung, down, period, phase) in list(self.baubles.items()):
            if t >= down:
                del self.baubles[key]
                self._hang(t)
                continue
            fade = clamp(min(t - hung, down - t) / 0.7)
            out[key] = mix(out[key], dim(colour, 0.35 + 0.65 * wave(t, period, phase) ** 2), fade)
        if t >= self.next_flash:
            self.flash, self.next_flash = t, t + random.uniform(2.5, 5.0)
        flash = math.exp(-(t - self.flash) * 5)
        out[self.star] = mix(dim(GOLD, 0.8 + 0.2 * wave(t, 2.0)), WHITE, 0.75 * flash)
        for k, i in enumerate(self.rays):
            out[i] = mix(out[i], GOLD, 0.12 + 0.2 * wave(t, 1.7, k / 2) + 0.45 * flash)
        out[self.trunk] = TRUNK
        for i, colour in self.presents.items():
            out[i] = dim(colour, 0.55 + 0.2 * wave(t, 2.4, i / 7))
        return out


class LetItSnow:
    """Let it snow: snow drifting down a moonlit sky and settling along the bottom."""
    TOP, BOTTOM = (0, 2, 16), (0, 10, 48)
    MOON = (255, 225, 140)

    def __init__(self):
        self.snow = Snowfall(per_second=4.0)
        self.depth = [0.0] * (math.ceil(WIDTH) + 1)     # snow lying in each key-wide strip, in rows
        self.moon = INDEX[0, 17]                          # Pause
        self.halo = (INDEX[0, 16], INDEX[1, 17])          # Scroll Lock, Page Up
        sky = [i for i, (row, _, _, _) in enumerate(KEYS)
               if row <= 1 and i != self.moon and i not in self.halo]
        self.stars = {i: (random.uniform(2.0, 5.0), random.random()) for i in random.sample(sky, 6)}
        self.bottom = [i for i, (row, _, _, _) in enumerate(KEYS) if row >= 4]
        self.glints = {}                                  # key -> when it last glinted
        self.gust_at, self.gust_way = random.uniform(6.0, 12.0), random.choice((-1, 1))

    def _strip(self, x):
        return min(max(int(x), 0), len(self.depth) - 1)

    def render(self, t, dt):
        if t >= self.gust_at + 4.0:          # that gust has blown over: wait for the next
            self.gust_at, self.gust_way = t + random.uniform(6.0, 12.0), random.choice((-1, 1))
        gust = (t - self.gust_at) / 4.0
        self.snow.wind = 1.8 * self.gust_way * math.sin(math.pi * gust) if 0 <= gust <= 1 else 0.0
        for x in self.snow.step(t, dt, lambda x: HEIGHT - self.depth[self._strip(x)]):
            if 0 <= x < WIDTH:
                strip = self._strip(x)
                self.depth[strip] = min(self.depth[strip] + 0.15, 1.4)
        for s in range(len(self.depth) - 1):  # drifts slump rather than stand in columns
            step = self.depth[s] - self.depth[s + 1]
            if abs(step) > 0.4:
                move = math.copysign((abs(step) - 0.4) / 2, step)
                self.depth[s] -= move
                self.depth[s + 1] += move
        if random.random() < 2 * dt:
            self.glints[random.choice(self.bottom)] = t
        snow = self.snow.glow()
        out = []
        for i, (row, _, x, y) in enumerate(KEYS):
            colour = mix(self.TOP, self.BOTTOM, row / 5)
            if i in self.stars:
                colour = mix(colour, (150, 170, 255), 0.7 * wave(t, *self.stars[i]) ** 6)
            colour = mix(colour, SNOW, snow[i])
            lying = clamp(y + 0.5 - (HEIGHT - self.depth[self._strip(x)]))
            if lying > 0:
                glint = math.exp(-(t - self.glints.get(i, -9.0)) * 5)
                colour = mix(colour, mix(dim(SNOW, 0.8), WHITE, glint), lying)
            out.append(colour)
        out[self.moon] = dim(self.MOON, 0.85)
        for i in self.halo:
            out[i] = mix(out[i], self.MOON, 0.12)
        return out


class Fireplace:
    """Chestnuts roasting: stockings hung over an open fire."""
    STOCKINGS = {3: RED, 6: GREEN, 9: RED, 12: GREEN}  # matrix column: cuff on the number row, stocking below
    LIGHTS = (RED, GOLD, BLUE)

    def __init__(self):
        self.heat = {i: random.random() for i, (row, _, x, _) in enumerate(KEYS)
                     if row >= 3 and 2.5 <= x <= 12.0}
        self.flames = sum(1 for i in self.heat if KEYS[i][0] == 4)
        self.garland = [INDEX[0, column] for column in (1, *range(3, 15))]   # Esc to F12
        self.cuffs = [INDEX[1, column] for column in self.STOCKINGS]
        self.stockings = {INDEX[2, column]: colour for column, colour in self.STOCKINGS.items()}
        self.little_star = INDEX[0, 16]                                       # Scroll Lock
        self.little_tree = (INDEX[1, 16], INDEX[2, 15], INDEX[2, 16], INDEX[2, 17])  # Home; Del, End, PgDn
        self.presents = {INDEX[4, 16]: RED, INDEX[5, 15]: GOLD,              # the arrow keys
                         INDEX[5, 16]: BLUE, INDEX[5, 17]: PURPLE}
        self.sparks = []        # [x, y, born, sway phase]
        self.next_spark = 0.8
        self.light = 0.5        # how brightly the fire burns, 0..1

    def render(self, t, dt):
        pull = 1 - 0.65 ** (dt / 0.06)      # fire.pyw's flicker, at this frame rate
        fire, light = {}, 0.0
        glow = dim(EMBER, 0.1 + 0.15 * self.light)
        for i, heat in self.heat.items():
            heat += (random.random() - heat) * pull
            self.heat[i] = heat
            row, _, x, _ = KEYS[i]
            if row == 5:                    # the logs, glowing
                fire[i] = dim(flame(0.1 + 0.35 * heat), 0.6 + 0.4 * heat)
            elif row == 4:                  # the flames
                shown = clamp((heat - 0.5) * 1.8 + 0.5)
                light += shown / self.flames
                fire[i] = flame(shown)
            else:                           # only the tallest flames lick up this far
                shown = clamp((heat - 0.55) * 2.5 - abs(x - 7.25) / 10)
                fire[i] = mix(glow, flame(0.4 + 0.6 * shown), shown)
        self.light = light
        wall = dim(BRICK, 0.5 + light)
        out = [fire.get(i, wall) for i in range(len(KEYS))]
        for n, i in enumerate(self.garland):
            out[i] = dim(PINE, 0.8)
            if n % 2:
                out[i] = mix(out[i], self.LIGHTS[n // 2 % 3], 0.45 + 0.55 * wave(t, 2.6, n / 5))
        for i in self.cuffs:
            out[i] = dim(WHITE, 0.55 + 0.25 * light)
        for i, colour in self.stockings.items():
            out[i] = dim(colour, 0.6 + 0.3 * light)
        out[self.little_star] = dim(GOLD, 0.7 + 0.3 * wave(t, 1.8))
        for n, i in enumerate(self.little_tree):
            out[i] = mix(dim(PINE, 0.85), self.LIGHTS[n % 3], 0.8 * wave(t, 3.0, n / 4) ** 4)
        for i, colour in self.presents.items():
            out[i] = dim(colour, 0.6)
        if t >= self.next_spark:            # a spark flies up the chimney
            self.sparks.append([random.uniform(4.0, 10.5), 3.6, t, random.uniform(0, 2 * math.pi)])
            self.next_spark = t + random.uniform(0.3, 1.4)
        self.sparks = [spark for spark in self.sparks if t - spark[2] < 1.4]
        for x, y, born, phase in self.sparks:
            age = t - born
            for i, weight in splat(x + 0.35 * math.sin(age * 6 + phase), y - 2.3 * age, 0.6):
                out[i] = mix(out[i], TIP, weight * (1 - age / 1.4))
        return out


class ChristmasLights:
    """A string of big old-fashioned Christmas lights, winding back and forth."""
    COLOURS = (RED, GREEN, GOLD, BLUE, PINK)
    PATTERN_SECONDS = 8

    def __init__(self):
        self.place = [0] * len(KEYS)        # how far along the string each key's bulb is
        n = 0
        for row in range(6):
            bulbs = sorted(ROWS[row], key=lambda bulb: bulb[1], reverse=row % 2 == 1)
            for i, _ in bulbs:
                self.place[i], n = n, n + 1
        self.patterns = (self.glow, self.chase, self.alternate, self.march, self.sparkle)
        self.flashes = [-9.0] * len(KEYS)
        self._due = 0.0

    def colour(self, n):
        return self.COLOURS[n % len(self.COLOURS)]

    def glow(self, n, i, t):
        return dim(self.colour(n), 0.65 + 0.35 * wave(t, 1.3 + n % 4 * 0.45, n * 0.37))

    def chase(self, n, i, t):           # waves of light running along the string
        return dim(self.colour(n), 0.08 + 0.92 * wave(t, 1.2, -n / 6) ** 3)

    def alternate(self, n, i, t):       # every other bulb, then the rest
        return dim(self.colour(n), 0.1 + 0.9 * wave(t, 2.0, n % 2 / 2) ** 2)

    def march(self, n, i, t):           # the colours march along the string
        along = n - t * 1.5
        k = math.floor(along)
        f = along - k
        return dim(mix(self.colour(k), self.colour(k + 1), f * f * (3 - 2 * f)), 0.85)

    def sparkle(self, n, i, t):
        return dim(self.colour(n), max(0.15, math.exp(-(t - self.flashes[i]) * 3)))

    def render(self, t, dt):
        self._due += 12 * dt
        while self._due >= 1:
            self._due -= 1
            self.flashes[random.randrange(len(KEYS))] = t
        turn = int(t // self.PATTERN_SECONDS)
        pattern = self.patterns[turn % len(self.patterns)]
        before = self.patterns[(turn - 1) % len(self.patterns)]
        fade = clamp((t - turn * self.PATTERN_SECONDS) / 1.2) if turn else 1.0
        out = []
        for i, n in enumerate(self.place):
            colour = pattern(n, i, t)
            if fade < 1:
                colour = mix(before(n, i, t), colour, fade)
            out.append(colour)
        return out


class CandyCane:
    """Candy-cane stripes, rolling by."""

    def __init__(self):
        self.glints = [-9.0] * len(KEYS)
        self._due = 0.0

    def render(self, t, dt):
        self._due += 5 * dt                 # sugar glinting
        while self._due >= 1:
            self._due -= 1
            self.glints[random.randrange(len(KEYS))] = t
        out = []
        for i, (_, _, x, y) in enumerate(KEYS):
            red = clamp(0.5 + 1.8 * math.sin(2 * math.pi * (x + y - 1.5 * t) / 5.5))
            out.append(mix(mix(CANE_WHITE, CANE_RED, red), WHITE,
                           0.8 * math.exp(-(t - self.glints[i]) * 7)))
        return out


SCENE_TYPES = {'tree': Tree, 'snow': LetItSnow, 'fireplace': Fireplace,
               'lights': ChristmasLights, 'candy': CandyCane}


# --- over any scene --------------------------------------------------------
class Sleigh:
    """Santa's sleigh crossing the board, Rudolph's nose leading the way."""
    SPEED = 4.5                                     # key widths a second
    TEAM = ((-1.0, REINDEER), (-2.0, REINDEER),     # behind Rudolph: two more reindeer,
            (-3.3, RED), (-4.2, GOLD))              # the sleigh and the sack of toys
    SHADE = 0.3                                     # the rest of the board dims to this

    def __init__(self, t):
        self.start = t
        self.way = random.choice((1, -1))           # 1 = flying to the right
        self.climbing = random.random() < 0.5       # taking off, or flying over the top
        self.trail = []                             # sparkles left behind: [x, y, born, colour]
        self.last_sparkle = t
        self.end = t + 1.0 + (WIDTH + 6.0) / self.SPEED + 1.5

    def done(self, t):
        return t >= self.end

    def _where(self, along):
        """Where on the board the team is when `along` key widths in from its edge."""
        x = along if self.way > 0 else WIDTH - along
        p = along / WIDTH
        y = 5.2 - 4.6 * p if self.climbing else 1.2 - 0.9 * math.sin(math.pi * p)
        return x, y + 0.25 * math.sin(along * 1.3)      # bobbing as the reindeer gallop

    def apply(self, out, t):
        age = t - self.start
        shade = 1 - (1 - self.SHADE) * clamp(age) * clamp(self.end - t)
        out[:] = [dim(colour, shade) for colour in out]
        nose = (age - 1.0) * self.SPEED - 1.0       # how far in Rudolph has come
        sack = nose + self.TEAM[-1][0]
        if 0 <= sack <= WIDTH and t - self.last_sparkle >= 0.06:
            x, y = self._where(sack)
            self.trail.append([x + random.uniform(-0.3, 0.3), y + random.uniform(-0.35, 0.35),
                               t, random.choice((GOLD, WHITE, WARM_WHITE))])
            self.last_sparkle = t
        self.trail = [bit for bit in self.trail if t - bit[2] < 1.3]
        for x, y, born, colour in self.trail:
            strength = (1 - (t - born) / 1.3) ** 2 * random.uniform(0.6, 1.0)
            for i, weight in splat(x, y, 0.55):
                out[i] = mix(out[i], colour, weight * strength)
        if nose < -1.0:
            return
        for offset, colour in self.TEAM:
            for i, weight in splat(*self._where(nose + offset), 0.7):
                out[i] = mix(out[i], colour, min(1.0, weight * 1.4))
        glow = dim(RED, 0.7 + 0.3 * wave(t, 0.45))
        for i, weight in splat(*self._where(nose), 0.85):
            out[i] = mix(out[i], glow, min(1.0, weight * 1.6))


class Sparkles:
    """A little gold sparkle on every key pressed."""

    def __init__(self):
        self.bits = []          # [key, start, lasts, strength]

    def press(self, key, t):
        self.bits.append([key, t, 0.6, 1.0])
        for near in random.sample(NEIGHBOURS[key], min(2, len(NEIGHBOURS[key]))):
            self.bits.append([near, t + random.uniform(0.05, 0.18), 0.45, 0.55])
        del self.bits[:-200]

    def apply(self, out, t):
        self.bits = [bit for bit in self.bits if t - bit[1] < bit[2]]
        for key, start, lasts, strength in self.bits:
            age = t - start
            if age >= 0:
                fading = age / lasts
                out[key] = mix(out[key], mix(WARM_WHITE, GOLD, fading),
                               strength * (1 - fading) ** 2)


class Show:
    """The scenes in turn, Santa now and then, and sparkles as keys are pressed."""

    def __init__(self, scenes=SCENES, sleigh_seconds=SLEIGH_SECONDS, now=None):
        now = time.monotonic() if now is None else now
        self.names = [name for name in scenes if name in SCENE_TYPES] or list(SCENE_TYPES)
        self.turn = 0
        self.scene, self.since = SCENE_TYPES[self.names[0]](), now
        self.leaving = None             # (scene, since, when it began to fade)
        self.sleigh_seconds = sleigh_seconds
        self.sleigh = None
        self.next_sleigh = now + 25 if sleigh_seconds else math.inf    # Santa comes early
        self.sparkles = Sparkles()
        self.began = self.last = now

    def _sleigh_wait(self):
        today = datetime.date.today()
        if today.month == 12 and today.day in (24, 25):
            return random.uniform(20, 45)
        return random.uniform(*self.sleigh_seconds)

    def frame(self, now, presses=()):
        """RGB for each of KEYS, `now` being time.monotonic()."""
        dt = min(now - self.last, 0.25)
        self.last = now
        if len(self.names) > 1 and now - self.since >= SCENE_SECONDS:
            self.leaving = (self.scene, self.since, now)
            self.turn = (self.turn + 1) % len(self.names)
            self.scene, self.since = SCENE_TYPES[self.names[self.turn]](), now
        out = self.scene.render(now - self.since, dt)
        if self.leaving:
            scene, since, began = self.leaving
            f = (now - began) / FADE_SECONDS
            if f >= 1:
                self.leaving = None
            else:
                f = f * f * (3 - 2 * f)
                out = [mix(old, new, f) for old, new in zip(scene.render(now - since, dt), out)]
        if self.sleigh is None and now >= self.next_sleigh:
            self.sleigh = Sleigh(now)
            self.next_sleigh = now + self._sleigh_wait() if self.sleigh_seconds else math.inf
        if self.sleigh is not None:
            self.sleigh.apply(out, now)
            if self.sleigh.done(now):
                self.sleigh = None
        for key in presses:
            self.sparkles.press(key, now)
        self.sparkles.apply(out, now)
        level = BRIGHTNESS * clamp((now - self.began) / 1.5)     # fade in at the start
        return [(int(clamp(r * level, 0, 255) + 0.5), int(clamp(g * level, 0, 255) + 0.5),
                 int(clamp(b * level, 0, 255) + 0.5)) for r, g, b in out]


class Typing:
    """Which keys are being pressed, for the sparkles: openrazer-win's hook, which only watches."""

    def __init__(self):
        self.presses = collections.deque(maxlen=64)     # KEYS indexes, put here by the hook's thread
        self.where = collections.defaultdict(list)
        for name, cell in keymap_for('keyboard', '', PID).items():
            if cell in INDEX:
                self.where[name].append(INDEX[cell])
        self.where['BACKSLASH'].append(INDEX[2, 14])    # where it is on an ANSI board
        self.hook = None

    def _pressed(self, name):
        self.presses.extend(self.where.get(name, ()))

    def resume(self):
        if self.hook is None:
            self.hook = KeyboardHook(self._pressed)
            if not self.hook.start():
                logging.warning('no typing sparkles: the keyboard hook would not start')

    def pause(self):
        if self.hook is not None:
            self.hook.stop()
            self.hook = None
        self.presses.clear()

    def take(self):
        taken = []
        while self.presses:
            taken.append(self.presses.popleft())
        return taken


# --- stepping aside for TF2 ------------------------------------------------
def tf2_logo():
    """TF2's emblem with its cross tilted as on the logo (further, for six rows to
    show it), between RED's colour on the left and BLU's on the right."""
    cx, cy, radius = 7.0, 3.0, 3.0              # filling the board top to bottom
    tilt = math.radians(18)                     # the logo's own is about 8 degrees
    gap, hole = 0.34, 0.42                      # of the radius: the cross's width, the hole's
    cos, sin = math.cos(tilt), math.sin(tilt)

    def in_piece(px, py):                       # in one of the four orange pieces?
        x, y = (px - cx) / radius, (py - cy) / radius
        across, down = x * cos + y * sin, y * cos - x * sin
        return hole < math.hypot(x, y) < 1 and abs(across) > gap / 2 and abs(down) > gap / 2

    colours = []
    for _, _, x, y in KEYS:
        cover = sum(in_piece(x - 0.5 + (i + 0.5) / 6, y - 0.5 + (j + 0.5) / 6)
                    for i in range(6) for j in range(6)) / 36
        cover = clamp((cover - 0.3) / 0.35)     # each key in the emblem or out of it
        if math.hypot(x - cx, y - cy) <= radius + 0.3:
            around = (0, 0, 0)
        else:
            around = TEAM_RED if x < cx else TEAM_BLU
        colours.append(dim(mix(around, TF2_ORANGE, cover), BRIGHTNESS))
    return colours


class _ProcessEntry(ctypes.Structure):
    """The start of one SYSTEM_PROCESS_INFORMATION in NtQuerySystemInformation's list."""
    _fields_ = [('next', ctypes.c_ulong), ('threads', ctypes.c_ulong), ('_', ctypes.c_byte * 24),
                ('created', ctypes.c_longlong), ('user', ctypes.c_longlong),
                ('kernel', ctypes.c_longlong), ('name_bytes', ctypes.c_ushort),
                ('name_room', ctypes.c_ushort), ('name', ctypes.c_void_p),
                ('priority', ctypes.c_long), ('pid', ctypes.c_void_p)]


class Tf2Watch:
    """Whether TF2 is busy, judged by how much CPU it has had.

    The figures come from the list of processes Windows keeps for everyone (what
    Task Manager reads); TF2 itself is never opened, so its anti-cheat has nothing
    to see.
    """
    NAMES = ('tf_win64.exe', 'tf.exe')
    SECONDS = 2.0                               # between looks

    def __init__(self):
        self._query = ctypes.WinDLL('ntdll').NtQuerySystemInformation
        self._query.argtypes = (ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
                                ctypes.POINTER(ctypes.c_ulong))
        self._query.restype = ctypes.c_ulong
        self._buffer = ctypes.create_string_buffer(1 << 20)
        self._name_bytes = {2 * len(name) for name in self.NAMES}
        self._last = None                       # (pid, CPU time in 100 ns, when)
        self._recent = collections.deque(maxlen=3)  # % of a core between looks: 6 s of them
        self.busy = False
        self.due = 0.0                          # when to look next

    def _tf2(self):
        """(pid, CPU time) of TF2, or None when it is not running."""
        size = ctypes.c_ulong()
        while True:
            status = self._query(5, self._buffer, len(self._buffer), ctypes.byref(size))
            if status != 0xC0000004:            # unless the list outgrew the buffer
                break
            self._buffer = ctypes.create_string_buffer(size.value + (1 << 16))
        if status:
            raise OSError('NtQuerySystemInformation failed: 0x%08X' % status)
        start, offset = ctypes.addressof(self._buffer), 0
        while True:
            entry = _ProcessEntry.from_address(start + offset)
            if (entry.name and entry.name_bytes in self._name_bytes
                    and ctypes.wstring_at(entry.name, entry.name_bytes // 2).lower() in self.NAMES):
                return entry.pid, entry.user + entry.kernel
            if not entry.next:
                return None
            offset += entry.next

    def check(self, now):
        """Whether TF2 is busy, looking again if it is time to."""
        if now < self.due:
            return self.busy
        self.due = now + self.SECONDS
        found = self._tf2()
        if found is None:
            if self.busy:
                log.info('TF2 has closed: back to Christmas')
            self._last, self.busy = None, False
            self._recent.clear()
            return False
        pid, cpu = found
        if self._last is not None and self._last[0] == pid:
            self._recent.append((cpu - self._last[1]) / 1e5 / (now - self._last[2]))
        else:
            self._recent.clear()
        self._last = (pid, cpu, now)
        if len(self._recent) == self._recent.maxlen:
            average = sum(self._recent) / len(self._recent)
            if not self.busy and average >= TF2_BUSY:
                self.busy = True
                log.info('TF2 busy (%.0f%% of a core): showing its logo', average)
            elif self.busy and average < TF2_IDLE:
                self.busy = False
                log.info('TF2 idle (%.0f%% of a core): back to Christmas', average)
        return self.busy


class PretendTf2:
    """Tf2Watch's stand-in for a test run: TF2 busy from the 4th second to the 14th."""

    def __init__(self):
        self.start = time.monotonic()
        self.due = 0.0

    def check(self, now):
        self.due = now + 0.5
        return 4 <= now - self.start < 14


LOGO = tf2_logo()
SWITCH_SECONDS = 0.8        # the fade between the show and the logo
KEEP_SHOWN = 15             # how often the logo is sent again, which also notices an unplugged board


def play(show, seconds=None, typing=None, game=None, manager=None):
    """Draw until `seconds` pass (forever if None).  Raises if the keyboard goes."""
    own = manager is None
    if own:
        manager = DeviceManager(bluetooth=False)
    try:
        manager.scan()
        keyboard = manager.by_pid(PID)
        if keyboard is None:
            raise RuntimeError('keyboard not found')
        rows, columns = keyboard.matrix_dimensions
        frame = Frame(rows, columns)
        shown, sent = None, 0.0         # the colours on the board, and when they were sent
        aside = None                    # showing TF2's logo?  None until the first look
        fade = None                     # (colours faded from, when the fade began)
        end = None if seconds is None else time.monotonic() + seconds
        while end is None or time.monotonic() < end:
            now = time.monotonic()
            busy = game is not None and game.check(now)
            if busy != aside:
                aside = busy
                fade = (shown, now) if shown else None
                if typing:
                    typing.pause() if busy else typing.resume()
            if aside:
                if fade is None and now - sent < KEEP_SHOWN:    # the logo stands still
                    time.sleep(clamp(min(game.due, sent + KEEP_SHOWN) - now, 0.05, 2.0))
                    continue
                colours = LOGO
            else:
                colours = show.frame(now, typing.take() if typing else ())
            if fade:
                f = (now - fade[1]) / SWITCH_SECONDS
                if f >= 1:
                    fade = None
                else:
                    colours = [mix(a, b, f * f * (3 - 2 * f)) for a, b in zip(fade[0], colours)]
            shown, sent = colours, now
            for (row, column, _, _), colour in zip(KEYS, colours):
                frame.set(row, column, *(int(v + 0.5) for v in colour))
            keyboard.set_key_row(frame.to_payload())
            keyboard.set_custom()
            time.sleep(max(FRAME_SECONDS - (time.monotonic() - now), 0.005))
    finally:
        if own:
            manager.close()


def main():
    logging.basicConfig(filename=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fire.log'),
                        level=logging.WARNING, format='%(asctime)s %(message)s')
    typing = Typing() if TYPING_SPARKLES else None
    args = sys.argv[1:]
    if args:                    # test run: christmas.pyw <seconds> [scene ...] [sleigh] [tf2]
        show = Show([name for name in args[1:] if name in SCENE_TYPES] or SCENES)
        if 'sleigh' in args[1:]:
            show.next_sleigh = time.monotonic() + 2
        game = PretendTf2() if 'tf2' in args[1:] else Tf2Watch() if TF2_LOGO else None
        play(show, float(args[0]), typing, game)
        return
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    mutex = kernel32.CreateMutexW(None, False, 'razer-fire')
    if ctypes.get_last_error() == 183:      # already running
        return
    show = Show()
    game = Tf2Watch() if TF2_LOGO else None
    last_error = None
    while mutex:
        try:
            play(show, typing=typing, game=game)
        except Exception as error:          # unplugged or asleep: try again
            if str(error) != last_error:
                logging.warning('%s', error)
                last_error = str(error)
            time.sleep(3)


if __name__ == '__main__':
    main()
