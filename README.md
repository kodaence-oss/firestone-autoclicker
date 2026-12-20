# Firestone Autoclicker (community fork)

> **Status: experimental.** The changes in this fork were tested offline (image matching on screenshots, OCR on screenshots, the window logic with stand-ins) but **have not yet been verified against the live game**. Expect rough edges and please open issues.

This is a modified version of [Marco-Sulla/firestone_autoclicker](https://github.com/Marco-Sulla/firestone_autoclicker) by Marco Sulla, licensed under the **GNU GPL v3** (see `LICENSE`). The original is no longer maintained. This fork is free, non-commercial and not affiliated with the game's developers.

**Modified by:** [kodaence-oss](https://github.com/kodaence-oss). Files changed or added are marked as modified, as the GPL requires.

## What changed compared with upstream

* Installs missing Python packages by itself on first start
* Auto-prestige and hero upgrades on by default (`--no-prestige` to turn off)
* Randomised pauses between actions, never longer than 60 s (`[timing]`)
* Fix for the "Failed to find guild / keeps pressing Esc / Exit dialog" problem (upstream issue #4)
* `--auto-scale`: measures how big the game is drawn (the Steam version is roughly 1.3-1.4x bigger than the images in `image/`) and rescales the image search
* A simple window (`python firestone.py` or `Start Firestone.bat`) with start/stop, setup, stats and log buttons, plus a console-menu fallback
* CSV activity log and `--summary`
* Hero / war machine stats read from the screen (OCR) into an Excel sheet (`--stats`)
* Oracle loop, guardian training for any guardian, awake back-off, `--check-images`, `--recrop`, `--debug`

Click/scroll coordinates in `[coordinates]` are still upstream's and may need adjusting for the Steam layout.

## Use at your own risk

Automating a game may be against its terms of service. You are responsible for how you use this.

---

## Quick start
**Quick start (Windows):** double-click `Start Firestone.bat`, or run `python firestone.py` with no options.
A window opens with every choice: start/stop the bot, first-time setup, image repair, stats and logs.
Run it once with the game on its main screen and press **"1. Detect game size and fix the guild icon"**.
In PowerShell the command must start with `python` (or `py`): `python firestone.py --auto-scale`,
not `firestone.py --auto-scale`.

While something runs, the window hides and a small always-on-top bar appears at the top of the screen
with a **Stop** button, so it can be stopped even though the game fills the screen.
If tkinter is missing, the same choices appear as a numbered menu in the console.
Everything the buttons do also works as command-line options (`python firestone.py --help`).

---

## Original upstream README

## IMPORTANT NOTE
I do not maintain anymore this script.  
Feel free to open an issue, but I will not fix anything, I can say you what to do to make it working. I also accept PRs.  
You can clone the repo, of course, or ask me the ownership of the repo.  
For more info, read here: https://github.com/Marco-Sulla/firestone_autoclicker/issues/4

## Features:
* claim and starts the firestone researches
* claims and starts alchemist researches (dust ones disabled by default)
* does map missions
* claims and starts oracle rituals
* claims and starts guild expeditions
* does machine daily missions
* if activated, upgrade preferred heroes (configurable in `firestone.ini`) and auto-prestige. Useful after prestiging
* auto-press preferred leader power (configurable in `firestone.ini`)
* fights in the arena
* gets the free pickaxes and hit the crystal
* claim daily and weekly quests
* spends the beer in the tavern
* uses the free train on the guardians
* hits the chaos
* open chests (apart chests that can contain sigils)
* gets daily rewards
* awake heroes
* claim reward from last message in the mailbox
* auto-claim stars in Decorated Heroes (if activated)

## Steps to make it working from source code

### For Windows

1. Install Python: https://www.python.org/downloads/windows/ (3.10 – 3.13 should all work; dependencies are no longer pinned to old versions)
2. Install git: https://git-scm.com/download/win
3. open a cmd: https://www.google.com/search?channel=fs&client=ubuntu-sn&q=windows+open+cmd
4. clone the repo with `git clone https://github.com/kodaence-oss/firestone-autoclicker`
5. do `cd firestone-autoclicker`
6. `python -m venv venv`
7. `venv\Scripts\activate`
8. `pip install -r requirements.txt` (optional: the script now installs anything missing by itself on first start)
9. (optional) make sure the window with Firestone is the next one you access clicking alt+tab
10. `python firestone.py`
11. enjoy!

The game uses primarily image recognition, but it needs some x and y coordinates on the screen. You can customize them and other options in the file `firestone.ini`

Auto-upgrade of heroes and auto-prestige are now **on by default**. When you hit a wall and want to upgrade by hand, use `python firestone.py --no-prestige` (`-p` is still accepted, it does nothing new)

If you want to make the guardian hit for faster restart after prestige, `python firestone.py fire`

If you want to start also dust researches in Alchemist, `python firestone.py -d`

If you want to disable automatic Tavern, `python firestone.py -t` (useful for Decorated Heroes)

`python firestone.py pre` is equivalent to `python firestone.py fire -p`

If you want to claim starts in Decorated Heroes event, `python firestone.py -e` (only for laziness. Unclaimed stars in Decorated Heroes are sent in the mailbox anyway)


## Extra options

* `-v` / `--verbose` logs what the script does, `--debug` logs everything (including every image it did not find)
* `--no-switch` skips the initial alt+tab (use it if the game window is already focused)
* `--check-images` takes a screenshot after 5 seconds and prints how well every image in `image/` matches it, then exits

## If it does nothing / clicks the wrong things

The script finds buttons by comparing small screenshots in `image/` with your screen, so it breaks when the game UI changes or your setup differs:

1. Set Windows display scaling to 100% and run the game at the resolution the coordinates in `firestone.ini` were made for (they look like 1920x1080 fullscreen).
2. Open the game on the screen you want to test (for example the main screen with the advice icons visible), run `python firestone.py --check-images`, and switch back to the game within 5 seconds.
3. Anything scoring `0.90+` is fine. Images that should be visible but score low are outdated: re-crop them from a screenshot of your game and overwrite the file in `image/` (keep the same name).
4. Move the mouse to a screen corner to stop the script (PyAutoGUI failsafe), or press Ctrl+C in the terminal.

## Timing and the escape-key problem

* Every pause between actions is random (`[timing]` in `firestone.ini`) and the script never waits more than 60 seconds between actions or between check cycles. In `fire` mode the cycle wait used to be 100 s and is now capped at 60 s.
* The "spams esc / exit-game dialog keeps appearing" problem (upstream issue #4) is addressed: `get_main_screen` no longer presses esc if the guild icon is already visible, and after each esc it waits up to `esc_wait` seconds, polling for the guild icon, before pressing esc again.
* `--debug` now also prints the best match score for every image that was not found. As the original author advises: if it is just under the threshold, replace the image with a fresh crop; if you want a quick global fix, set `confidence_offset = 0.05` in `[matching]`. Thresholds are never pushed below 0.7.
* The upstream Steam thread says the Steam version looks different from the browser version the images were cut from. If `--check-images` shows most images scoring low, re-crop them from your own screen.

## Activity log

Every action the script completes (and every failure) is appended to `firestone_log.csv` (timestamp, level, message), which opens directly in Excel. `python firestone.py --summary` prints what was done, how often each thing failed (a high failure count on one message means that image is outdated) and the average time between prestiges. Disable or move it in `[logging]` in `firestone.ini`.

## Hero and war machine stats into a spreadsheet

`python firestone.py --stats` reads the hero / war machine screens you open yourself (it never clicks) and keeps `firestone_stats.xlsx` up to date: sheets **Heroes**, **War machines** and **History** (every change with a timestamp; the same data is in `firestone_stats_history.csv`). Open a hero's Info, Equipment, Awakening, Gear / Jewel / Soulstone enchanting tabs and a war machine's Info / Upgrades tab, and leave each open for a few seconds. `python firestone.py --stats-file shot1.png shot2.png` does the same from saved screenshots.

It needs the Tesseract OCR program (Windows installer: https://github.com/UB-Mannheim/tesseract/wiki, tick "add to PATH"); the Python packages `pytesseract` and `openpyxl` are installed automatically. Close the xlsx in Excel before the next update, or it is saved as `firestone_stats.tmp.xlsx`.

Limits: values use the game's own notation (`439.39gg`, `54.2K%`) and are stored as text, not numbers; the Seals of power tab and war machine names/rarity are not read; the layout was measured on a 1920x1080 game window (set `scale` / `region` in `[stats]` otherwise).

## Not a 1920x1080 window / Steam

All coordinates in `firestone.ini` and all images in `image/` are for a 1920x1080 game area at the top-left of the screen. If yours differs, fill in `[window]` (`x`, `y`, `scale`, optionally `width`/`height`): every coordinate and every image is then scaled and offset automatically.

To replace an image that is not found (see `--check-images` / `--debug`), show the icon in the game and run `python firestone.py --recrop guild` (or any name from `image/`), drag a box around the icon and press ENTER. The old image is kept as `NAME_original.png`.

## Fixes for the problems reported upstream

* **Guardian (dragon/phoenix...) training never started:** the script only knew advice icons for guardian 1 (level 5) and guardian 3. It now tries every `image/guardian_advice_*.png`, so for another guardian just create the file: `--recrop guardian_advice_2_5` while its advice icon is on screen.
* **Oracle restarted only some rituals:** it claimed and started a single ritual per pass. It now repeats until nothing is left.
* **Awake advice clicked forever:** after 3 passes without an awakenable hero the script pauses awake for 15 minutes and logs why. The real fix is still in the game: set the awake multiplier to x1.

## "Failed to find guild" / the script keeps pressing Esc and hitting Exit

The images in `image/` were cut from a smaller rendering of the game. On Steam at 1920x1080 the UI is about 1.3-1.4x bigger, so no image matches (the guild icon is the one that matters: it is how the script knows it is on the main screen).

1. Show the game's **main screen** (guild icon and advice icons visible).
2. `python firestone.py --auto-scale`. It measures the real size and saves `image_scale` in `firestone.ini`.
3. Start normally. If the guild icon is still not found 3 times in a row the script now stops with a message instead of pressing Esc for ever.

`image_scale` only resizes the images. Click coordinates in `[coordinates]` are separate (`[window] scale`, `x`, `y`) and may still need adjusting for the Steam layout.
