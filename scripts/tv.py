#!/usr/bin/env python3
"""tv.py - zero-dependency ADB & RustDesk TV care toolkit.

Works on Windows, Linux and macOS with the Python 3 standard library only.
Every command is reversible: this tool never runs `pm uninstall` and never
touches a package listed in data/protected-packages.json.

Usage:
    python scripts/tv.py doctor
    python scripts/tv.py --dry-run --device gran-tv backup
    python scripts/tv.py --device gran-tv simplify --level safe
    python scripts/tv.py --device gran-tv restore --backup backups/enabled-packages-gran-tv-20261212-101500.txt
    python scripts/tv.py --device gran-tv iptv-update --apk ./apk/iptv-latest.apk
    python scripts/tv.py --device gran-tv launch youtube
    python scripts/tv.py --device gran-tv screenshot

--dry-run prints the exact adb command lines without executing them and never
connects to a device. Nothing is written to disk in dry-run mode.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
BACKUP_DIR = ROOT / "backups"
SCREENSHOT_DIR = ROOT / "screenshots"
APK_DIR = ROOT / "apk"

APPS_CONFIG = "apps"
DEVICES_CONFIG = "devices"

PROTECTED_FILE = DATA_DIR / "protected-packages.json"
BLOATWARE_TEMPLATE = "bloatware-{platform}.json"

ANIMATION_SETTINGS = (
    "window_animation_scale",
    "transition_animation_scale",
    "animator_duration_scale",
)

VALID_PLATFORMS = ("fireos", "androidtv")
LAUNCH_PACKAGE = "android.intent.category.LAUNCHER"


class TvError(Exception):
    """A user-facing failure that should end the command with exit code 1/2."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- utilities


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise TvError("missing file: {0}".format(path))
    except json.JSONDecodeError as exc:
        raise TvError("invalid JSON in {0}: {1}".format(path, exc))


def load_config(name):
    """Load config/<name>.json, falling back to <name>.example.json (read only)."""
    local = CONFIG_DIR / "{0}.json".format(name)
    example = CONFIG_DIR / "{0}.example.json".format(name)
    if local.exists():
        return read_json(local), local
    if example.exists():
        return read_json(example), example
    raise TvError(
        "no config found: expected {0} or {1}".format(local.name, example.name), code=2
    )


def resolve_device(requested):
    config, source = load_config(DEVICES_CONFIG)
    devices = config.get("devices") or {}
    if not devices:
        raise TvError("{0} contains no devices".format(source.name), code=2)
    name = requested or config.get("default_device") or next(iter(devices))
    if name not in devices:
        raise TvError(
            "unknown device '{0}'. Known: {1}".format(name, ", ".join(sorted(devices))),
            code=2,
        )
    device = devices[name] or {}
    return name, device, source


def platform_of(device):
    platform = str(device.get("platform") or "fireos").strip().lower()
    return platform if platform in VALID_PLATFORMS else "fireos"


def load_protected():
    data = read_json(PROTECTED_FILE)
    return {entry["package"] for entry in data.get("packages", []) if entry.get("package")}


def load_bloatware(platform, level):
    path = DATA_DIR / BLOATWARE_TEMPLATE.format(platform=platform)
    data = read_json(path)
    wanted = {"safe"} if level == "safe" else {"safe", "aggressive"}
    entries = []
    for entry in data.get("packages", []):
        if not entry.get("package") or entry.get("risk") not in wanted:
            continue
        entries.append(entry)
    return entries


def quote_arg(value):
    text = str(value)
    return '"{}"'.format(text) if (" " in text or "\t" in text) else text


def adb_binary():
    return shutil.which("adb")


def parse_devices(output):
    """Return {serial: state} from `adb devices` output."""
    result = {}
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            result[parts[0]] = parts[1]
    return result


def probe_devices():
    """Read-only `adb devices`. Returns {} when adb is missing or not running."""
    if not adb_binary():
        return {}
    try:
        completed = subprocess.run(
            ["adb", "devices"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    return parse_devices(completed.stdout or "")


# -------------------------------------------------------------------- runner


class Adb:
    """Builds and (unless dry-run) executes adb commands."""

    def __init__(self, dry_run=False, serial=None):
        self.dry_run = dry_run
        self.serial = serial

    def argv(self, *parts):
        command = ["adb"]
        if self.serial:
            command += ["-s", self.serial]
        command += [str(part) for part in parts]
        return command

    def echo(self, argv):
        prefix = "[dry-run] " if self.dry_run else "[run] "
        print(prefix + " ".join(quote_arg(part) for part in argv))

    def run(self, *parts, capture=False, timeout=180, allow_fail=False):
        argv = self.argv(*parts)
        self.echo(argv)
        if self.dry_run:
            return None
        if not adb_binary():
            raise TvError("adb was not found on PATH. Install Android platform-tools.")
        try:
            if capture:
                completed = subprocess.run(argv, capture_output=True, timeout=timeout)
            else:
                completed = subprocess.run(argv, timeout=timeout)
        except FileNotFoundError:
            raise TvError("adb was not found on PATH. Install Android platform-tools.")
        except subprocess.TimeoutExpired:
            raise TvError("adb timed out: {0}".format(" ".join(argv)))
        if completed.returncode != 0 and not allow_fail:
            detail = ""
            if capture and completed.stderr:
                detail = ": " + completed.stderr.decode("utf-8", "replace").strip()
            raise TvError("adb failed (exit {0}){1}".format(completed.returncode, detail))
        return completed

    def shell(self, *parts, **kwargs):
        return self.run("shell", *parts, **kwargs)

    def text(self, *parts):
        """Run a shell command and return stripped stdout ('' in dry-run)."""
        completed = self.shell(*parts, capture=True, allow_fail=True)
        if completed is None or not completed.stdout:
            return ""
        return completed.stdout.decode("utf-8", "replace").strip()

    def try_shell(self, *parts):
        """Run a shell command without raising; return (exit_code, combined_output)."""
        completed = self.shell(*parts, capture=True, allow_fail=True)
        if completed is None:
            return 0, ""
        output = (completed.stdout or b"") + (completed.stderr or b"")
        return completed.returncode, output.decode("utf-8", "replace").strip()


# ------------------------------------------------------------- shared steps


def detect_platform(adb, device, fallback=None):
    """Live platform detection; falls back to the configured platform."""
    configured = fallback or platform_of(device)
    if adb.dry_run:
        return configured
    manufacturer = adb.text("getprop", "ro.product.manufacturer").lower()
    fireos = adb.text("getprop", "ro.build.version.fireos")
    if fireos or manufacturer == "amazon":
        return "fireos"
    if manufacturer:
        return "androidtv"
    return configured


def enabled_packages(adb):
    """Return the set of enabled packages, or None when unknown (dry-run)."""
    output = adb.text("pm", "list", "packages", "-e")
    if not output:
        return None
    packages = set()
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("package:"):
            packages.add(line[len("package:"):].strip())
        elif line:
            packages.add(line)
    return packages


def resolve_app(app_name):
    config, source = load_config(APPS_CONFIG)
    apps = config.get("apps") or {}
    if app_name not in apps:
        raise TvError(
            "unknown app '{0}'. Known: {1}".format(app_name, ", ".join(sorted(apps))),
            code=2,
        )
    entry = apps[app_name] or {}
    entry["_source"] = str(source)
    return entry


def app_package(app_name, platform, allow_placeholder=False):
    entry = resolve_app(app_name)
    packages = entry.get("packages") or {}
    package = packages.get(platform) or packages.get("androidtv") or packages.get("fireos")
    if not package:
        raise TvError(
            "no package configured for '{0}' on {1} in {2}".format(
                app_name, platform, entry["_source"]
            ),
            code=2,
        )
    if package.startswith("com.example."):
        message = (
            "{0} is still the example placeholder ({1}). "
            "Create config/apps.json and set apps.{0}.packages.{2}.".format(
                app_name, package, platform
            )
        )
        if not allow_placeholder:
            raise TvError(message, code=2)
        print("warning       : {0}".format(message))
    return package


def ensure_backup(adb, device_name):
    """Export enabled packages; returns the backup path (or the planned one)."""
    path = BACKUP_DIR / "enabled-packages-{0}-{1}.txt".format(device_name, stamp())
    if adb.dry_run:
        print("backup target: {0}".format(path))
        adb.shell("pm", "list", "packages", "-e")
        print("[dry-run] would write {0}".format(path))
        return path
    packages = enabled_packages(adb)
    if packages is None:
        raise TvError("could not read the enabled package list from the device")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sorted(packages)) + "\n", encoding="utf-8")
    print("backup target: {0}".format(path))
    print("backup written: {0} packages".format(len(packages)))
    return path


def set_animations(adb, scale):
    for setting in ANIMATION_SETTINGS:
        adb.shell("settings", "put", "global", setting, str(scale))


# ---------------------------------------------------------------- commands


def cmd_doctor(args):
    device_name, device, source = resolve_device(args.device)
    binary = adb_binary()
    states = probe_devices()
    serial = args.serial or device_serial(device)
    connected = bool(serial and states.get(serial) == "device")

    print("device        : {0} ({1})".format(device_name, device.get("name", "unnamed")))
    print("config source : {0}".format(source))
    print("configured os : {0}".format(platform_of(device)))
    print("adb binary    : {0}".format(binary or "NOT FOUND on PATH"))
    print("adb devices   : {0}".format(
        ", ".join("{0}={1}".format(k, v) for k, v in sorted(states.items())) or "none"
    ))
    print("target serial : {0} ({1})".format(
        serial or "n/a", "connected" if connected else "not connected"
    ))

    if args.dry_run:
        adb = Adb(dry_run=True, serial=serial if connected else None)
        adb.text("getprop", "ro.product.manufacturer")
        adb.text("getprop", "ro.product.model")
        adb.text("getprop", "ro.product.cpu.abi")
        adb.text("getprop", "ro.build.version.release")
        adb.text("cat", "/proc/meminfo")
        adb.shell("df", "-h", "/data")
        print("live probe    : skipped (dry run)")
        return 0

    if not binary:
        print("result        : FAIL - install Android platform-tools (adb).")
        return 1
    if not connected:
        print("result        : WARN - no authorized device. Run: adb connect <ip>:5555")
        return 1

    adb = Adb(dry_run=False, serial=serial)
    manufacturer = adb.text("getprop", "ro.product.manufacturer")
    model = adb.text("getprop", "ro.product.model")
    abi = adb.text("getprop", "ro.product.cpu.abi")
    release = adb.text("getprop", "ro.build.version.release")
    fireos = adb.text("getprop", "ro.build.version.fireos")
    platform = detect_platform(adb, device)
    meminfo = adb.text("cat", "/proc/meminfo")
    total_kb = 0
    for line in meminfo.splitlines():
        if line.lower().startswith("memtotal:"):
            digits = line.split(":")[1].strip().split()
            if digits and digits[0].isdigit():
                total_kb = int(digits[0])
            break
    ram = "{0:.1f} GB".format(total_kb / 1024.0 / 1024.0) if total_kb else "unknown"
    storage = adb.text("df", "-h", "/data").splitlines()
    data_usage = storage[-1] if storage else "unknown"

    print("manufacturer  : {0}".format(manufacturer or "unknown"))
    print("model         : {0}".format(model or "unknown"))
    print("android ver.  : {0}".format(release or "unknown"))
    print("fire os prop  : {0}".format(fireos or "absent"))
    print("platform      : {0}".format(platform))
    print("cpu abi       : {0}".format(abi or "unknown"))
    print("ram total     : {0}".format(ram))
    print("data (/data)  : {0}".format(" ".join(data_usage.split())))
    print("result        : OK")
    return 0


def cmd_backup(args):
    device_name, device, _ = resolve_device(args.device)
    serial = args.serial or device_serial(device)
    adb = Adb(dry_run=args.dry_run, serial=serial_for(serial))
    ensure_backup(adb, device_name)
    return 0


def cmd_simplify(args):
    device_name, device, _ = resolve_device(args.device)
    serial = args.serial or device_serial(device)
    adb = Adb(dry_run=args.dry_run, serial=serial_for(serial))
    platform = detect_platform(adb, device)
    protected = load_protected()
    candidates = load_bloatware(platform, args.level)

    print("platform      : {0}".format(platform))
    print("level         : {0}".format(args.level))
    print("candidates    : {0} from data/{1}".format(
        len(candidates), BLOATWARE_TEMPLATE.format(platform=platform)
    ))

    ensure_backup(adb, device_name)

    print("animations    : set all three scales to 0")
    set_animations(adb, 0)

    skipped_protected = 0
    kept = []
    for entry in candidates:
        if entry["package"] in protected:
            skipped_protected += 1
            print("protected     : skipped {0}".format(entry["package"]))
            continue
        kept.append(entry)

    installed = enabled_packages(adb)
    if installed is None:
        print("[dry-run] could not read installed packages; assuming all candidates exist")
        targets = kept
    else:
        targets = [entry for entry in kept if entry["package"] in installed]
        missing = len(kept) - len(targets)
        if missing:
            print("installed     : {0} candidate(s) not installed on this device".format(missing))

    disabled = 0
    refused_by_os = []
    failed = []
    for entry in targets:
        print("  - {0} [{1}] {2}".format(entry["package"], entry["category"], entry["name"]))
        code, output = adb.try_shell(
            "pm", "disable-user", "--user", "0", entry["package"]
        )
        if code == 0:
            disabled += 1
            continue
        reason = "unknown error"
        if "protected package" in output:
            reason = "refused by Fire OS (protected package)"
        elif "Unknown package" in output:
            reason = "not installed"
        elif output:
            reason = output.splitlines()[0][:120]
        if "refused by Fire OS" in reason or "not installed" in reason:
            refused_by_os.append(entry["package"])
            print("  ! skipped: {0}".format(reason))
        else:
            failed.append((entry["package"], reason))
            print("  ! failed : {0}".format(reason))

    print("disabled      : {0} package(s)".format(disabled))
    if refused_by_os:
        print("os-protected  : {0} refused by the device ({1})".format(
            len(refused_by_os), ", ".join(refused_by_os)))
    if failed:
        print("failed        : {0}".format(
            ", ".join("{0} ({1})".format(pkg, why) for pkg, why in failed)))
    if skipped_protected:
        print("protected     : {0} candidate(s) refused".format(skipped_protected))
    print("result        : {0}".format("OK" if not failed else "PARTIAL"))
    return 0 if not failed else 1


def cmd_restore(args):
    device_name, device, _ = resolve_device(args.device)
    serial = args.serial or device_serial(device)
    adb = Adb(dry_run=args.dry_run, serial=serial_for(serial))

    path = Path(args.backup)
    if not path.is_absolute() and not path.exists():
        path = ROOT / path
    if not path.exists():
        if not args.dry_run:
            raise TvError("backup file not found: {0}".format(args.backup), code=2)
        print("[dry-run] backup file not found: {0}".format(args.backup))
        packages = []
    else:
        packages = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("package:"):
                line = line[len("package:"):].strip()
            packages.append(line)

    protected = load_protected()
    refused = [pkg for pkg in packages if pkg in protected]
    if refused:
        print("protected     : skipping {0}".format(", ".join(refused)))
    targets = [pkg for pkg in packages if pkg not in protected]

    print("backup        : {0} ({1} package(s))".format(path, len(packages)))
    restored = 0
    failed = []
    for package in targets:
        code, output = adb.try_shell("pm", "enable", package)
        if code == 0:
            restored += 1
        else:
            reason = output.splitlines()[0][:120] if output else "unknown error"
            failed.append((package, reason))
            print("  ! failed: {0} ({1})".format(package, reason))
    print("restored      : {0} package(s)".format(restored))
    if failed:
        print("failed        : {0}".format(
            ", ".join("{0} ({1})".format(pkg, why) for pkg, why in failed)))

    print("animations    : set all three scales to 1")
    set_animations(adb, 1)
    print("result        : {0}".format("OK" if not failed else "PARTIAL"))
    return 0 if not failed else 1


def cmd_iptv_update(args):
    device_name, device, _ = resolve_device(args.device)
    serial = args.serial or device_serial(device)
    adb = Adb(dry_run=args.dry_run, serial=serial_for(serial))
    platform = detect_platform(adb, device)
    package = app_package("iptv", platform, allow_placeholder=args.dry_run)

    source = args.apk
    is_url = source.lower().startswith(("http://", "https://"))
    if is_url:
        filename = source.split("?")[0].rstrip("/").split("/")[-1] or "iptv-latest.apk"
        if not filename.lower().endswith(".apk"):
            filename = "iptv-latest.apk"
        apk_path = APK_DIR / filename
        print("download      : {0} -> {1}".format(source, apk_path))
        if args.dry_run:
            print("[dry-run] would download with urllib and save to {0}".format(apk_path))
        else:
            APK_DIR.mkdir(parents=True, exist_ok=True)
            try:
                with urllib.request.urlopen(source, timeout=120) as response:
                    data = response.read()
            except OSError as exc:
                raise TvError("download failed: {0}".format(exc))
            apk_path.write_bytes(data)
            print("downloaded    : {0} bytes".format(len(data)))
    else:
        apk_path = Path(source)
        if not apk_path.is_absolute():
            apk_path = Path.cwd() / apk_path if apk_path.exists() else ROOT / apk_path
        print("apk           : {0}".format(apk_path))
        if not apk_path.exists() and not args.dry_run:
            raise TvError("apk not found: {0}".format(source), code=2)

    adb.run("install", "-r", "-d", str(apk_path), timeout=600)
    adb.shell("am", "force-stop", package)
    adb.shell("monkey", "-p", package, "-c", LAUNCH_PACKAGE, "1")
    print("package       : {0}".format(package))
    print("result        : OK")
    return 0


def cmd_launch(args):
    device_name, device, _ = resolve_device(args.device)
    serial = args.serial or device_serial(device)
    adb = Adb(dry_run=args.dry_run, serial=serial_for(serial))
    platform = detect_platform(adb, device)
    package = app_package(args.app, platform, allow_placeholder=args.dry_run)
    print("app           : {0} -> {1} ({2})".format(args.app, package, platform))
    adb.shell("am", "force-stop", package)
    adb.shell("monkey", "-p", package, "-c", LAUNCH_PACKAGE, "1")
    print("result        : OK")
    return 0


def cmd_screenshot(args):
    device_name, device, _ = resolve_device(args.device)
    serial = args.serial or device_serial(device)
    adb = Adb(dry_run=args.dry_run, serial=serial_for(serial))
    path = SCREENSHOT_DIR / "tv-{0}-{1}.png".format(device_name, stamp())
    print("screenshot    : {0}".format(path))
    if args.dry_run:
        adb.run("exec-out", "screencap", "-p", capture=True)
        print("[dry-run] would write PNG bytes to {0}".format(path))
        return 0
    completed = adb.run("exec-out", "screencap", "-p", capture=True, allow_fail=True)
    data = completed.stdout if completed else b""
    if not data:
        raise TvError("screencap returned no data (is the screen on?)")
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print("saved         : {0} ({1} bytes)".format(path, len(data)))
    print("result        : OK")
    return 0


REMOTE_PACKAGES = (
    ("rustdesk", "com.carriez.flutter_hbb"),
    ("tailscale", "com.tailscale.ipn"),
)


def installed_set(adb):
    packages = set()
    for line in adb.text("pm", "list", "packages").splitlines():
        line = line.strip()
        if line.startswith("package:"):
            packages.add(line[len("package:"):])
    return packages


def package_version(adb, package):
    for line in adb.text("dumpsys", "package", package).splitlines():
        line = line.strip()
        if line.startswith("versionName="):
            return line.split("=", 1)[1].strip()
    return ""


def appops_value(adb, package, operation):
    """Return the mode appops reports for one operation ('' when unset)."""
    _, output = adb.try_shell("appops", "get", package, operation)
    for line in output.splitlines():
        line = line.strip()
        if line.startswith(operation + ":"):
            return line.split(":", 1)[1].strip().split(";")[0].strip()
    return ""


def cmd_remote_check(args):
    """Verify that unattended remote access survives reboots and debloat runs."""
    device_name, device, _ = resolve_device(args.device)
    serial = args.serial or device_serial(device)
    adb = Adb(dry_run=args.dry_run, serial=serial_for(serial))
    print("device        : {0}".format(device_name))

    if args.dry_run:
        for _, package in REMOTE_PACKAGES:
            adb.shell("dumpsys", "package", package)
        adb.shell("pm", "list", "packages")
        adb.shell("appops", "get", REMOTE_PACKAGES[0][1], "PROJECT_MEDIA")
        adb.shell("dumpsys", "media_projection")
        adb.shell("settings", "get", "secure", "enabled_accessibility_services")
        adb.shell("settings", "get", "secure", "accessibility_enabled")
        adb.shell("settings", "get", "system", "screen_off_timeout")
        adb.shell("settings", "get", "secure", "sleep_timeout")
        adb.shell("cmd", "deviceidle", "whitelist")
        adb.shell("settings", "get", "global", "window_animation_scale")
        print("result        : DRY-RUN (read-only checks, nothing changed)")
        return 0

    installed = installed_set(adb)
    problems = []
    warnings = []

    for label, package in REMOTE_PACKAGES:
        if package in installed:
            print("{0:<13} : installed {1}".format(
                label, package_version(adb, package) or "(version unknown)"))
        else:
            print("{0:<13} : NOT INSTALLED".format(label))
            problems.append("{0} not installed".format(label))

    rustdesk = REMOTE_PACKAGES[0][1]
    capture = appops_value(adb, rustdesk, "PROJECT_MEDIA")
    if capture == "allow":
        print("capture grant : PROJECT_MEDIA allow")
    else:
        print("capture grant : PROJECT_MEDIA {0} (expected allow)".format(
            capture or "unset"))
        problems.append("screen capture not pre-granted")

    # A grant is not a running service: force-stopping the app leaves the
    # permission in place while the capture session is gone.
    projection = adb.text("dumpsys", "media_projection")
    if rustdesk in projection:
        print("capture live  : session open")
    else:
        print("capture live  : NOT RUNNING (open RustDesk and tap Iniciar Servicio)")
        problems.append("capture service stopped")

    accessibility = adb.text("settings", "get", "secure", "enabled_accessibility_services")
    accessibility_on = adb.text("settings", "get", "secure", "accessibility_enabled")
    if rustdesk + "/" in accessibility and accessibility_on == "1":
        print("accessibility : enabled ({0})".format(rustdesk))
    else:
        print("accessibility : missing {0} (input will not work)".format(rustdesk))
        problems.append("accessibility service disabled")

    screen = adb.text("settings", "get", "system", "screen_off_timeout")
    sleep_timeout = adb.text("settings", "get", "secure", "sleep_timeout")
    keep_awake = screen.isdigit() and int(screen) >= 1800000
    print("screen awake  : screen_off_timeout={0} sleep_timeout={1}".format(
        screen or "?", sleep_timeout or "?"))
    if not keep_awake:
        warnings.append("screen turns off early; the remote view goes black")

    _, whitelist = adb.try_shell("cmd", "deviceidle", "whitelist")
    exempt = [label for label, package in REMOTE_PACKAGES if package in whitelist]
    print("doze exempt   : {0}".format(", ".join(exempt) or "none"))
    if len(exempt) != len(REMOTE_PACKAGES):
        problems.append("apps not exempt from Doze (can be killed in standby)")

    scale = adb.text("settings", "get", "global", "window_animation_scale")
    print("animations    : window_animation_scale={0}".format(scale or "?"))

    protected = load_protected()
    unprotected = [p for _, p in REMOTE_PACKAGES if p not in protected]
    if unprotected:
        warnings.append("not in data/protected-packages.json: " + ", ".join(unprotected))

    for warning in warnings:
        print("warning       : {0}".format(warning))
    if problems:
        print("problems      : {0}".format("; ".join(problems)))
        print("result        : NEEDS ATTENTION")
        return 1
    print("problems      : none")
    print("result        : OK")
    return 0


def device_serial(device):
    host = device.get("ip") or device.get("host")
    port = device.get("adb_port") or 5555
    if host:
        return "{0}:{1}".format(host, port)
    return device.get("serial")


def serial_for(serial):
    """Only target a device that is actually attached; never connect."""
    if not serial:
        return None
    if probe_devices().get(serial) == "device":
        return serial
    return None


# ---------------------------------------------------------------- argparse


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--device",
        metavar="NAME",
        default=argparse.SUPPRESS,
        help="device key from config/devices.json (default: default_device)",
    )
    common.add_argument(
        "--dry-run",
        action="store_true",
        default=argparse.SUPPRESS,
        help="print the exact adb commands without executing them",
    )
    common.add_argument(
        "--serial",
        metavar="SERIAL",
        default=argparse.SUPPRESS,
        help="explicit adb serial (ip:port). Never connects on its own.",
    )

    parser = argparse.ArgumentParser(
        prog="tv.py",
        description="ADB & RustDesk TV care toolkit (stdlib only, reversible by design).",
        parents=[common],
    )
    subparsers = parser.add_subparsers(dest="command", metavar="command")
    subparsers.required = True

    doctor = subparsers.add_parser(
        "doctor", parents=[common], help="check adb, connection, platform, abi, ram and /data"
    )
    doctor.set_defaults(func=cmd_doctor)

    backup = subparsers.add_parser(
        "backup", parents=[common], help="export enabled packages to backups/"
    )
    backup.set_defaults(func=cmd_backup)

    simplify = subparsers.add_parser(
        "simplify", parents=[common], help="disable animations and safe bloatware"
    )
    simplify.add_argument(
        "--level",
        choices=("safe", "aggressive"),
        default="safe",
        help="safe disables telemetry/ads only; aggressive adds store/OTA/apps",
    )
    simplify.set_defaults(func=cmd_simplify)

    restore = subparsers.add_parser(
        "restore", parents=[common], help="re-enable packages from a backup file"
    )
    restore.add_argument(
        "--backup", required=True, metavar="FILE", help="path to an enabled-packages backup"
    )
    restore.set_defaults(func=cmd_restore)

    iptv = subparsers.add_parser(
        "iptv-update", parents=[common], help="install an IPTV APK and relaunch it"
    )
    iptv.add_argument(
        "--apk", required=True, metavar="PATH_OR_URL", help="local apk path or http(s) URL"
    )
    iptv.set_defaults(func=cmd_iptv_update)

    launch = subparsers.add_parser(
        "launch", parents=[common], help="launch youtube, netflix or iptv"
    )
    launch.add_argument("app", choices=("youtube", "netflix", "iptv"))
    launch.set_defaults(func=cmd_launch)

    screenshot = subparsers.add_parser(
        "screenshot", parents=[common], help="capture the framebuffer to screenshots/"
    )
    screenshot.set_defaults(func=cmd_screenshot)

    remote = subparsers.add_parser(
        "remote-check",
        parents=[common],
        help="verify RustDesk/Tailscale stay reachable (capture grant, accessibility, Doze)",
    )
    remote.set_defaults(func=cmd_remote_check)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "dry_run"):
        args.dry_run = False
    if not hasattr(args, "device"):
        args.device = None
    if not hasattr(args, "serial"):
        args.serial = None
    try:
        return args.func(args)
    except TvError as exc:
        sys.stderr.write("error: {0}\n".format(exc))
        return exc.code
    except KeyboardInterrupt:
        sys.stderr.write("interrupted\n")
        return 130


if __name__ == "__main__":
    sys.exit(main())
