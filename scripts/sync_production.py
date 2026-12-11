"""Refresh the showcase's production inventory from the private repository.

Run by .github/workflows/production-sync.yml once a day. It reads the private
repository (name and read-only token come from repository secrets, never from
this file), and when that repository's main branch has moved since the last
sync it rewrites three marked blocks: the README inventory, the latest snapshot
in docs/CODEBASE_MAP.md, and one CHANGELOG entry. It writes only counts that it
measures. It never copies titles, paths, names or text from the private
repository, because those are not reviewed for the public boundary. Nothing is
pushed here; the workflow opens a pull request for a person to review.

Exit codes: 0 with changed=false (nothing new), 0 with changed=true, 1 on error.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ".github/production-sync.json"
PACKAGE = "server/src/forge/"

# (key, README label or None, codebase-map label)
MEASURES = [
    ("tracked_files", "Tracked files", "Tracked files"),
    ("python_modules", "Python modules in the main application package", "Python modules in the main application package"),
    ("python_lines", "Python lines in the main application package", "Python lines in the main application package"),
    ("js_files", None, "JavaScript files"),
    ("ts_files", None, "TypeScript files"),
    ("html_files", None, "HTML files"),
    ("css_files", None, "CSS files"),
    ("test_files", "Test files (Python + browser specs)", "Test files (Python + browser specs)"),
    ("python_test_files", None, "Python test files"),
    ("python_test_lines", None, "Python test lines"),
    ("python_test_functions", "Python test functions", "Python test functions"),
]


def _git(args: list[str], cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def _line_count(path: Path) -> int:
    try:
        data = path.read_bytes()
    except OSError:
        return 0
    return data.count(b"\n")


def _is_python_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def _count_test_functions(path: Path) -> int:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # old escape sequences in test files warn; the count is unaffected
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, ValueError):
        # A file that does not parse has no countable tests; the count stays honest by skipping it.
        return 0
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test")
    )


def measure(clone: Path) -> dict[str, int]:
    """Count the tracked files of a checkout, the same way the hand snapshots did."""
    files = [line for line in _git(["ls-files"], clone).splitlines() if line]
    ext = lambda path: path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    package_py = [p for p in files if p.startswith(PACKAGE) and p.endswith(".py")]
    python_tests = [p for p in files if _is_python_test(p)]
    specs = [p for p in files if re.search(r"\.spec\.(ts|js)$", p)]
    return {
        "tracked_files": len(files),
        "python_modules": len(package_py),
        "python_lines": sum(_line_count(clone / p) for p in package_py),
        "js_files": sum(1 for p in files if ext(p) == "js"),
        "ts_files": sum(1 for p in files if ext(p) == "ts"),
        "html_files": sum(1 for p in files if ext(p) == "html"),
        "css_files": sum(1 for p in files if ext(p) == "css"),
        "test_files": len(python_tests) + len(specs),
        "python_test_files": len(python_tests),
        "python_test_lines": sum(_line_count(clone / p) for p in python_tests),
        "python_test_functions": sum(_count_test_functions(clone / p) for p in python_tests),
    }


def _n(value: int) -> str:
    return f"{value:,}"


def readme_block(inv: dict[str, int], as_of: str) -> str:
    rows = [
        ("Tracked files", inv["tracked_files"]),
        ("Python modules in the main application package", inv["python_modules"]),
        ("Python lines in the main application package", inv["python_lines"]),
        ("JavaScript / TypeScript files", inv["js_files"] + inv["ts_files"]),
        ("HTML / CSS files", inv["html_files"] + inv["css_files"]),
        ("Test files (Python + browser specs)", inv["test_files"]),
        ("Python test functions", inv["python_test_functions"]),
    ]
    lines = [
        f"Read-only inventory of the private repository's main branch as of {as_of}, refreshed by a daily check "
        "(the earlier snapshots are kept in the [codebase map](docs/CODEBASE_MAP.md)):",
        "",
        "| Measure | Count |",
        "|---|---:|",
        *[f"| {label} | {_n(value)} |" for label, value in rows],
    ]
    return "\n".join(lines)


def map_block(inv: dict[str, int], previous: dict[str, int], as_of: str, previous_as_of: str) -> str:
    lines = [
        "## Latest snapshot",
        "",
        f"As of {as_of}. Refreshed by the daily production check, read-only, with the same method as the dated "
        f"snapshots below. The last column is the previous refresh ({previous_as_of}).",
        "",
        f"| Measure | Count | {previous_as_of} |",
        "|---|---:|---:|",
        *[f"| {label} | {_n(inv[key])} | {_n(previous.get(key, 0))} |" for key, _, label in MEASURES],
    ]
    return "\n".join(lines)


def replace_block(text: str, name: str, body: str) -> str:
    start, end = f"<!-- production-sync:{name}:start -->", f"<!-- production-sync:{name}:end -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if len(pattern.findall(text)) != 1:
        raise ValueError(f"expected exactly one {name} block marked {start} ... {end}")
    return pattern.sub(lambda _: f"{start}\n{body}\n{end}", text)


def changelog_entry(as_of: str, previous_as_of: str, merged: int, inv: dict[str, int], previous: dict[str, int]) -> str:
    def delta(key: str) -> str:
        return f"{_n(previous.get(key, 0))} to {_n(inv[key])}"

    changes = "1 change" if merged == 1 else f"{merged} changes"
    return (
        f"## [Production sync] - {as_of}\n\n"
        "### Changed\n\n"
        f"- Inventory refreshed from the private repository ({changes} merged since {previous_as_of}): "
        f"tracked files {delta('tracked_files')}, Python lines {delta('python_lines')}, "
        f"Python test functions {delta('python_test_functions')}.\n"
    )


def add_changelog_entry(text: str, entry: str) -> str:
    match = re.search(r"^## ", text, re.M)
    if not match:
        raise ValueError("CHANGELOG.md has no release heading to insert before")
    return text[: match.start()] + entry + "\n" + text[match.start():]


def _gh_json(path: str) -> object:
    out = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def merged_since(repo: str, since: str) -> tuple[int, str]:
    """Count pull requests merged into main after `since` (an ISO time); return it with the latest merge time."""
    count, latest, page = 0, since, 1
    while page <= 10:
        pulls = _gh_json(f"repos/{repo}/pulls?state=closed&base=main&sort=updated&direction=desc&per_page=100&page={page}")
        if not pulls:
            break
        for pull in pulls:
            if pull.get("merged_at") and pull["merged_at"] > since:
                count += 1
                latest = max(latest, pull["merged_at"])
        if all(p["updated_at"] <= since for p in pulls):
            break
        page += 1
    return count, latest


def write_output(**values: str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{key}={value}" for key, value in values.items()]
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    for line in lines:
        print(line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--showcase", type=Path, default=ROOT, help="showcase checkout to update")
    parser.add_argument("--clone", type=Path, help="existing checkout of the private repository (else cloned)")
    args = parser.parse_args(argv)

    repo = os.environ.get("PRODUCTION_REPO", "").strip()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("PRODUCTION_REPO is not set to owner/name; nothing to do.", file=sys.stderr)
        return 1

    showcase = args.showcase.resolve()
    state_file = showcase / STATE_PATH
    state = json.loads(state_file.read_text(encoding="utf-8"))

    head = _gh_json(f"repos/{repo}/commits/main")
    head_sha, head_time = head["sha"], head["commit"]["committer"]["date"]
    if head_sha == state["production_main"]:
        print("Production main has not moved since the last sync; no pull request.")
        write_output(changed="false")
        return 0

    with tempfile.TemporaryDirectory() as scratch:
        clone = args.clone
        if clone is None:
            token = os.environ.get("GH_TOKEN", "")
            clone = Path(scratch) / "source"
            url = f"https://x-access-token:{token}@github.com/{repo}.git"
            subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--branch", "main", url, str(clone)],
                           check=True, capture_output=True)
        clone_head = _git(["rev-parse", "HEAD"], clone).strip()
        if clone_head != head_sha:
            print("The checkout is not at production main's head; refusing to measure a different tree.", file=sys.stderr)
            return 1
        inventory = measure(clone)

    as_of = head_time[:10]
    previous, previous_as_of = state["inventory"], state["as_of"]
    merged, latest_merge = merged_since(repo, state["merged_through"])

    readme = showcase / "README.md"
    readme.write_text(replace_block(readme.read_text(encoding="utf-8"), "readme", readme_block(inventory, as_of)), encoding="utf-8")
    codebase_map = showcase / "docs/CODEBASE_MAP.md"
    codebase_map.write_text(
        replace_block(codebase_map.read_text(encoding="utf-8"), "map", map_block(inventory, previous, as_of, previous_as_of)),
        encoding="utf-8",
    )
    changelog = showcase / "CHANGELOG.md"
    changelog.write_text(
        add_changelog_entry(changelog.read_text(encoding="utf-8"),
                            changelog_entry(as_of, previous_as_of, merged, inventory, previous)),
        encoding="utf-8",
    )
    state_file.write_text(json.dumps({
        "production_main": head_sha,
        "merged_through": max(head_time, latest_merge),
        "as_of": as_of,
        "inventory": inventory,
    }, indent=2) + "\n", encoding="utf-8")

    for key, _, label in MEASURES:
        print(f"{label}: {_n(previous.get(key, 0))} -> {_n(inventory[key])}")
    write_output(changed="true", as_of=as_of, merged=str(merged), previous_as_of=previous_as_of)
    return 0


if __name__ == "__main__":
    sys.exit(main())
