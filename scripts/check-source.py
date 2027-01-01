#!/usr/bin/env python3
"""Check named-function documentation and require README/memory continuity for code changes."""
import argparse
import ast
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOTS = ("src", "Sources", "extension/src", "scripts", "Resources", "Tests", "tests", "test")
LANGUAGES = {".py", ".swift", ".ts", ".js", ".cjs"}
IGNORED_PARTS = {"node_modules", ".build", "dist", "dist-extension", "out", ".git", "__pycache__", ".vscode-test"}


def source_paths(root):
    """Inspect maintained source/test trees while excluding generated files and installed dependencies."""
    paths = set()
    available_roots = {entry.name for entry in root.iterdir()}
    for source_root in SOURCE_ROOTS:
        if source_root.split("/")[0] not in available_roots:
            continue
        folder = root / source_root
        if not folder.exists():
            continue
        for path in folder.rglob("*"):
            if path.is_file() and path.suffix in LANGUAGES and not IGNORED_PARTS.intersection(path.relative_to(root).parts):
                paths.add(path)
    for name in ("index.js", "extension.js"):
        path = root / name
        if path.exists():
            paths.add(path)
    return sorted(paths)


def has_preceding_comment(lines, index):
    """Allow native attributes between a function's contract comment and declaration."""
    index -= 1
    while index >= 0 and (not lines[index].strip() or lines[index].lstrip().startswith("@")):
        index -= 1
    if index < 0:
        return False
    previous = lines[index].strip()
    return previous.startswith(("//", "/*")) or previous.endswith("*/")


def function_issues(path, source):
    """Require a contract on every named declaration, including nested Python helpers."""
    if path.suffix == ".py":
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            return [f"{path}:{error.lineno}: invalid Python syntax"]
        return [f"{path}:{node.lineno}: missing function contract for {node.name}" for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not ast.get_docstring(node)]
    lines = source.splitlines()
    if path.suffix == ".swift":
        declaration = re.compile(r"\b(?:func\s+\w+\s*[<(]|init\s*[<(])")
    else:
        declaration = re.compile(r"\bfunction\s+\w+\s*[<(]|^\s*(?:public\s+|private\s+|protected\s+)?constructor\s*\(")
    issues = []
    for index, line in enumerate(lines):
        if line.lstrip().startswith(("//", "/*", "*")):
            continue
        if declaration.search(line) and not has_preceding_comment(lines, index):
            issues.append(f"{path}:{index + 1}: missing named-function contract")
    return issues


def continuity_issues(changed_paths):
    """Require both project documents alongside source changes without blocking version-only commits."""
    changed = set(changed_paths)
    code_changed = any(Path(name).suffix in LANGUAGES and not IGNORED_PARTS.intersection(Path(name).parts) for name in changed)
    if not code_changed:
        return []
    missing = {"README.md", "MEMORY.md"} - changed
    if missing:
        return ["Code changes must update README.md and MEMORY.md in the same commit; missing: " + ", ".join(sorted(missing))]
    return []


def changed_paths(root, base=None, staged=False):
    """Read the intended Git change without staging files or rewriting source history."""
    arguments = ["git", "-C", str(root), "diff", "--name-only", "--diff-filter=ACMR"]
    if staged:
        arguments.append("--cached")
    elif base:
        arguments.extend([base, "HEAD"])
    else:
        return []
    return subprocess.check_output(arguments, text=True).splitlines()


def inspect(root, changes=()):
    """Combine maintainability checks while retaining all actionable failures in one report."""
    issues = []
    for name in ("README.md", "MEMORY.md", "AGENTS.md", "DEPLOYMENT.md"):
        if not (root / name).is_file() or not (root / name).read_text().strip():
            issues.append(f"Missing or empty required document: {name}")
    for path in source_paths(root):
        issues.extend(function_issues(path.relative_to(root), path.read_text()))
    issues.extend(continuity_issues(changes))
    return issues


def main():
    """Fail the release/pre-commit gate on undocumented functions or stale document ownership."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--base")
    mode.add_argument("--staged", action="store_true")
    arguments = parser.parse_args()
    issues = inspect(ROOT, changed_paths(ROOT, arguments.base, arguments.staged))
    if issues:
        print("\n".join(issues), file=sys.stderr)
        raise SystemExit(1)
    print(f"Source contracts and project documentation passed for {ROOT.name}")


if __name__ == "__main__":
    main()
