#!/usr/bin/env python3
"""Derive reproducible patch versions from full Git history without release commits."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def git(*arguments):
    """Run Git without shell interpolation and fail on incomplete history."""
    return subprocess.check_output(["git", "-C", str(ROOT), *arguments], text=True).strip()


def release_version(config, pending=False):
    """Count first-parent commits after an immutable anchor; merges receive one patch."""
    if git("rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("Full history required; run git fetch --unshallow")
    git("merge-base", "--is-ancestor", config["anchor"], "HEAD")
    history = git("rev-list", "--first-parent", "HEAD").splitlines()
    if config["anchor"] not in history:
        raise ValueError("Version anchor must be on the first-parent history")
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", config["base"]):
        raise ValueError("Base version must be major.minor.patch without leading zeroes")
    major, minor, patch = map(int, config["base"].split("."))
    patch += history.index(config["anchor"])
    if pending:
        patch += 1
    # Chrome uses bounded integer version components; fail before an invalid release.
    if max(major, minor, patch) > 65535:
        raise ValueError("Version component exhausted; start a new major/minor epoch")
    return f"{major}.{minor}.{patch}", int(git("rev-list", "--count", "HEAD")) + int(pending)


def metadata_paths(config):
    """List only the version-bearing files owned by this repository."""
    return ["VERSION", *config["json"], *config["plists"]]


def stamp(config, version, build):
    """Synchronize package, lockfile, extension and native bundle identities."""
    updates = {ROOT / "VERSION": version + "\n"}
    for name in config["json"]:
        path = ROOT / name
        value = json.loads(path.read_text())
        value["version"] = version
        if name == "release.json":
            value["build"] = str(build)
        if "packages" in value and "" in value["packages"]:
            value["packages"][""]["version"] = version
        updates[path] = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    for name in config["plists"]:
        path = ROOT / name
        # Preserve plist formatting and unrelated metadata to keep diffs reviewable.
        content = path.read_text()
        for key, value in [("CFBundleShortVersionString", version), ("CFBundleVersion", str(build))]:
            content, count = re.subn(r"(<key>" + key + r"</key>\s*<string>)[^<]*(</string>)", lambda match: match[1] + value + match[2], content)
            if count != 1:
                raise ValueError(f"Expected exactly one {key} in {name}")
        plistlib.loads(content.encode())
        updates[path] = content
    # Validate every input before changing any tracked file.
    for path, content in updates.items():
        path.write_text(content)


def install():
    """Install the tracked hook without replacing an existing custom hook setup."""
    current = subprocess.run(["git", "-C", str(ROOT), "config", "--get", "core.hooksPath"], capture_output=True, text=True).stdout.strip()
    if current and current != ".githooks":
        raise ValueError(f"Existing hooksPath {current}; chain scripts/version.py --pending --stage from your hook")
    old_hook = Path(git("rev-parse", "--git-path", "hooks/pre-commit"))
    if not old_hook.is_absolute():
        old_hook = ROOT / old_hook
    if not current and old_hook.exists():
        raise ValueError("Existing pre-commit hook; chain scripts/version.py --pending --stage manually")
    git("config", "core.hooksPath", ".githooks")


def main():
    """Offer safe local commit stamping and deterministic CI artifact stamping."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pending", action="store_true")
    parser.add_argument("--stage", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--print", dest="print_only", action="store_true")
    args = parser.parse_args()
    if args.install:
        install()
        return
    config = json.loads((ROOT / ".release.json").read_text())
    version, build = release_version(config, args.pending)
    if not args.print_only:
        if args.stage:
            # Never accidentally stage someone's unrelated edits to a manifest.
            if subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "--", *metadata_paths(config)]).returncode:
                raise ValueError("Stage or stash version-file edits before committing")
        stamp(config, version, build)
        if args.stage:
            git("add", "--", *metadata_paths(config))
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as stream:
            stream.write(f"version={version}\nbuild={build}\n")
    print(version)


if __name__ == "__main__":
    main()
