---
name: tv-quick-assist
description: Live TV diagnostics, silent screenshots, and one-command launching or restarting of YouTube, Netflix, and IPTV on Fire OS or Android TV via scripts/tv.py.
---

# Quick Remote Assist (YouTube, Netflix, IPTV & Live Diagnostics)

Use this skill for everyday remote help: checking what is on screen, judging device health, or
switching straight to **YouTube**, **Netflix**, or **IPTV**.

Everything below is a `scripts/tv.py` subcommand — stdlib only, no live device needed to preview.
Pass `--device <name>` for a specific TV and `--dry-run` to see the exact `adb` calls.

## 1. Health check ("is the TV reachable and healthy?")
```bash
python scripts/tv.py doctor --device <name>
```
Reports: `adb` binary, connection state, platform (`fireos` / `androidtv`), CPU ABI, total RAM and
`/data` usage. It never connects to a device on its own — if the state is `not connected`, tell
the user rather than inventing an IP.

## 2. Silent screen check ("what is on the TV right now?")
```bash
python scripts/tv.py screenshot --device <name>
```
Writes `screenshots/tv-<device>-<timestamp>.png` from `adb exec-out screencap -p` without
interrupting playback or showing a popup.

DRM-protected video in Netflix may appear black, while menus, dialogs and error overlays stay
visible — a black frame is not proof of a fault.

## 3. One-command launcher / unfreeze
```bash
python scripts/tv.py launch youtube --device <name>
python scripts/tv.py launch netflix --device <name>
python scripts/tv.py launch iptv    --device <name>
```
Packages come from `config/apps.json` for the detected platform, so no package names are hard-coded
here. Each launch force-stops the app first (clears a frozen surface) then sends the launcher
intent. If the tool reports a `com.example.*` placeholder, fix `config/apps.json` — do not
substitute a package of your own.

## 4. Remote D-Pad & media keys
Only use these when a full RustDesk session is overkill. Verify with a screenshot afterwards.
- **Home:** `adb shell input keyevent 3`
- **Back:** `adb shell input keyevent 4`
- **Select / OK:** `adb shell input keyevent 66`
- **Up / Down / Left / Right:** `19` / `20` / `21` / `22`
- **Play / Pause:** `adb shell input keyevent 85`
- **Volume Up / Down / Mute:** `24` / `25` / `164`
