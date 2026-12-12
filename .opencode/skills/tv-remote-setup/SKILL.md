---
name: tv-remote-setup
description: Sideloads RustDesk onto a Fire TV Stick or Android TV via ADB and configures unattended screen capture (PROJECT_MEDIA), Accessibility input control, and sleep prevention, after verifying the device with scripts/tv.py.
---

# Unattended Remote Access Setup (RustDesk)

Use this skill to install or repair visual remote control so you can see and operate the TV without
asking anyone at home to accept a recording prompt.

Run `--dry-run` on the checks below to preview without a live device.

## 1. Verify the device and pick the right APK
```bash
python scripts/tv.py doctor --device <name>
```
`doctor` prints the CPU ABI. Then, in `./apk/`, choose the RustDesk build that matches:
`arm64-v8a` / `aarch64` -> `arm64`, `armeabi-v7a` -> `armv7`.
If the APK is missing, ask the user to download the matching release from
`https://github.com/rustdesk/rustdesk/releases` into `./apk/`. Never install an APK whose
architecture does not match.

## 2. Install RustDesk
```bash
adb install -r ./apk/<rustdesk-apk-file>.apk
```
`-r` reinstalls over an existing copy and keeps its settings and ID.

## 3. Grant unattended screen capture (`PROJECT_MEDIA`)
Prevents the *"RustDesk will start capturing everything that's displayed on your screen"* dialog
on every connection:
```bash
adb shell appops set com.carriez.flutter_hbb PROJECT_MEDIA allow
adb shell appops get com.carriez.flutter_hbb PROJECT_MEDIA   # must report: allow
```

## 4. Enable the Accessibility service for input
Inspect what is already enabled so nothing is overwritten:
```bash
adb shell settings get secure enabled_accessibility_services
adb shell dumpsys package com.carriez.flutter_hbb | grep -i InputService
```
Append the RustDesk component (normally
`com.carriez.flutter_hbb/com.carriez.flutter_hbb.InputService`) to the existing value:
```bash
adb shell settings put secure enabled_accessibility_services <existing>:com.carriez.flutter_hbb/com.carriez.flutter_hbb.InputService
adb shell settings put secure accessibility_enabled 1
```

## 5. Prevent deep sleep and Wi-Fi dropouts
```bash
adb shell settings put secure sleep_timeout 0
adb shell settings put system screen_off_timeout 2147483647
```

## 6. Launch and hand over
```bash
python scripts/tv.py launch iptv --device <name>   # prove input works on a real app
python scripts/tv.py screenshot --device <name>    # confirm what the user sees
```

## 7. Keep it working (survives reboots and debloat runs)

Both apps are in `data/protected-packages.json`, so `simplify` and `restore` never touch them.
On the device, exempt them from Doze so Fire OS cannot kill them in standby:

```bash
adb shell cmd deviceidle whitelist +com.carriez.flutter_hbb
adb shell cmd deviceidle whitelist +com.tailscale.ipn
adb shell cmd deviceidle whitelist          # must list both under "user,"
```

Then verify the whole stack with one command:

```bash
python scripts/tv.py remote-check --device <name>   # exit 0 and "problems: none"
```

What each check protects against:

| Check | Breaks when |
| :--- | :--- |
| apps installed | an OTA or a wipe removes them |
| `PROJECT_MEDIA allow` | the user taps *Detener servicio* or clears app data - capture prompt returns |
| accessibility service | Fire OS drops it after an update - keys/clicks stop working |
| `screen_off_timeout` / `sleep_timeout` | a settings reset - the remote view goes black |
| Doze exemption | standby kills the process - the TV looks offline until someone opens the app |

Things that do **not** survive on their own: the one-time password (changes on service restart), so
read it from the TV; and the app must have been opened once after a factory reset.

## Field notes (Fire OS 7, verified live)

- The dialog ordering on first launch is: anti-scam countdown -> *Start service*. The permanent
  grant comes from `PROJECT_MEDIA allow`; a **one-time password** is shown next to the ID, which is
  what you actually use to connect.
- If the app asks for a **log folder** and the picker never appears, that is Fire OS 7 having no
  `OPEN_DOCUMENT_TREE` handler (`cmd package query-activities` finds nothing,
  `com.amazon.ftv.profilepicker` does not count). Dismiss it — logs are optional, capture still
  works. Do not waste taps trying to satisfy the picker.
- `pm grant ... READ_EXTERNAL_STORAGE` fails with *has not requested permission*: the manifest does
  not declare it. Ignore, do not chase it.
- `input keyevent 4` (BACK) **closes an open dialog** (that is how the useless log-folder prompt is
  dismissed) but with no dialog open it leaves RustDesk for the Fire TV settings screen.
- Restart after the app was stopped (reboot, force-stop, crash), in this exact order: launch it,
  tab *Compartir pantalla*, tap **Iniciar Servicio**, BACK to dismiss *"Elija Android -> media para
  guardar los archivos de registro"*, then **Aceptar** on the *"Habilitar la captura de pantalla..."*
  warning. Then re-arm accessibility - force-stop clears `enabled_accessibility_services` - and
  finish with `python scripts/tv.py remote-check` (must exit 0).
- Read the ID from the **Compartir pantalla / Share screen** tab, not the "Conexión" tab (that one
  is for connecting out).
- The password is the **one-time password** on that same tab. It is *not* per connection: it stays
  valid until you tap the refresh icon or the service restarts (reboot, *Detener servicio*).
  Android RustDesk has **no permanent password** - there is no such setting in `Ajustes`, and the
  config lives in `/data/data/com.carriez.flutter_hbb` which is unreadable without root. So: read the
  code off the TV screen and save it in the controlling RustDesk client. If the client connects
  without it, the TV shows a *¿Aceptas?* dialog instead.
- The pre-connection warning screen must be cleared once ("No mostrar de nuevo"): the accept button
  is bottom-right of the dialog.

## Tailscale (optional VPN, same 3 steps)

```bash
adb install -r ./apk/tailscale-android-universal-1.106.5.apk   # universal, minSdk 26
adb shell monkey -p com.tailscale.ipn -c android.intent.category.LAUNCHER 1
python scripts/tv.py screenshot                                # QR + device code on screen
```
Login is a **user action**: they scan the QR or type the device code under
`login.tailscale.com/admin/machines` -> *Add device*. Never type the code into chat, files or
commits - point at the TV screen.

Verify it really came up instead of trusting the toggle:

```bash
adb shell "ip -o addr show | grep -i tun"        # tun1 with a 100.x.y.z/32 address
adb shell "ping -c 2 puerta-pc"                  # MagicDNS resolves tailnet names
adb shell "ping -c 2 8.8.8.8"                    # plain internet still works
```

A yellow *Health warnings -> DNS unavailable* badge is **cosmetic** when those two pings succeed:
the app's DNS check fails but MagicDNS and system resolution work. Confirm with the pings before
touching anything. If the pings fail, fix DNS in the Tailscale admin console instead of the TV.
Ask the user to set a **permanent password** in RustDesk's Security settings, enable **Start
Service**, and store the 9-digit RustDesk ID in `config/devices.json`.

RustDesk (`com.carriez.flutter_hbb`) and Tailscale (`com.tailscale.ipn`) are in
`data/protected-packages.json`: no cleanup command may ever disable them.
