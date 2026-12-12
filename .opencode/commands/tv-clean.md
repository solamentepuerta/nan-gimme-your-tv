---
description: Clean Your TV — back up enabled packages, kill animations, disable safe bloatware
---

Speed up the TV using the `tv-simplify-debloat` skill.

Target device: `$ARGUMENTS` (if empty, use the `default_device`).

1. Preview the whole cleanup first. This prints every `adb` command and writes nothing:

   ```bash
   python scripts/tv.py --dry-run simplify --level safe $ARGUMENTS
   ```

   Show the user the package list that will be disabled and how many were skipped as
   protected (`data/protected-packages.json`).

2. Run it for real. `simplify` exports `backups/enabled-packages-<device>-<timestamp>.txt`
   automatically before disabling anything, then sets all three animation scales to `0`:

   ```bash
   python scripts/tv.py simplify --level safe $ARGUMENTS
   ```

3. Only if the user explicitly asks for more (Appstore, Prime Video, OTA updater, Play Games,
   Meet, Photos) run the aggressive pass — and say out loud that OTA blocking stops security
   updates:

   ```bash
   python scripts/tv.py simplify --level aggressive $ARGUMENTS
   ```

4. Verify with `python scripts/tv.py doctor $ARGUMENTS`, then report the backup filename so the
   change can always be undone:

   ```bash
   python scripts/tv.py restore --backup backups/enabled-packages-<device>-<timestamp>.txt $ARGUMENTS
   ```

Never run `pm uninstall`. Never disable a package missing from the dataset; add it to
`data/bloatware-<platform>.json` (with a description and risk) first.
