# A Very Razer Smissmas

![The whole show, sped up: tree, snow with Santa flying over, fireplace, lights, candy canes](previews/show.gif)

Imagine a world where Valve still looked after its twenty-year-old game (nineteen, strictly; it turns twenty next October). Every December there would be a proper Smissmas crossover. Razer would ship a festive lighting profile, and your keyboard would glow with Christmas scenes all month while Santa's sleigh buzzed across the F-keys. The moment TF2 took the screen, the board would snap to RED and BLU, split like a can of Team Spirit paint, because the payload waits for no one.

We don't live in that world, so this is that crossover, made by hand: one Python script for a Razer Huntsman Tournament Edition, plenty of Christmas spirit, and a benchmark of TF2 to work out when to get out of its way.

*Fan-made. Not affiliated with, endorsed by, or even noticed by Valve or Razer.*

## What's on the board

Five scenes take turns. Each plays for 40 seconds, then fades into the next over 3 seconds; the preview above is sped up.

| Scene | What you see |
|---|---|
| `tree` | **O Christmas Tree.** Twinkling baubles on a pine tree, a gold star on F5, presents underneath, snow falling all around. |
| `snow` | **Let It Snow.** Snow drifting down a moonlit sky (the moon is Pause), blown about by gusts and piling into drifts along the bottom rows. |
| `fireplace` | **Chestnuts roasting.** Stockings hung over a crackling fire with sparks flying up the chimney, a garland along the F-keys, and a little tree over the arrow keys. |
| `lights` | **Big old-fashioned bulbs.** A string of lights winds back and forth across the board, cycling through five ways to twinkle. |
| `candy` | **Candy canes.** Red and white stripes rolling by, with the odd glint of sugar. |

Over every scene:

- **Santa's sleigh.** Every one to two minutes, Rudolph's red nose leads two reindeer, the sleigh and a sack of toys across the board, leaving a trail of gold sparkles while the rest of the board dims. On Christmas Eve and Christmas Day he comes every 20 to 45 seconds.
- **Typing sparkles.** Every key you press gives off a small gold sparkle that spills onto its neighbours. Key presses are only watched, through openrazer-win's low-level keyboard hook, to place the sparkle; nothing is changed or saved.

## When TF2 starts

![Candy canes fade into a still RED/BLU split, then back](previews/tf2.gif)

While TF2 is on screen, the show steps aside. In 0.8 seconds the board fades to a still split, like a can of Team Spirit paint: RED on the left, BLU on the right, and a line leaning 45° between them. Each key takes whichever side its middle falls on, so there are no muddy purple keys along the line. The colours are the paint's own, #B8383B and #5885A2, converted for LEDs: a screen bends its colour values on a gamma curve and the LEDs don't, so the raw values would look washed out. Alt-tab away or quit the game, and Christmas fades back in.

While the split is up:

- No frames are drawn. The split is re-sent every 15 seconds, which also catches a keyboard that was unplugged.
- The typing-sparkle hook is removed, so your keystrokes don't pass through this script mid-match.
- The script uses about 0.16% of one CPU core, against 2 to 3% for the full show.

### How it decides

The idea was to tell "TF2 idle in the menu" from "TF2 playing a map". So TF2 was benchmarked in its menu and on achievement_idle, about the smallest map there is. Each state was measured with the window in front and in the background, through Windows performance counters. The test PC had a quad-core i5-2400 and a GT 1030; TF2 ran with `fps_max 60`, `mat_queue_mode 1` and `engine_no_focus_sleep 50`.

| TF2 state | TF2's CPU, averaged over 6 s (% of one core) |
|---|---|
| Main menu, on screen | 23–30% |
| achievement_idle, spawned in, on screen | 25–33% |
| Main menu, alt-tabbed | 5–9% |
| achievement_idle, alt-tabbed | 6–14% |

With the frame rate capped, the menu and a map cost the same; the cap, not the map, sets how hard TF2 works. Other measures didn't split them either:

- **GPU:** the menu sometimes used more than the map.
- **Memory and threads:** both rise when the first map loads and never drop back, so they can't tell when you've returned to the menu.

The real split is on screen versus in the background, where `engine_no_focus_sleep` throttles the game. So "busy" means TF2 is on screen, menu included:

- **Busy:** TF2's 6-second CPU average reaches 20% of a core.
- **Idle again:** the average drops below 16%.

The gap between the two stops it flickering at the edges. If you uncap `fps_max` or set `engine_no_focus_sleep 0`, TF2 burns more CPU in the background. Check `fire.log` and adjust `TF2_BUSY` and `TF2_IDLE` to match.

### Hands off the game

- TF2's CPU time comes from `NtQuerySystemInformation(SystemProcessInformation)`. That is the process list Windows keeps for every program, the same one Task Manager reads. One look every 2 seconds costs about 1.6 ms.
- The script never opens TF2's process. It doesn't read or write the game's memory, inject anything, hook the game, or touch its files.
- Only Valve can make promises about its anti-cheat. The whole check is the `Tf2Watch` class, about 70 lines, if you'd like to read it.

## Setup

You need:

- Windows 10 or 11
- Python 3.9 or later (developed on 3.12)
- A Razer Huntsman Tournament Edition (USB product ID `0x0243`). For another board, change `PID`; the key layout assumes a tenkeyless board with a 6×18 lighting matrix.
- [openrazer-win](https://github.com/Ar4ikov/openrazer-win), which controls Razer devices from user space, with no kernel driver

In a Command Prompt:

```bat
python -m venv %LOCALAPPDATA%\openrazer-win-venv
%LOCALAPPDATA%\openrazer-win-venv\Scripts\pip install openrazer-win
%LOCALAPPDATA%\openrazer-win-venv\Scripts\pythonw christmas.pyw
```

`pythonw` runs it with no window. Only one copy runs at a time.

To start it with Windows, open `shell:startup` and add a shortcut with this target:

```
"%LOCALAPPDATA%\openrazer-win-venv\Scripts\pythonw.exe" "C:\path\to\christmas.pyw"
```

### Test runs

Give a number of seconds and the script runs for that long, then exits. Use the venv's `python` to see any errors, and stop the background copy first, or both will draw at once.

- `python christmas.pyw 20` plays 20 seconds of the show.
- `python christmas.pyw 30 snow sleigh` plays only the snow scene, with Santa after 2 seconds.
- `python christmas.pyw 20 tf2` pretends TF2 is busy from second 4 to second 14.

### Settings

They are at the top of `christmas.pyw`. Restart the script after changing them.

| Setting | Default | What it does |
|---|---|---|
| `SCENES` | all five | Which scenes play, in order |
| `SCENE_SECONDS` | `40` | How long each scene lasts |
| `FADE_SECONDS` | `3` | How long one scene takes to fade into the next |
| `SLEIGH_SECONDS` | `(60, 120)` | Santa's sleigh comes every 60 to 120 seconds; `None` for never |
| `TYPING_SPARKLES` | `True` | Pressed keys sparkle |
| `BRIGHTNESS` | `1.0` | 0 to 1 |
| `FRAME_SECONDS` | `0.04` | Smaller is smoother, for a little more CPU |
| `TF2_MODE` | `True` | Step aside for TF2, showing the Team Spirit split |
| `TF2_BUSY` / `TF2_IDLE` | `20` / `16` | TF2's CPU, as % of one core averaged over 6 s, at which the split comes on and goes off |

`fire.log`, next to the script, records problems such as an unplugged keyboard, and every TF2 switch with the reading that caused it:

```
2026-12-13 13:53:39,615 TF2 busy (96% of a core): Team Spirit
2026-12-13 14:00:25,995 TF2 has closed: back to Christmas
```

The fire in those names is history. This started as a drop-in replacement for a flame effect, `fire.pyw`. The fireplace scene still burns in its colours, and the two scripts share a lock, so only one of them runs at a time.

### Previews

The animations above come from `tools/make_previews.py`, which draws the show without a keyboard. It needs only Pillow:

```bat
python tools\make_previews.py
```

## The fine print

Team Fortress 2 and TF2 are trademarks of Valve Corporation; Razer and Huntsman are trademarks of Razer Inc. This is an unofficial fan project, not affiliated with or endorsed by either company. No Valve artwork is included: the TF2 mode is just two paint colours. openrazer-win is a separate project under GPL-2.0-or-later and is installed separately.

## License

[MIT](LICENSE). Use it, change it and share it as you like. It comes as is, with no warranty: if your keyboard, your PC or your K/D ratio suffers, nobody here is at fault.
