#!/usr/bin/env python3
"""Manage per-project declined optional directive files in ~/.ediril-agent-skills/sync-state.json.

Owned by sync-agents-md so opting out of optional companion files (such as
PLANNING.md or REVIEW.md) is remembered without creating blank files in the
project repository, while preserving all other state managed by
centralize-agents-md.

Usage:
  opt_out.py list   [--cwd PATH] [--state PATH]
  opt_out.py add    FILE [FILE ...] [--cwd PATH] [--state PATH]
  opt_out.py remove FILE [FILE ...] [--cwd PATH] [--state PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from typing import Any

DEFAULT_STATE_PATH = pathlib.Path.home() / ".ediril-agent-skills" / "sync-state.json"


def git_toplevel(path: pathlib.Path) -> pathlib.Path | None:
    res = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return None
    out = res.stdout.strip()
    return pathlib.Path(out).resolve() if out else None


def load_state(state_path: pathlib.Path) -> dict[str, Any]:
    if not state_path.exists():
        return {"version": 2, "masters": {}, "projects": {}, "extra_projects": [], "declined_files": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"Failed to read state file {state_path}: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"Invalid state file format in {state_path}: expected JSON object.")
    data.setdefault("version", 2)
    data.setdefault("masters", {})
    data.setdefault("projects", {})
    data.setdefault("extra_projects", [])
    data.setdefault("declined_files", {})
    return data


def save_state(state_path: pathlib.Path, data: dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".sync-state-", suffix=".tmp", dir=str(state_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_name, state_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def normalize_filename(raw: str) -> str:
    name = pathlib.Path(raw).name
    if not name or name != raw or not name.endswith(".md"):
        sys.exit(f"Expected a top-level markdown filename (e.g. PLANNING.md), got: {raw!r}")
    return name


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Manage per-project declined directive files for sync-agents-md."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "add", "remove"):
        p = sub.add_parser(name)
        if name in ("add", "remove"):
            p.add_argument("files", nargs="+", help="Directive filenames (e.g. PLANNING.md REVIEW.md)")
        p.add_argument("--cwd", default=".", help="Path inside the target git project (default: .)")
        p.add_argument("--state", default=str(DEFAULT_STATE_PATH), help="State JSON path")

    args = parser.parse_args()
    cwd = pathlib.Path(args.cwd).expanduser().resolve()
    repo = git_toplevel(cwd)
    if repo is None:
        print(
            json.dumps(
                {
                    "error": "not_a_git_repo",
                    "message": f"Current directory ({cwd}) is not inside a git repository.",
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    state_path = pathlib.Path(args.state).expanduser().resolve()
    state = load_state(state_path)
    repo_key = str(repo)
    current = set(state["declined_files"].get(repo_key, []))

    if args.command == "add":
        for f in args.files:
            current.add(normalize_filename(f))
        state["declined_files"][repo_key] = sorted(current)
        save_state(state_path, state)
    elif args.command == "remove":
        for f in args.files:
            current.discard(normalize_filename(f))
        if current:
            state["declined_files"][repo_key] = sorted(current)
        else:
            state["declined_files"].pop(repo_key, None)
        save_state(state_path, state)

    print(
        json.dumps(
            {
                "repo": repo_key,
                "state_file": str(state_path),
                "declined_files": sorted(current),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
