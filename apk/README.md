# `apk/` — sideload payloads (not committed)

APKs are git-ignored. This file documents what belongs here and which build matches which TV.

## Pick the APK that matches the TV's CPU ABI

`python scripts/tv.py doctor` prints `cpu abi`:

| TV reports | RustDesk | SmartTube |
| :--- | :--- | :--- |
| `arm64-v8a` / `aarch64` | `rustdesk-1.5.5-aarch64-signed.apk` | `SmartTube_stable_32.80_arm64-v8a.apk` |
| `armeabi-v7a` | `rustdesk-1.5.5-armv7-signed.apk` | `SmartTube_stable_32.80_armeabi-v7a.apk` |
| `x86_64` (emulators, rare boxes) | `rustdesk-1.5.5-x86_64-signed.apk` | `SmartTube_stable_32.80_x86.apk` |

Installing an APK built for the wrong ABI fails with `INSTALL_FAILED_NO_MATCHING_ABIS`.
Never fall back to sideloading a mismatched build — download the right one.

## Currently downloaded (2026-12-12)

| File | Package | Version | SHA-256 |
| :--- | :--- | :--- | :--- |
| `rustdesk-1.5.5-aarch64-signed.apk` | `com.carriez.flutter_hbb` | 1.5.5 (2073) | `44070174170B24618CB8539355173FA2E5BB158835A408A751AC52C58BAEA67F` |
| `rustdesk-1.5.5-armv7-signed.apk` | `com.carriez.flutter_hbb` | 1.5.5 (1073) | `8A59D476576EB7B5F5540AA4CCB33326AD520A297DFEFC975BB28F90648A1F38` |
| `rustdesk-1.5.5-x86_64-signed.apk` | `com.carriez.flutter_hbb` | 1.5.5 | `45D7A83502EF6DB51BB59F3E513B4ED074B88EC9FD6750A3B24C294D2FE8673B` |
| `SmartTube_stable_32.80_arm64-v8a.apk` | `org.smarttube.stable` | 32.80 (2470) | `C1E1DFDF51AEADF7DC90A27EE2E28BD885DAD6A4991D4B8084045A4E3A8F7AD4` |
| `SmartTube_stable_32.80_armeabi-v7a.apk` | `org.smarttube.stable` | 32.80 (2470) | `F90EEA37B474F848BA37E8BFC37DF5AB31517AA41E12D0D38E185E62378488B8` |
| `tailscale-android-universal-1.106.5.apk` | `com.tailscale.ipn` | 1.106.5 (minSdk 26) | `CE73D191002A293C4587C6AAF54574F321B37728B6CE491BCEE6BFAEB9F98DFE` |
| `xuper-nf-4.35.1.apk` | `com.android.mgstxNF` | 4.35.1 (43501) | `0B76F3891D858FA55B9AD6FFFEF4F47A4CDEEE910F036D6B3322287130B9B333` |

Sources (official release pages only):

- RustDesk: <https://github.com/rustdesk/rustdesk/releases> — signer `CN=zhou huabing, O=carriez`
- SmartTube: <https://github.com/yuliskov/SmartTube/releases> — signer `CN=Yurii L, O=SmartTube`
- Tailscale: <https://pkgs.tailscale.com/stable/> (universal APK) — signer `O=Google Inc.` (Play signing)
- IPTV: <http://aftv.news/1112481> household-specific. Pull it off the TV with `adb shell pm path <pkg>` + `adb pull`, keep it
  here as `xuper-nf-latest.apk`, and set the real package in `config/apps.json`.

Verify a download before installing:

```bash
Get-FileHash apk/*.apk -Algorithm SHA256      # PowerShell
sha256sum apk/*.apk                            # Linux / macOS
```

## Install

```bash
adb install -r ./apk/<file>.apk            # RustDesk / SmartTube, keeps existing data
python scripts/tv.py iptv-update --apk ./apk/iptv-latest.apk   # IPTV + relaunch
```
