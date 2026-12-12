---
description: Show TV health — adb, connection, platform, ABI, RAM, /data, and what is on screen
---

Check the status of the family TV using the `tv-quick-assist` skill.

Target device: `$ARGUMENTS` (if empty, use the `default_device` in `config/devices.json`).

1. Run the doctor and read its output:

   ```bash
   python scripts/tv.py doctor $ARGUMENTS
   ```

2. If it reports `not connected`, do **not** guess an IP and do **not** run `adb connect` yourself.
   Tell the user the device is offline and stop. Local `--dry-run` checks are still fine:

   ```bash
   python scripts/tv.py --dry-run doctor
   ```

3. If it reports `connected`, capture the screen and describe what is visible:

   ```bash
   python scripts/tv.py screenshot $ARGUMENTS
   ```

   Note: DRM video in Netflix may appear black; menus, dialogs and errors stay visible.

4. Check that remote access is still wired up (capture grant, accessibility, Doze exemption):

   ```bash
   python scripts/tv.py remote-check $ARGUMENTS
   ```

   If it exits `1` or prints `NEEDS ATTENTION`, reapply the missing piece from the
   `tv-remote-setup` skill - never "fix" it by reinstalling over the existing app.

5. Summarise: platform (`fireos` / `androidtv`), CPU ABI, free RAM, free `/data`, foreground app,
   and whether YouTube, Netflix and IPTV packages resolve from `config/apps.json`.
   Flag any package still set to `com.example.*`.
