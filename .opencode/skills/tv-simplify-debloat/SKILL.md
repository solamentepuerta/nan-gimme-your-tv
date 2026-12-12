---
name: tv-simplify-debloat
description: Clean Your TV mode — backs up enabled packages, disables UI animations, and safely disables curated Fire OS or Android TV bloatware through scripts/tv.py, with one-command rollback.
---

# TV Simplification & Safe Debloat ("Clean Your TV" Mode)

Use this skill to make an older or cluttered Fire TV Stick / Android TV feel fast, responsive and
distraction-free. Every step is a `scripts/tv.py` command and every change is reversible.

Pass `--device <name>` when more than one TV is registered.

## Step 1: Preview the whole change (writes nothing)
```bash
python scripts/tv.py --dry-run simplify --level safe --device <name>
```
This prints the exact `adb` lines, the packages that would be disabled, and how many candidates
were refused because they appear in `data/protected-packages.json`. Show the list to the user
before running for real.

## Step 2: Back up enabled packages
```bash
python scripts/tv.py backup --device <name>
```
Writes `backups/enabled-packages-<device>-<timestamp>.txt`. `simplify` also runs this
automatically as its first step, so a rollback file always exists — quote its filename to the user.

## Step 3: Disable animations and safe bloatware
```bash
python scripts/tv.py simplify --level safe --device <name>
```
- Sets `window_animation_scale`, `transition_animation_scale` and `animator_duration_scale` to `0`
  — the single biggest win on a low-RAM stick.
- Disables only `risk: safe` entries from `data/bloatware-<platform>.json` (telemetry,
  diagnostics, ads, unused store apps) that are actually installed and currently enabled.
- Uses `pm disable-user --user 0` only. It never uninstalls, never clears data, and never touches
  a protected package.
- Fire OS may refuse some packages at the OS level (`SecurityException: Cannot disable a protected
  package`). Those are reported as `os-protected` and skipped, and the run continues — a refusal is
  normal, not a failure. If it reports `PARTIAL`, send the exact list back to the user.

## Step 4: Aggressive pass (explicit request only)
```bash
python scripts/tv.py simplify --level aggressive --device <name>
```
Adds Appstore / Prime Video / OTA updater (Fire OS) or Play Games / Meet / Photos / YouTube Music
(Android TV). Say out loud that OTA blocking stops security updates, and confirm before running.

## Step 5: Verify
```bash
python scripts/tv.py doctor --device <name>
```
Check `/data` free space and that the launcher still responds, then take a screenshot for proof.

## Rollback
```bash
python scripts/tv.py restore --backup backups/enabled-packages-<device>-<timestamp>.txt --device <name>
```
Re-enables every package in the backup (minus protected ones) and sets all three animation scales
back to `1`. Individual package: `adb shell pm enable <package>`.

## Housekeeping
```bash
adb shell pm trim-caches 1G
```
Safe at any time — it only drops cached files, never app data.
