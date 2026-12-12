# 📺 gimme-your-tv-gran

> **"Gran, gimme your TV."** — An ADB & RustDesk automation toolkit powered by AI agent skills (**OpenCode**) to simplify, debloat, and remotely rescue a family member's **Fire TV Stick** or **Android TV** without asking them to click popups.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Fire%20OS%20%7C%20Android%20TV-orange.svg)]()
[![Python](https://img.shields.io/badge/Python-3.8%2B%20stdlib%20only-blue.svg)]()
[![Agent Ready](https://img.shields.io/badge/OpenCode-Skills%20Ready-brightgreen.svg)]()

## Why this exists

Helping an elderly relative troubleshoot a streaming stick over the phone is frustrating—especially when:
- The interface feels sluggish due to background telemetry and heavy animations.
- An **IPTV app logs out** or demands a **manual APK update** with confusing on-screen prompts.
- Remote desktop apps trigger Android's *"Start recording or casting?"* popup that nobody at home knows how to accept.

**`gimme-your-tv-gran`** pairs a zero-dependency **Python CLI** with **OpenCode agent skills**, so you can describe the problem in plain language and let an AI assistant run safe, reversible fixes — or run the same commands yourself.

---

## Quickstart (2 minutes)

Requirements: **Python 3.8+** (standard library only) and **Android platform-tools** (`adb` on your `PATH`).

```bash
git clone https://github.com/<your-username>/gimme-your-tv-gran.git
cd gimme-your-tv-gran

# 1. Describe your TVs and your IPTV app (optional but recommended)
cp config/devices.example.json config/devices.json
cp config/apps.example.json config/apps.json

# 2. Everything works offline: preview the exact adb commands, no device needed
python scripts/tv.py --dry-run doctor
python scripts/tv.py --dry-run simplify --level safe

# 3. With the TV switched on and ADB authorized
adb connect 192.168.1.50:5555
python scripts/tv.py doctor --device gran-tv
python scripts/tv.py simplify --level safe --device gran-tv
```

Validate the whole repository at any time:

```bash
python tests/validate_repo.py       # datasets, skills, commands, dry-run matrix
python tests/integration_offline.py # real code paths against a fake adb, no TV needed
```

---

## CLI reference (`scripts/tv.py`)

Global flags work before or after the subcommand: `--device <name>`, `--dry-run`, `--serial <ip:port>`.

| Command | What it does |
| :--- | :--- |
| `doctor` | `adb` binary, connection state, platform (`fireos` / `androidtv`), CPU ABI, RAM, `/data` usage. |
| `backup` | Exports enabled packages to `backups/enabled-packages-<device>-<timestamp>.txt`. |
| `simplify --level safe\|aggressive` | Sets the three animation scales to `0`, backs up first, then disables curated bloatware with `pm disable-user --user 0`. |
| `restore --backup <file>` | Re-enables every package in a backup and returns animations to `1`. |
| `iptv-update --apk <path_or_url>` | Downloads if needed, installs with `adb install -r -d`, force-stops and relaunches IPTV. |
| `launch <youtube\|netflix\|iptv>` | Resolves the package from `config/apps.json` and launches it. |
| `screenshot` | Captures the framebuffer to `screenshots/tv-<device>-<timestamp>.png`. |
| `remote-check` | Audits unattended access: both apps installed, `PROJECT_MEDIA` grant, accessibility service, screen timeout, Doze exemption. Exit `1` on drift. |

`--dry-run` prints the exact `adb` command lines, writes nothing, and never connects to a device — so the whole toolkit can be developed and tested with no TV attached.

### Datasets (`data/`)
| File | Purpose |
| :--- | :--- |
| `protected-packages.json` | RustDesk, Tailscale, launchers, settings, Play Services: **never** disabled. |
| `bloatware-fireos.json` | Curated Fire OS entries: `package`, `name`, `category`, `risk` (`safe`/`aggressive`), `description`. |
| `bloatware-androidtv.json` | Same schema for Android TV / Google TV. |

`--level safe` disables `risk: safe` only; `--level aggressive` adds `risk: aggressive` (Appstore, Prime Video, OTA, Play Games, Meet…). A package in `protected-packages.json` is always skipped, even if someone adds it to a bloatware file — and the validator fails the build if the two ever overlap.

---

## Agent skills & slash commands

| Skill | Purpose |
| :--- | :--- |
| **`tv-remote-setup`** | Sideloads **RustDesk**, grants unattended screen capture (`PROJECT_MEDIA`), enables Accessibility input, prevents deep sleep. |
| **`tv-simplify-debloat`** | *Clean Your TV* mode: backup, kill animations, disable curated bloatware, one-command rollback. |
| **`tv-iptv-rescue`** | Silent IPTV APK updates (`adb install -r -d`), frozen-app restarts, fast credential re-entry. |
| **`tv-quick-assist`** | Silent screenshots, RAM/storage checks, and one-command launches of YouTube, Netflix or IPTV. |

Slash commands in `.opencode/commands/`: **`/tv-status`**, **`/tv-clean`**, **`/tv-rescue-iptv`**.

---

## One-time physical setup (5 minutes)

1. **Enable Developer Options & ADB:**
   - **Fire TV Stick:** **Settings > My Fire TV > About**, click the device name **7 times**, then enable **ADB Debugging** in **Developer Options**.
   - **Android TV / Google TV:** **Settings > System > About**, click **Android TV OS Build** **7 times**, then enable **USB / Network Debugging**.
2. **Reach the TV remotely:** expose the home subnet through a Tailscale subnet router (`192.168.1.0/24`) or sideload Tailscale onto the stick, and give the TV a static local IP.
3. **Authorize your computer's key:**
   ```bash
   adb connect <TV_IP>:5555
   ```
   Tick **"Always allow from this computer"** on the TV.

---

## Safety & reversibility

- **No destructive uninstalls:** debloating only ever uses `adb shell pm disable-user --user 0 <package>` — never `pm uninstall`.
- **Automatic backups:** `simplify` exports the enabled package list to `backups/` before the first change.
- **Protected core:** launchers, settings, Play Services, RustDesk and Tailscale live in `data/protected-packages.json` and are skipped unconditionally.
- **No surprise connections:** nothing in this repo dials an IP on its own; `--dry-run` and the test suite run with no device attached.
- **Auditable:** `python tests/validate_repo.py` checks JSON, dataset overlap, skill frontmatter and every CLI subcommand.

## Repository layout

```
scripts/tv.py              CLI: doctor, backup, simplify, restore, iptv-update, launch, screenshot,
                           remote-check
data/                      protected + curated bloatware datasets
tests/validate_repo.py     repository + CLI validation suite
.opencode/skills/          agent playbooks (tv-remote-setup, tv-simplify-debloat, tv-iptv-rescue, tv-quick-assist)
.opencode/commands/        slash commands (/tv-status, /tv-clean, /tv-rescue-iptv)
config/*.example.json      schema reference; copy to *.json for your own devices
apk/ backups/ screenshots/ local artifacts (git-ignored)
```

## License

MIT — see [LICENSE](LICENSE).
