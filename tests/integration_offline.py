#!/usr/bin/env python3
"""integration_offline.py - exercise the REAL (non-dry-run) code paths offline.

scripts/tv.py talks to `adb` as a subprocess. This test swaps that subprocess for
a stateful fake, so backup, simplify, restore, iptv-update, launch and screenshot
all run end to end without a TV, without a connection and without a real APK.

Everything happens inside a throwaway copy of the repository, so the working tree
(and any personal config/*.json) is never touched.

Usage:
    python tests/integration_offline.py [--keep] [--verbose]
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERIAL = "192.168.1.50:5555"

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

GETPROP = {
    "ro.product.manufacturer": "Amazon",
    "ro.product.model": "AFTMM",
    "ro.product.cpu.abi": "arm64-v8a",
    "ro.build.version.release": "9",
    "ro.build.version.fireos": "7.6.8.5",
}

DEVICE = {
    "default_device": "gran-tv",
    "devices": {
        "gran-tv": {
            "name": "Test Fire TV",
            "platform": "fireos",
            "ip": "192.168.1.50",
            "adb_port": 5555,
            "rustdesk_id": "",
        }
    },
}

APPS = {
    "apps": {
        "youtube": {
            "label": "YouTube",
            "packages": {
                "fireos": "com.amazon.firetv.youtube",
                "androidtv": "com.google.android.youtube.tv",
            },
        },
        "netflix": {
            "label": "Netflix",
            "packages": {"fireos": "com.netflix.ninja", "androidtv": "com.netflix.ninja"},
        },
        "iptv": {
            "label": "Live TV / IPTV",
            "packages": {
                "fireos": "com.carriez.flutter_hbb",
                "androidtv": "com.carriez.flutter_hbb",
            },
        },
    }
}

INSTALLED = {
    "com.amazon.device.metrics",
    "com.amazon.device.logmanager",
    "com.amazon.recess",
    "com.amazon.hedwig",
    "com.amazon.firetv.youtube",
    "com.netflix.ninja",
    "com.carriez.flutter_hbb",
    "com.tailscale.ipn",
    "com.amazon.tv.launcher",
    "com.amazon.tv.settings",
}

# Device state the remote-access checks read back.
REMOTE_SETTINGS = {
    "enabled_accessibility_services":
        "com.carriez.flutter_hbb/com.carriez.flutter_hbb.InputService",
    "accessibility_enabled": "1",
    "screen_off_timeout": "2147483647",
    "sleep_timeout": "0",
}

REMOTE_VERSIONS = {
    "com.carriez.flutter_hbb": "1.5.5",
    "com.tailscale.ipn": "1.106.5",
}


class FakeAdb:
    """Stateful stand-in for the adb binary."""

    def __init__(self, verbose=False):
        self.enabled = set(INSTALLED)
        self.disabled = set()
        self.calls = []
        self.settings = dict(REMOTE_SETTINGS)
        self.appops = {"PROJECT_MEDIA": "allow"}
        self.doze_whitelist = {"com.carriez.flutter_hbb", "com.tailscale.ipn"}
        self.projection = True
        self.verbose = verbose

    # -- callable alias so it can be dropped in for subprocess.run ------------
    def __call__(self, argv, **kwargs):
        return self.run(argv, **kwargs)

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        capture = bool(kwargs.get("capture_output") or kwargs.get("capture"))
        want_text = bool(kwargs.get("text"))
        parts = list(argv)[1:]
        if parts[:1] == ["-s"]:
            parts = parts[2:]
        if self.verbose:
            print("    adb " + " ".join(parts))

        def ok(text=""):
            if not capture:
                return FakeResult(0)
            return FakeResult(0, text if want_text else text.encode("utf-8"))

        if parts == ["devices"]:
            return ok("List of devices attached\n{0}\tdevice\n".format(SERIAL))
        if parts[0] == "install":
            return ok("Performing Streamed Install\nSuccess\n")
        if parts[0] == "exec-out":
            return FakeResult(0, PNG)
        if parts[0] != "shell":
            return ok()

        command, rest = parts[1], parts[2:]
        if command == "getprop":
            return ok(GETPROP.get(rest[0], "") + "\n")
        if command == "cat" and rest == ["/proc/meminfo"]:
            return ok("MemTotal:        2000000 kB\nMemFree:          500000 kB\n")
        if command == "df":
            return ok(
                "Filesystem      Size  Used Avail Use% Mounted on\n"
                "/dev/block/dm-0 5.3G  2.1G 3.2G  40% /data\n"
            )
        if command == "pm" and rest[:2] == ["list", "packages"]:
            pool = sorted(self.enabled) if "-e" in rest else sorted(self.enabled | self.disabled)
            return ok("".join("package:{0}\n".format(p) for p in pool))
        if command == "settings" and rest[:2] == ["put", "global"]:
            self.settings[rest[2]] = rest[3]
            return ok()
        if command == "settings" and rest[:1] == ["get"] and len(rest) >= 3:
            return ok(self.settings.get(rest[2], "null") + "\n")
        if command == "dumpsys" and rest[:1] == ["package"] and len(rest) >= 2:
            package = rest[1]
            return ok("Packages:\n  Package [{0}]\n    versionName={1}\n".format(
                package, REMOTE_VERSIONS.get(package, "0.0")))
        if command == "dumpsys" and rest[:1] == ["media_projection"]:
            if not self.projection:
                return ok("MEDIA PROJECTION MANAGER (dumpsys media_projection)\n")
            return ok("MEDIA PROJECTION MANAGER (dumpsys media_projection)\n"
                      "Media Projection: \n(com.carriez.flutter_hbb, uid=10027):"
                      " TYPE_SCREEN_CAPTURE\n")
        if command == "appops" and rest[:1] == ["get"] and len(rest) >= 3:
            return ok("{0}: {1}\n".format(rest[2], self.appops.get(rest[2], "default")))
        if command == "cmd" and rest[:2] == ["deviceidle", "whitelist"]:
            return ok("".join("user,{0},10000\n".format(p) for p in sorted(self.doze_whitelist)))
        if command == "pm" and rest[:1] == ["disable-user"]:
            package = rest[-1]
            if package == "com.amazon.device.metrics":
                return FakeResult(255, b"", b"java.lang.SecurityException: Cannot disable a protected package: " + package.encode())
            self.enabled.discard(package)
            self.disabled.add(package)
            return ok("Success\n")
        if command == "pm" and rest[:1] == ["enable"]:
            self.enabled.add(rest[-1])
            self.disabled.discard(rest[-1])
            return ok()
        return ok()


class FakeResult:
    def __init__(self, returncode=0, stdout=b"", stderr=b""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class Sandbox:
    """A disposable copy of the repo with a local config and a dummy APK."""

    def __init__(self):
        self.path = Path(tempfile.mkdtemp(prefix="tv-sandbox-")) / "repo"
        shutil.copytree(
            ROOT,
            self.path,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "*.apk"),
        )
        for folder in ("backups", "screenshots", "apk"):
            (self.path / folder).mkdir(exist_ok=True)
        for stale in (self.path / "backups").glob("*.txt"):
            stale.unlink()
        for stale in (self.path / "screenshots").glob("*.png"):
            stale.unlink()
        (self.path / "config" / "devices.json").write_text(
            json.dumps(DEVICE, indent=2), encoding="utf-8"
        )
        (self.path / "config" / "apps.json").write_text(
            json.dumps(APPS, indent=2), encoding="utf-8"
        )
        self.apk = self.path / "apk" / "dummy-iptv.apk"
        self.apk.write_bytes(b"PK\x03\x04 fake apk for offline tests")
        self.configs = (self.path / "config" / "devices.json",
                        self.path / "config" / "apps.json")

    def cleanup(self):
        shutil.rmtree(self.path.parent, ignore_errors=True)


class Suite:
    def __init__(self):
        self.total = 0
        self.failures = []

    def check(self, label, condition, detail=""):
        self.total += 1
        if condition:
            print("[ok]   {0}{1}".format(label, ": " + detail if detail else ""))
        else:
            self.failures.append(label)
            print("[FAIL] {0}{1}".format(label, ": " + detail if detail else ""))
        return condition


def load_tv(sandbox):
    sys.path.insert(0, str(sandbox.path / "scripts"))
    import tv  # noqa: WPS433 - imported after sys.path is prepared

    return tv


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", action="store_true", help="keep the sandbox for inspection")
    parser.add_argument("--verbose", action="store_true", help="print every fake adb call")
    args = parser.parse_args(argv)

    sandbox = Sandbox()
    suite = Suite()
    try:
        tv = load_tv(sandbox)
        fake = FakeAdb(verbose=args.verbose)
        tv.subprocess = types.SimpleNamespace(run=fake.run)
        tv.adb_binary = lambda: "adb"

        print("sandbox: {0}\n".format(sandbox.path))

        rc = tv.main(["doctor"])
        suite.check("doctor", rc == 0 and len(fake.calls) >= 8,
                    "exit {0}, {1} adb calls".format(rc, len(fake.calls)))

        rc = tv.main(["backup"])
        backups = sorted((sandbox.path / "backups").glob("enabled-packages-gran-tv-*.txt"))
        count = len(backups[-1].read_text(encoding="utf-8").split()) if backups else 0
        suite.check("backup", rc == 0 and count == len(INSTALLED),
                    "{0} packages exported".format(count))

        before = len(fake.calls)
        rc = tv.main(["simplify", "--level", "safe"])
        calls = fake.calls[before:]
        targets = [c[-1] for c in calls if "disable-user" in c]
        protected = tv.load_protected()
        safe = {e["package"] for e in tv.load_bloatware("fireos", "safe")}
        suite.check("simplify exit", rc == 0)
        suite.check("simplify skips protected", not (set(targets) & protected),
                    "{0} disabled, 0 protected".format(len(targets)))
        suite.check("simplify tolerates OS-protected",
                    "com.amazon.device.metrics" not in fake.disabled)
        suite.check("simplify respects level", set(targets) <= safe)
        suite.check("simplify sets animations",
                    all(fake.settings.get(name) == "0" for name in tv.ANIMATION_SETTINGS),
                    json.dumps(fake.settings))

        rc = tv.main(["restore", "--backup", str(backups[-1])])
        suite.check("restore exit", rc == 0)
        suite.check("restore resets animations",
                    all(fake.settings.get(name) == "1" for name in tv.ANIMATION_SETTINGS))
        suite.check("restore re-enables packages", len(fake.disabled) == 0,
                    "{0} still disabled".format(len(fake.disabled)))

        before = len(fake.calls)
        rc = tv.main(["iptv-update", "--apk", str(sandbox.apk)])
        calls = fake.calls[before:]
        install = [c for c in calls if "install" in c]
        suite.check("iptv-update exit", rc == 0)
        suite.check("iptv-update uses -r -d",
                    bool(install) and "-r" in install[0] and "-d" in install[0])
        suite.check("iptv-update relaunches",
                    any("force-stop" in c for c in calls) and any("monkey" in c for c in calls))

        before = len(fake.calls)
        rc = tv.main(["launch", "youtube"])
        calls = fake.calls[before:]
        monkey = [c for c in calls if "monkey" in c]
        suite.check("launch youtube", rc == 0 and bool(monkey)
                    and "com.amazon.firetv.youtube" in monkey[0])

        rc = tv.main(["screenshot"])
        shots = sorted((sandbox.path / "screenshots").glob("tv-gran-tv-*.png"))
        suite.check("screenshot", rc == 0 and bool(shots) and shots[-1].read_bytes() == PNG,
                    "{0} bytes".format(shots[-1].stat().st_size) if shots else "none")

        rc = tv.main(["remote-check"])
        suite.check("remote-check exit", rc == 0)
        suite.check("remote-check sees both apps", bool(fake.calls)
                    and any("dumpsys" in c for c in fake.calls)
                    and any("deviceidle" in c for c in fake.calls))

        fake.appops["PROJECT_MEDIA"] = "deny"
        fake.doze_whitelist.discard("com.tailscale.ipn")
        rc = tv.main(["remote-check"])
        suite.check("remote-check catches drift", rc == 1,
                    "exit {0} with capture denied and doze gap".format(rc))
        fake.appops["PROJECT_MEDIA"] = "allow"
        fake.doze_whitelist.add("com.tailscale.ipn")

        # Grant present but no live session: the 2026-12-12 outage.
        fake.projection = False
        rc = tv.main(["remote-check"])
        suite.check("remote-check catches stopped service", rc == 1,
                    "PROJECT_MEDIA allowed but service killed")
        fake.projection = True
        suite.check("remote-check is read-only",
                    "com.carriez.flutter_hbb" in fake.enabled
                    and fake.settings.get("screen_off_timeout") == "2147483647")

        targeted = [c for c in fake.calls if c[:2] == ["adb", "-s"]]
        listings = [c for c in fake.calls if c[1:] == ["devices"]]
        suite.check("serial targeted", len(targeted) + len(listings) == len(fake.calls),
                    "{0} targeted + {1} listings".format(len(targeted), len(listings)))

        forbidden = [c for c in fake.calls
                     if any(word in c for word in ("uninstall", "clear", "reboot"))]
        suite.check("no destructive calls", not forbidden,
                    ", ".join(" ".join(c) for c in forbidden))

        suite.check("config files untouched",
                    json.loads(sandbox.configs[0].read_text(encoding="utf-8")) == DEVICE
                    and json.loads(sandbox.configs[1].read_text(encoding="utf-8")) == APPS)
    finally:
        if args.keep:
            print("\nsandbox kept: {0}".format(sandbox.path))
        else:
            sandbox.cleanup()

    print("\n{0} checks, {1} failures".format(suite.total, len(suite.failures)))
    if suite.failures:
        print("RESULT: FAILED -> " + ", ".join(suite.failures))
        return 1
    print("RESULT: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
