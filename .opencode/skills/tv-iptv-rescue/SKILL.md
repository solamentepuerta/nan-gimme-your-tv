---
name: tv-iptv-rescue
description: Rescues the IPTV app when it demands a manual APK update or logs out — silent APK updates via scripts/tv.py, app restarts, and fast credential re-entry.
---

# IPTV Update & Session Rescue

Use this skill whenever the family member's IPTV app shows a mandatory update screen, crashes,
or logs out of its session.

All device work goes through `python scripts/tv.py`; add `--device <name>` when the household has
more than one TV, and `--dry-run` to print the exact `adb` lines first.

## 1. Confirm the device and the real IPTV package
```bash
python scripts/tv.py doctor --device <name>
```
`doctor` classifies `fireos` vs `androidtv` and reports the CPU ABI before any install.

The IPTV package is resolved from `config/apps.json` (`apps.iptv.packages.<platform>`). If it is
still `com.example.iptv.player`, find the real one and ask the user to save it:
```bash
adb shell pm list packages -3
```
Never guess or hard-code a package name.

## 2. Silent APK update (no on-screen downloader)
Preview exactly what will run, with no device contact:
```bash
python scripts/tv.py --dry-run iptv-update --apk ./apk/iptv-latest.apk --device <name>
```

Then run it for real. It installs with `-r -d` (keeps playlists and login state), force-stops the
app and relaunches it:
```bash
python scripts/tv.py iptv-update --apk ./apk/iptv-latest.apk --device <name>
```
An `https://` URL is accepted in place of a local path; the APK is downloaded into `./apk/` first.

- `INSTALL_FAILED_UPDATE_INCOMPATIBLE` means the APK is signed with a different key. Warn the
  user that the old version must be uninstalled — which loses the playlist login — and wait for
  explicit confirmation. Never uninstall on your own.
- `INSTALL_FAILED_INSUFFICIENT_STORAGE`: check `/data` with `doctor`, then free space with
  `adb shell pm trim-caches 1G`.

## 3. Session logout recovery (fast re-login)
1. Show the login screen: `python scripts/tv.py screenshot --device <name>` (or open RustDesk,
   `com.carriez.flutter_hbb`).
2. Inject text instead of D-pad typing once a field has focus:
   ```bash
   adb shell input text "<escaped_string>"
   adb shell input keyevent 20   # DPAD_DOWN
   adb shell input keyevent 66   # ENTER / OK
   ```
3. Confirm recovery with a final screenshot: channels or the main menu must be visible.
