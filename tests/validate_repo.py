#!/usr/bin/env python3
"""validate_repo.py - repository and CLI validation suite.

Runs fully offline: no adb connection, no live TV, no network access.
Every CLI invocation is a --dry-run, and the suite asserts that dry-run leaves
the working tree untouched.

Usage:
    python tests/validate_repo.py

Exit codes: 0 = all checks passed, 1 = at least one check failed.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CONFIG_DIR = ROOT / "config"
SKILLS_DIR = ROOT / ".opencode" / "skills"
COMMANDS_DIR = ROOT / ".opencode" / "commands"
TV = ROOT / "scripts" / "tv.py"

BLOATWARE_SCHEMA_KEYS = ("package", "name", "category", "risk", "description")
VALID_RISKS = ("safe", "aggressive")
VALID_PLATFORMS = ("fireos", "androidtv")

CLI_MATRIX = (
    ("doctor", ["doctor"]),
    ("backup", ["backup"]),
    ("simplify --level safe", ["simplify", "--level", "safe"]),
    ("iptv-update --apk ./apk/test.apk", ["iptv-update", "--apk", "./apk/test.apk"]),
    ("launch youtube", ["launch", "youtube"]),
    ("screenshot", ["screenshot"]),
    ("restore --backup <file>", ["restore", "--backup", "backups/enabled-packages-example.txt"]),
    ("remote-check", ["remote-check"]),
)


class CheckError(Exception):
    """Raised when an individual check fails."""


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def repo_json_files():
    skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv"}
    return sorted(
        path
        for path in ROOT.rglob("*.json")
        if not skip_dirs.intersection(path.relative_to(ROOT).parts)
    )


def platform_packages(entries):
    return {entry["package"] for entry in entries if entry.get("package")}


# ------------------------------------------------------------------- checks


def check_json():
    files = repo_json_files()
    if not files:
        raise CheckError("no JSON files found")
    for path in files:
        try:
            load_json(path)
        except json.JSONDecodeError as exc:
            raise CheckError("{0}: {1}".format(path.relative_to(ROOT), exc))
    return "{0} files parse".format(len(files))


def check_no_overlap():
    protected_data = load_json(DATA_DIR / "protected-packages.json")
    protected = platform_packages(protected_data.get("packages", []))
    if not protected:
        raise CheckError("protected-packages.json lists no packages")

    bloatware_files = sorted(DATA_DIR.glob("bloatware-*.json"))
    if len(bloatware_files) < 2:
        raise CheckError("expected bloatware-fireos.json and bloatware-androidtv.json")

    overlaps = {}
    total = 0
    for path in bloatware_files:
        entries = load_json(path).get("packages", [])
        total += len(entries)
        clash = platform_packages(entries) & protected
        if clash:
            overlaps[path.name] = sorted(clash)
    if overlaps:
        detail = "; ".join("{0}: {1}".format(k, ", ".join(v)) for k, v in overlaps.items())
        raise CheckError("protected package also listed as bloatware -> " + detail)
    return "{0} protected, {1} bloatware entries, 0 overlap".format(len(protected), total)


def check_bloatware_schema():
    problems = []
    for path in sorted(DATA_DIR.glob("bloatware-*.json")):
        data = load_json(path)
        platform = data.get("platform")
        expected = path.stem.replace("bloatware-", "")
        if platform not in VALID_PLATFORMS:
            problems.append("{0}: invalid platform {1!r}".format(path.name, platform))
        elif platform != expected:
            problems.append("{0}: platform {1!r} != filename".format(path.name, platform))
        entries = data.get("packages", [])
        if not entries:
            problems.append("{0}: no packages".format(path.name))
        seen = set()
        for index, entry in enumerate(entries):
            label = "{0}[{1}]".format(path.name, index)
            for key in BLOATWARE_SCHEMA_KEYS:
                if not entry.get(key):
                    problems.append("{0}: missing {1}".format(label, key))
            if entry.get("risk") not in VALID_RISKS:
                problems.append("{0}: risk {1!r} not in {2}".format(
                    label, entry.get("risk"), "/".join(VALID_RISKS)))
            package = entry.get("package")
            if package and package.startswith("com.example."):
                problems.append("{0}: placeholder package {1}".format(label, package))
            if package in seen:
                problems.append("{0}: duplicate package {1}".format(label, package))
            seen.add(package)
    if problems:
        raise CheckError("; ".join(problems))
    return "all entries have package/name/category/risk/description"


def check_protected_core():
    protected = platform_packages(load_json(DATA_DIR / "protected-packages.json").get("packages", []))
    required = {
        "com.carriez.flutter_hbb": "RustDesk",
        "com.tailscale.ipn": "Tailscale",
        "com.amazon.tv.launcher": "Fire TV launcher",
        "com.google.android.tvlauncher": "Android TV launcher",
        "com.google.android.gms": "Play Services",
    }
    missing = [label for package, label in required.items() if package not in protected]
    if missing:
        raise CheckError("missing critical packages: " + ", ".join(missing))
    return "{0} protected packages include RustDesk, Tailscale, launchers, Play Services".format(
        len(protected)
    )


def parse_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise CheckError("does not start with a --- frontmatter block")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise CheckError("frontmatter block is never closed with ---")
    fields = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise CheckError("frontmatter line is not key: value -> {0!r}".format(line))
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip("\"'")
    return fields, end


def check_skills():
    if not SKILLS_DIR.is_dir():
        raise CheckError("missing {0}".format(SKILLS_DIR.relative_to(ROOT)))
    skills = sorted(SKILLS_DIR.glob("*/SKILL.md"))
    if not skills:
        raise CheckError("no .opencode/skills/*/SKILL.md found")
    expected = {"tv-remote-setup", "tv-simplify-debloat", "tv-iptv-rescue", "tv-quick-assist"}
    found = set()
    problems = []
    for path in skills:
        text = path.read_text(encoding="utf-8")
        try:
            fields, end = parse_frontmatter(text)
        except CheckError as exc:
            problems.append("{0}: {1}".format(path.parent.name, exc))
            continue
        name = fields.get("name", "")
        description = fields.get("description", "")
        if not name:
            problems.append("{0}: frontmatter has no name".format(path.parent.name))
        if not description:
            problems.append("{0}: frontmatter has no description".format(path.parent.name))
        if len(description) > 1024:
            problems.append("{0}: description longer than 1024 chars".format(path.parent.name))
        if name and name != path.parent.name:
            problems.append("{0}: name {1!r} != directory".format(path.parent.name, name))
        if len(text.splitlines()) <= end + 2:
            problems.append("{0}: has no body after frontmatter".format(path.parent.name))
        if name:
            found.add(name)
    missing = expected - found
    if missing:
        problems.append("missing skills: " + ", ".join(sorted(missing)))
    if problems:
        raise CheckError("; ".join(problems))
    return "{0} skills with valid frontmatter".format(len(skills))


def check_commands():
    if not COMMANDS_DIR.is_dir():
        raise CheckError("missing {0}".format(COMMANDS_DIR.relative_to(ROOT)))
    expected = {"tv-status.md", "tv-rescue-iptv.md", "tv-clean.md"}
    existing = {path.name for path in COMMANDS_DIR.glob("*.md")}
    missing = expected - existing
    if missing:
        raise CheckError("missing commands: " + ", ".join(sorted(missing)))
    problems = []
    for name in sorted(expected):
        text = (COMMANDS_DIR / name).read_text(encoding="utf-8")
        try:
            fields, _ = parse_frontmatter(text)
        except CheckError as exc:
            problems.append("{0}: {1}".format(name, exc))
            continue
        if not fields.get("description"):
            problems.append("{0}: no description".format(name))
        if "scripts/tv.py" not in text:
            problems.append("{0}: does not reference scripts/tv.py".format(name))
    if problems:
        raise CheckError("; ".join(problems))
    return "{0} slash commands".format(len(expected))


def check_agents_md():
    path = ROOT / "AGENTS.md"
    if not path.exists():
        raise CheckError("missing AGENTS.md")
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) >= 55:
        raise CheckError("AGENTS.md is {0} lines, must stay under 55".format(len(lines)))
    text = "\n".join(lines)
    for token in ("scripts/tv.py", "MUST", "NEVER", ".opencode/skills/"):
        if token not in text:
            raise CheckError("AGENTS.md does not mention {0}".format(token))
    return "{0} lines".format(len(lines))


def check_saferails():
    path = ROOT / "SAFERAILS.md"
    if not path.exists():
        raise CheckError("missing SAFERAILS.md")
    text = path.read_text(encoding="utf-8")
    rails = [line for line in text.splitlines() if line.startswith("## S")]
    if len(rails) < 10:
        raise CheckError("SAFERAILS.md has {0} rails, expected at least 10".format(len(rails)))
    for heading in rails:
        name = heading.split(" - ", 1)[0][3:]
        window = text.split(heading, 1)[1][:2000]
        for field in ("**Rail.**", "**Enforced by.**"):
            if field not in window:
                raise CheckError("{0} is missing {1}".format(name, field))
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    if "SAFERAILS.md" not in agents:
        raise CheckError("AGENTS.md does not reference SAFERAILS.md")
    return "{0} rails, each with a rule and an enforcement".format(len(rails))


def check_config_examples():
    for name in ("devices", "apps"):
        example = CONFIG_DIR / "{0}.example.json".format(name)
        if not example.exists():
            raise CheckError("missing {0}".format(example.relative_to(ROOT)))
        data = load_json(example)
        if not isinstance(data, dict) or not data:
            raise CheckError("{0} is empty".format(example.name))
    apps = load_json(CONFIG_DIR / "apps.example.json").get("apps", {})
    missing = [app for app in ("youtube", "netflix", "iptv") if app not in apps]
    if missing:
        raise CheckError("apps.example.json missing: " + ", ".join(missing))
    return "devices + apps examples are valid"


def snapshot_artifacts():
    files = set()
    for folder in ("backups", "screenshots", "apk"):
        path = ROOT / folder
        if path.is_dir():
            files.update(str(p.relative_to(ROOT)) for p in path.rglob("*") if p.is_file())
    return files


def check_cli_dry_run():
    if not TV.exists():
        raise CheckError("missing scripts/tv.py")
    before = snapshot_artifacts()
    problems = []
    for label, argv in CLI_MATRIX:
        command = [sys.executable, str(TV), "--dry-run"] + argv
        completed = subprocess.run(
            command, cwd=str(ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=120,
        )
        printed = completed.stdout or ""
        if completed.returncode != 0:
            problems.append("{0}: exit {1} :: {2}".format(
                label, completed.returncode,
                (completed.stderr or printed).strip().splitlines()[-1:] or "no output",
            ))
        elif "[dry-run]" not in printed:
            problems.append("{0}: printed no [dry-run] command lines".format(label))
    after = snapshot_artifacts()
    created = after - before
    if created:
        problems.append("dry-run wrote files: " + ", ".join(sorted(created)))
    if problems:
        raise CheckError("; ".join(str(p) for p in problems))
    return "{0} subcommands exit 0, no files written".format(len(CLI_MATRIX))


def check_cli_offline():
    """A device name that does not exist must fail cleanly, not hang or connect."""
    command = [sys.executable, str(TV), "--dry-run", "--device", "no-such-tv", "doctor"]
    completed = subprocess.run(
        command, cwd=str(ROOT), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60,
    )
    if completed.returncode == 0:
        raise CheckError("unknown device should not succeed")
    combined = (completed.stdout or "") + (completed.stderr or "")
    if "unknown device" not in combined:
        raise CheckError("unknown device error message missing")
    if "adb connect" in combined:
        raise CheckError("must never try to connect to a device")
    return "unknown device rejected with a clear message"


CHECKS = (
    ("JSON files parse", check_json),
    ("protected/bloatware overlap", check_no_overlap),
    ("bloatware dataset schema", check_bloatware_schema),
    ("protected core packages", check_protected_core),
    ("skill frontmatter", check_skills),
    ("slash commands", check_commands),
    ("AGENTS.md size", check_agents_md),
    ("safety rails", check_saferails),
    ("config examples", check_config_examples),
    ("CLI dry-run matrix", check_cli_dry_run),
    ("CLI offline safety", check_cli_offline),
)


def main():
    print("Validating {0}\n".format(ROOT))
    failures = []
    for label, function in CHECKS:
        try:
            detail = function()
        except CheckError as exc:
            failures.append((label, str(exc)))
            print("[FAIL] {0}\n         {1}".format(label, exc))
        except subprocess.TimeoutExpired:
            failures.append((label, "timed out"))
            print("[FAIL] {0}: timed out".format(label))
        except Exception as exc:  # noqa: BLE001 - surface unexpected errors as failures
            failures.append((label, "{0}: {1}".format(type(exc).__name__, exc)))
            print("[FAIL] {0}: {1}: {2}".format(label, type(exc).__name__, exc))
        else:
            suffix = ": {0}".format(detail) if detail else ""
            print("[ok]   {0}{1}".format(label, suffix))

    total = len(CHECKS)
    passed = total - len(failures)
    print("\n{0}/{1} checks passed".format(passed, total))
    if failures:
        print("RESULT: FAILED")
        for label, reason in failures:
            print(" - {0}: {1}".format(label, reason))
        return 1
    print("RESULT: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
