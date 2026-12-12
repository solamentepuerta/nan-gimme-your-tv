# 📺 gimme-your-tv-gran

> **"Gran, gimme your TV."** — An ADB & RustDesk automation toolkit powered by AI agent skills (**OpenCode**) to simplify, debloat, and remotely rescue a family member's **Fire TV Stick** or **Android TV** without asking them to click popups.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Fire%20OS%20%7C%20Android%20TV-orange.svg)]()
[![Agent Ready](https://img.shields.io/badge/OpenCode-Skills%20Ready-brightgreen.svg)]()

## Why this exists

Helping an elderly relative troubleshoot a streaming stick over the phone is frustrating—especially when:
- The interface feels sluggish due to background telemetry and heavy animations.
- An **IPTV app logs out** or demands a **manual APK update** with confusing on-screen prompts.
- Remote desktop apps trigger Android's *"Start recording or casting?"* popup that nobody at home knows how to accept.

**`gimme-your-tv-gran`** pairs **ADB** (over Tailscale or local Wi-Fi) with modular **OpenCode agent skills** so you can tell an AI assistant (like DeepSeek, Claude, or GPT) what went wrong in plain language and let it execute safe, reversible fixes.

---

## Key Capabilities (Agent Skills)

| Skill | Purpose |
| :--- | :--- |
| **`tv-remote-setup`** | Sideloads **RustDesk**, grants unattended screen-capture permission (`PROJECT_MEDIA`), enables Accessibility input, and prevents deep sleep. |
| **`tv-simplify-debloat`** | *Clean Your TV* mode: backs up active packages, disables UI animations for instant navigation, and safely disables Fire OS / Android TV bloatware. |
| **`tv-iptv-rescue`** | Silently downloads and updates the IPTV APK (`adb install -r -d`), clears frozen states, and assists with fast credential re-entry via ADB or RustDesk. |
| **`tv-quick-assist`** | Takes silent screenshots (`screencap`), checks RAM/storage, and launches or restarts **YouTube**, **Netflix**, or **IPTV** with one command. |

---

## One-Time Physical Setup (5 Minutes)

Before managing the TV remotely, prepare the device once in person:

1. **Enable Developer Options & ADB:**
   - **Fire TV Stick:** Go to **Settings > My Fire TV > About**, click the device name **7 times**, then go back to **Developer Options** and enable **ADB Debugging**.
   - **Android TV / Google TV:** Go to **Settings > System > About**, click **Android TV OS Build** **7 times**, then enable **USB / Network Debugging**.
2. **Connect to your remote network (Tailscale):**
   - Either expose your home subnet via a Tailscale Subnet Router (`192.168.1.0/24`) or sideload Tailscale directly onto the TV stick.
   - Assign a static local IP to the TV in your router settings.
3. **Authorize your computer's ADB key:**
   ```bash
   adb connect <TV_IP>:5555
   ```
   Check **"Always allow from this computer"** on the TV screen and click **OK**.

---

## Getting Started with OpenCode

1. **Clone the repository:**
   ```bash
   git clone https://github.com/<your-username>/gimme-your-tv-gran.git
   cd gimme-your-tv-gran
   ```

2. **Configure your devices and apps:**
   ```bash
   cp config/devices.example.json config/devices.json
   cp config/apps.example.json config/apps.json
   ```
   Edit `config/devices.json` with your TV's Tailscale/LAN IP and `config/apps.json` with your IPTV package name (and optional update URL).

3. **Launch OpenCode and talk to your agent:**
   ```bash
   opencode
   ```
   Example prompts:
   - *"Connect to gran-tv and run `tv-simplify-debloat` to speed up the menus and disable telemetry."*
   - *"Gran's IPTV app is asking for a manual update. Use `tv-iptv-rescue` to install the latest APK and open it."*
   - *"Take a quick screenshot with `tv-quick-assist` to see what's on her screen, then open YouTube."*

---

## Safety & Reversibility

- **No destructive uninstalls:** Debloating strictly uses `adb shell pm disable-user --user 0 <package>`—never `pm uninstall`.
- **Automatic backups:** Every cleanup exports the current list of enabled packages to `backups/` before making changes.
- **Core system protection:** Launchers, settings, and remote-access services are explicitly protected in `AGENTS.md`.
# nan-gimme-your-tv
