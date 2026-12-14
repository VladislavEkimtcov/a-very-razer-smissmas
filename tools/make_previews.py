"""Draw the README's previews of christmas.pyw, no keyboard needed.

Usage:  python tools/make_previews.py [folder]      (default: previews/)

Needs Pillow.  openrazer-win is not needed: if it is missing, a stand-in is used,
since only the drawing is run here.
"""
import importlib.machinery
import importlib.util
import os
import random
import sys
import types

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, '..', 'christmas.pyw')
FPS = 12.5                  # GIF frames are timed in 10 ms steps: 80 ms each
U = 30                      # pixels per key width
PAD = 0.25                  # border around the board, in key widths
ROW_TOP = (0.0, 1.25, 2.25, 3.25, 4.25, 5.25)       # the F-row stands apart
WIDE = {(1, 14): 2.0, (2, 1): 1.5, (2, 14): 1.5, (3, 1): 1.75, (3, 14): 2.25,
        (4, 1): 2.25, (4, 14): 2.75, (5, 1): 1.25, (5, 2): 1.25, (5, 3): 1.25,
        (5, 7): 6.25, (5, 11): 1.25, (5, 12): 1.25, (5, 13): 1.25, (5, 14): 1.25}
ISO_ONLY = {(4, 2), (3, 13)}                        # drawn as an ANSI board
SMISSMAS = ((3, 3), (4, 9), (2, 9), (3, 3), (3, 3), (4, 9), (3, 2), (3, 3))   # S M I S S M A S


def load():
    """christmas.pyw as a module."""
    try:
        import openrazer_win.effects.frame  # noqa: F401
    except ImportError:
        stand_in = {'openrazer_win.core.manager': ('DeviceManager',),
                    'openrazer_win.effects.frame': ('Frame', 'keymap_for'),
                    'openrazer_win.effects.keyboard_hook': ('KeyboardHook',)}
        for name in ('openrazer_win', 'openrazer_win.core', 'openrazer_win.effects', *stand_in):
            sys.modules[name] = types.ModuleType(name)
        for name, attributes in stand_in.items():
            for attribute in attributes:
                setattr(sys.modules[name], attribute, None)
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader('christmas', SCRIPT)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader('christmas', loader))
    loader.exec_module(module)
    return module


def board(xmas, colours):
    """A picture of the board lit in `colours`, one per xmas.KEYS."""
    image = Image.new('RGB', (int((xmas.WIDTH + 2 * PAD) * U), int((6.25 + 2 * PAD) * U)),
                      (14, 14, 16))
    draw = ImageDraw.Draw(image)
    for (row, column, x, _), colour in zip(xmas.KEYS, colours):
        if (row, column) in ISO_ONLY:
            continue
        width = WIDE.get((row, column), 1.0)
        left, top = (PAD + x - width / 2) * U, (PAD + ROW_TOP[row]) * U
        lit = tuple(int(min(255, v * 0.85 + (v > 0) * 12)) for v in colour)   # dim keys still show
        draw.rounded_rectangle([left + 2, top + 2, left + width * U - 2, top + U - 2],
                               radius=4, fill=lit, outline=(40, 40, 44))
    return image


def the_show(xmas):
    """Every scene, sped up to 7 s each; Santa over the snow; SMISSMAS typed over the tree."""
    random.seed(25)
    xmas.SCENE_SECONDS, xmas.FADE_SECONDS = 7, 1.5
    show = xmas.Show(sleigh_seconds=None, now=0.0)
    show.began = -9.0                   # no fade-in
    show.next_sleigh = 10.0
    typed = {round((2.0 + 0.22 * k) * FPS): [xmas.INDEX[cell]] for k, cell in enumerate(SMISSMAS)}
    return [board(xmas, show.frame(n / FPS, typed.get(n, ()))) for n in range(round(35 * FPS))]


def tf2_steps_in(xmas):
    """Candy canes, then TF2 gets busy, then it is alt-tabbed away from."""
    random.seed(440)
    show = xmas.Show(['candy'], sleigh_seconds=None, now=0.0)
    show.began = -9.0
    busy, idle, switch = 2.0, 5.5, xmas.SWITCH_SECONDS
    frames, frozen = [], None
    for n in range(round(8 * FPS)):
        now = n / FPS
        if now < busy:
            colours = frozen = show.frame(now)
        elif now < idle:                # the show waits; the split fades in over its last frame
            f = min((now - busy) / switch, 1.0)
            colours = [xmas.mix(a, b, f * f * (3 - 2 * f)) for a, b in zip(frozen, xmas.SPLIT)]
        else:
            colours = show.frame(now)
            f = (now - idle) / switch
            if f < 1:
                colours = [xmas.mix(a, b, f * f * (3 - 2 * f)) for a, b in zip(xmas.SPLIT, colours)]
        frames.append(board(xmas, colours))
    return frames


def save(frames, path):
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=round(1000 / FPS),
                   loop=0, optimize=True)
    print('%s: %d frames, %d KB' % (path, len(frames), os.path.getsize(path) // 1024))


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'previews')
    os.makedirs(folder, exist_ok=True)
    xmas = load()
    save(the_show(xmas), os.path.join(folder, 'show.gif'))
    save(tf2_steps_in(xmas), os.path.join(folder, 'tf2.gif'))
    board(xmas, xmas.SPLIT).save(os.path.join(folder, 'tf2-split.png'))


if __name__ == '__main__':
    main()
