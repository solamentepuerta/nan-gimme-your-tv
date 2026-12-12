---
description: Rescue a broken or logged-out IPTV app — silent APK update, restart, fast re-login
---

Rescue the IPTV app using the `tv-iptv-rescue` skill.

Target device: `$ARGUMENTS` (if empty, use the `default_device`).

1. Confirm the device and the configured IPTV package first:

   ```bash
   python scripts/tv.py doctor $ARGUMENTS
   ```

   Stop and ask the user for the real package name if `config/apps.json` still contains
   `com.example.iptv.player`. Never guess a package name.

2. Preview the update exactly as it will run (no device contact, no changes):

   ```bash
   python scripts/tv.py --dry-run iptv-update --apk ./apk/iptv-latest.apk $ARGUMENTS
   ```

3. Install over the existing app, force-stop it and relaunch it. `-r -d` keeps playlists and login
   state; the package itself comes from `config/apps.json`:

   ```bash
   python scripts/tv.py iptv-update --apk <PATH_OR_URL> $ARGUMENTS
   ```

   - Prefer a local file in `./apk/`. A direct `https://` link is also accepted and downloaded first.
   - If adb reports `INSTALL_FAILED_UPDATE_INCOMPATIBLE`, the APK was signed by a different key.
     Warn the user that uninstalling loses the playlist login, and wait for their confirmation
     before doing anything else.

4. If the app is running but logged out, take a screenshot so the user can see the login form:

   ```bash
   python scripts/tv.py screenshot $ARGUMENTS
   ```

   Then either open RustDesk for visual help or inject text into the focused field
   (`adb shell input text ...`, `DPAD_DOWN` = 20, `ENTER` = 66). Never type credentials into
   a chat, and never store them in the repository.

5. Finish with a screenshot of the live channel list or main menu as proof of recovery.
