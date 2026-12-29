#!/usr/bin/env python3
"""Deterministic scanner and state tracker for the centralize-agents-md skill.

Run from the parent projects folder holding sibling project repositories and
the master repo (containing directives/AGENTS.md). Tracks content-addressed
git blob hashes in ~/.ediril-agent-skills/sync-state.json so unchanged
projects are skipped deterministically and changed ones yield exact unified
diffs without relying on commit timestamps.

Usage:
  sync_state.py scan   [--cwd PATH] [--master PATH] [--state PATH]
  sync_state.py record [--cwd PATH] [--master PATH] [--state PATH] [--skip-project NAME]...
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from typing import Any

DEFAULT_STATE_PATH = pathlib.Path.home() / ".ediril-agent-skills" / "sync-state.json"
LAST_SYNC_RE = re.compile(r"^Last sync:\s*(.+?)\s*$", re.M)


def run_git(repo: pathlib.Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def git_toplevel(path: pathlib.Path) -> pathlib.Path | None:
    res = run_git(path, ["rev-parse", "--show-toplevel"])
    if res.returncode != 0:
        return None
    out = res.stdout.strip()
    return pathlib.Path(out).resolve() if out else None


def is_own_git_repo(directory: pathlib.Path) -> bool:
    top = git_toplevel(directory)
    return top is not None and top == directory.resolve()


def compute_blob_hash(repo: pathlib.Path, file_path: pathlib.Path, is_git: bool) -> str:
    if is_git:
        rel = file_path.resolve().relative_to(repo.resolve())
        res = run_git(repo, ["hash-object", "--", str(rel)])
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    data = file_path.read_bytes()
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def git_blob_text(repo: pathlib.Path, blob_hash: str) -> str | None:
    check = run_git(repo, ["cat-file", "-e", blob_hash])
    if check.returncode != 0:
        return None
    res = run_git(repo, ["cat-file", "-p", blob_hash])
    if res.returncode != 0:
        return None
    return res.stdout


def git_file_dirty(repo: pathlib.Path, rel_path: str) -> bool:
    res = run_git(repo, ["status", "--porcelain", "--", rel_path])
    return res.returncode == 0 and bool(res.stdout.strip())


def git_recent_commits(repo: pathlib.Path, rel_path: str, limit: int = 5) -> list[dict[str, str]]:
    res = run_git(repo, ["log", f"-n{limit}", "--format=%H\t%ai\t%s", "--", rel_path])
    if res.returncode != 0:
        return []
    commits = []
    for line in res.stdout.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            commits.append({"sha": parts[0][:10], "date": parts[1], "subject": parts[2]})
    return commits


def unified_diff_text(old_text: str, new_text: str, label: str) -> str:
    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
    return "".join(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"last-sync/{label}",
            tofile=f"current/{label}",
            n=3,
        )
    )


def load_state(state_path: pathlib.Path) -> dict[str, Any]:
    if not state_path.exists():
        return {"version": 1, "masters": {}, "projects": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"Failed to read state file {state_path}: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"Invalid state file format in {state_path}: expected JSON object.")
    data.setdefault("version", 1)
    data.setdefault("masters", {})
    data.setdefault("projects", {})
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


def validate_projects_dir(cwd: pathlib.Path) -> tuple[pathlib.Path | None, dict[str, str] | None]:
    if git_toplevel(cwd) is not None or (cwd / "AGENTS.md").is_file():
        return None, {
            "error": "inside_a_project",
            "message": (
                f"Current directory ({cwd}) is inside a project repository. "
                "Run centralize-agents-md from the parent projects folder that holds all your projects."
            ),
        }
    return cwd, None


def resolve_master_repo(
    projects_dir: pathlib.Path,
    master_arg: str | None,
) -> tuple[pathlib.Path | None, str | None]:
    if master_arg:
        p = pathlib.Path(master_arg).expanduser().resolve()
        if p.name == "AGENTS.md" and p.parent.name == "directives":
            p = p.parent.parent
        if not p.is_dir():
            return None, f"Specified master repo does not exist: {p}"
        return p, None

    candidates = []
    for entry in sorted(projects_dir.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
            continue
        if (entry / "directives" / "AGENTS.md").is_file():
            candidates.append(entry.resolve())

    if len(candidates) == 1:
        return candidates[0], None
    if len(candidates) > 1:
        names = ", ".join(c.name for c in candidates)
        return None, f"Multiple sibling repos contain directives/AGENTS.md ({names}); pass --master <path>."

    fallback = projects_dir / "agent-skills"
    if fallback.is_dir() and not fallback.is_symlink():
        return fallback.resolve(), None
    return None, None


def discover_projects(projects_dir: pathlib.Path) -> list[pathlib.Path]:
    repos: list[pathlib.Path] = []
    for entry in sorted(projects_dir.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
            continue
        resolved = entry.resolve()
        if (resolved / "AGENTS.md").is_file():
            repos.append(resolved)
    return sorted(repos, key=lambda p: p.name.lower())


def inspect_file_state(
    repo: pathlib.Path,
    file_path: pathlib.Path,
    rel_path: str,
    label: str,
    is_git: bool,
    saved_entry: dict[str, Any] | None,
) -> dict[str, Any]:
    if not file_path.is_file():
        return {
            "exists": False,
            "path": str(file_path),
            "status": "missing",
            "bytes": 0,
            "blob": None,
            "dirty": git_file_dirty(repo, rel_path) if is_git else False,
        }

    raw = file_path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    blob = compute_blob_hash(repo, file_path, is_git)
    dirty = git_file_dirty(repo, rel_path) if is_git else False

    info: dict[str, Any] = {
        "exists": True,
        "path": str(file_path),
        "bytes": len(raw),
        "blob": blob,
        "dirty": dirty,
    }

    saved_blob = saved_entry.get("blob") if isinstance(saved_entry, dict) else None
    if saved_blob is None:
        info["status"] = "new"
        info["diff_mode"] = "compare_against_master"
        if is_git:
            info["recent_commits"] = git_recent_commits(repo, rel_path)
    elif saved_blob == blob:
        info["status"] = "unchanged"
    else:
        info["status"] = "changed"
        info["previous_blob"] = saved_blob
        old_text = git_blob_text(repo, saved_blob) if is_git else None
        if old_text is not None:
            info["diff_mode"] = "exact_blob_diff"
            info["diff"] = unified_diff_text(old_text, text, label)
        else:
            info["diff_mode"] = "compare_against_master"
            if is_git:
                info["recent_commits"] = git_recent_commits(repo, rel_path)
    return info


def cmd_scan(args: argparse.Namespace) -> int:
    cwd = pathlib.Path(args.cwd).expanduser().resolve()
    projects_dir, dir_err = validate_projects_dir(cwd)
    if dir_err or projects_dir is None:
        print(json.dumps(dir_err, indent=2), file=sys.stderr)
        return 2

    repos = discover_projects(projects_dir)
    if len(repos) < 2:
        print(
            json.dumps(
                {
                    "error": "too_few_projects",
                    "message": (
                        f"Found {len(repos)} project(s) with AGENTS.md in {projects_dir}. "
                        "Run centralize-agents-md from the parent folder that holds all your projects."
                    ),
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    state_path = pathlib.Path(args.state).expanduser().resolve()
    state = load_state(state_path)

    master_repo, master_err = resolve_master_repo(projects_dir, args.master)
    if master_err:
        print(json.dumps({"error": "master_resolution_failed", "message": master_err}, indent=2), file=sys.stderr)
        return 2

    master_info: dict[str, Any]
    if master_repo is None:
        master_info = {
            "status": "not_found",
            "repo": None,
            "path": None,
            "exists": False,
        }
    else:
        master_file = master_repo / "directives" / "AGENTS.md"
        master_is_git = is_own_git_repo(master_repo)
        master_key = str(master_file.resolve())
        master_info = inspect_file_state(
            master_repo,
            master_file,
            "directives/AGENTS.md",
            f"{master_repo.name}/directives/AGENTS.md",
            master_is_git,
            state["masters"].get(master_key),
        )
        master_info["repo"] = str(master_repo)
        if master_file.is_file():
            m = LAST_SYNC_RE.search(master_file.read_text(encoding="utf-8", errors="replace"))
            master_info["last_sync"] = m.group(1) if m else None
        else:
            master_info["last_sync"] = None

    projects_out: list[dict[str, Any]] = []
    unchanged_names: list[str] = []
    changed_names: list[str] = []
    new_names: list[str] = []

    for repo in repos:
        is_git = is_own_git_repo(repo)
        agents_file = repo / "AGENTS.md"
        key = str(repo)
        info = inspect_file_state(
            repo,
            agents_file,
            "AGENTS.md",
            f"{repo.name}/AGENTS.md",
            is_git,
            state["projects"].get(key),
        )
        info["name"] = repo.name
        info["repo"] = key
        info["is_git"] = is_git

        status = info["status"]
        if status == "unchanged":
            unchanged_names.append(repo.name)
        elif status == "changed":
            changed_names.append(repo.name)
        elif status == "new":
            new_names.append(repo.name)

        projects_out.append(info)

    result = {
        "state_file": str(state_path),
        "state_exists": state_path.exists(),
        "projects_dir": str(projects_dir),
        "master": master_info,
        "summary": {
            "total_projects": len(projects_out),
            "unchanged": unchanged_names,
            "changed": changed_names,
            "new": new_names,
        },
        "projects": projects_out,
    }
    print(json.dumps(result, indent=2))
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    cwd = pathlib.Path(args.cwd).expanduser().resolve()
    projects_dir, dir_err = validate_projects_dir(cwd)
    if dir_err or projects_dir is None:
        print(json.dumps(dir_err, indent=2), file=sys.stderr)
        return 2

    state_path = pathlib.Path(args.state).expanduser().resolve()
    state = load_state(state_path)
    skipped = set(args.skip_project or [])
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()

    master_repo, master_err = resolve_master_repo(projects_dir, args.master)
    if master_err:
        print(json.dumps({"error": "master_resolution_failed", "message": master_err}, indent=2), file=sys.stderr)
        return 2

    recorded_master = False
    if master_repo is not None:
        master_file = master_repo / "directives" / "AGENTS.md"
        if master_file.is_file():
            master_blob = compute_blob_hash(master_repo, master_file, is_own_git_repo(master_repo))
            state["masters"][str(master_file.resolve())] = {"blob": master_blob, "recorded_at": now}
            recorded_master = True

    recorded_projects: list[str] = []
    active_keys: set[str] = set()
    for repo in discover_projects(projects_dir):
        key = str(repo)
        active_keys.add(key)
        if repo.name in skipped:
            continue
        agents_file = repo / "AGENTS.md"
        if agents_file.is_file():
            blob = compute_blob_hash(repo, agents_file, is_own_git_repo(repo))
            state["projects"][key] = {"blob": blob, "recorded_at": now}
            recorded_projects.append(repo.name)

    for key in list(state["projects"].keys()):
        p = pathlib.Path(key)
        if p.parent == projects_dir and key not in active_keys:
            del state["projects"][key]

    save_state(state_path, state)

    print(
        json.dumps(
            {
                "state_file": str(state_path),
                "recorded_master": recorded_master,
                "recorded_projects": recorded_projects,
                "skipped_projects": sorted(skipped),
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deterministic scanner and state tracker for centralize-agents-md."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("scan", "record"):
        p = sub.add_parser(name)
        p.add_argument("--cwd", default=".", help="Parent folder holding all projects (default: .)")
        p.add_argument("--master", default=None, help="Path to the master repo (or its directives/AGENTS.md)")
        p.add_argument("--state", default=str(DEFAULT_STATE_PATH), help="State JSON path")
        if name == "record":
            p.add_argument(
                "--skip-project",
                action="append",
                default=[],
                help="Project folder name to omit from recording (repeatable)",
            )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "scan":
        return cmd_scan(args)
    if args.command == "record":
        return cmd_record(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
