#!/usr/bin/env python3
"""Publish tested first-parent commits delivered to main, in order."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    """Run release tools with argument arrays and preserve failures."""
    return subprocess.check_output(list(args), text=True, **kwargs).strip()


def commits(before, after):
    """Reject rewritten history and enumerate integrations in chronological order."""
    if not before or set(before) == {"0"}:
        return [after]
    run("git", "merge-base", "--is-ancestor", before, after, cwd=ROOT)
    return run("git", "rev-list", "--reverse", "--first-parent", f"{before}..{after}", cwd=ROOT).splitlines()


def pending_commits(anchor, after, target):
    """Backfill skipped pushes while preventing old failures from downgrading newer releases."""
    revisions = commits(anchor, after)
    checkpoints = run("git", "ls-remote", "origin", f"refs/tags/{target}-v*", cwd=ROOT).splitlines()
    completed = {line.split()[0] for line in checkpoints}
    start = 0
    for index, revision in enumerate(revisions):
        if revision in completed:
            start = index + 1
    return revisions[start:]


def release_revision(revision, target):
    """Isolate each build and checkpoint its exact source only after successful publication."""
    with tempfile.TemporaryDirectory(prefix="release-") as temporary:
        checkout = Path(temporary) / "source"
        run("git", "worktree", "add", "--detach", str(checkout), revision, cwd=ROOT)
        try:
            if not (checkout / ".release.json").exists():
                print(f"Skipping {revision}: predates release automation", flush=True)
                return
            subprocess.run(["python3", "scripts/version.py"], cwd=checkout, check=True)
            version = (checkout / "VERSION").read_text().strip()
            tag = f"{target}-v{version}"
            existing = run("git", "ls-remote", "origin", f"refs/tags/{tag}", cwd=ROOT)
            if existing:
                if existing.split()[0] != revision:
                    raise ValueError(f"{tag} belongs to another commit; reconcile divergent main history")
                print(f"Already released {tag}", flush=True)
                return
            environment = dict(os.environ, RELEASE_VERSION=version, RELEASE_SHA=revision, RELEASE_TAG=tag, QUALITY_BASE=run("git", "rev-parse", revision + "^", cwd=ROOT))
            subprocess.run(["bash", "scripts/publish.sh"], cwd=checkout, env=environment, check=True)
        finally:
            run("git", "worktree", "remove", "--force", str(checkout), cwd=ROOT)


def main():
    """Report failed commits while allowing a later tested fix to reach users."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    if event.get("forced") or event.get("deleted"):
        raise ValueError("Release history cannot be force-pushed or deleted")
    after = os.environ["GITHUB_SHA"]
    anchor = json.loads((ROOT / ".release.json").read_text())["anchor"]
    target = os.environ["RELEASE_TARGET"]
    failures = []
    for revision in pending_commits(anchor, after, target):
        try:
            release_revision(revision, target)
        except subprocess.CalledProcessError:
            # A broken source revision cannot be repaired without changing its identity.
            # Keep it visibly failed, but let a later passing fix supersede it.
            failures.append(revision)
            print(f"::error::Publication failed for {revision}", flush=True)
    if failures:
        raise RuntimeError("Unpublished failed commits: " + ", ".join(failures))


if __name__ == "__main__":
    main()
