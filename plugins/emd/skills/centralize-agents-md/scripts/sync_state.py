#!/usr/bin/env python3
"""Deterministic scanner and state tracker for the centralize-agents-md skill.

Run from inside the master repository (e.g. agent-skills/, which holds
directives/AGENTS.md). Scans sibling projects in the parent folder plus any
extra project paths, tracks content-addressed git blob hashes in
~/.ediril-agent-skills/sync-state.json so unchanged projects are skipped
deterministically, and generates exact unified diffs for changed projects.

Usage:
  sync_state.py scan   [--cwd PATH] [--state PATH] [--init] [--extra PATH]...
  sync_state.py record [--cwd PATH] [--state PATH] [--extra PATH]... [--skip-project NAME]...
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
        return {"version": 1, "masters": {}, "projects": {}, "extra_projects": []}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"Failed to read state file {state_path}: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"Invalid state file format in {state_path}: expected JSON object.")
    data.setdefault("version", 1)
    data.setdefault("masters", {})
    data.setdefault("projects", {})
    data.setdefault("extra_projects", [])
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


def validate_master_repo(cwd: pathlib.Path, allow_init: bool) -> tuple[pathlib.Path | None, dict[str, str] | None]:
    repo = git_toplevel(cwd)
    if repo is None:
        return None, {
            "error": "not_a_git_repo",
            "message": (
                f"Current directory ({cwd}) is not inside a git repository. "
                "Run centralize-agents-md from inside your master repo (e.g. agent-skills)."
            ),
        }

    master_file = repo / "directives" / "AGENTS.md"
    if master_file.is_file() or allow_init:
        return repo, None

    # Check if a sibling repo holds directives/AGENTS.md so we can point the user right to it.
    siblings_with_master = []
    for entry in sorted(repo.parent.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
            continue
        if (entry / "directives" / "AGENTS.md").is_file():
            siblings_with_master.append(entry.resolve())

    if siblings_with_master:
        names = ", ".join(str(p) for p in siblings_with_master)
        return None, {
            "error": "not_master_repo",
            "message": (
                f"Current repo ({repo.name}) does not contain directives/AGENTS.md, "
                f"but {names} does. Run centralize-agents-md from inside that repo."
            ),
        }

    return None, {
        "error": "master_not_initialized",
        "message": (
            f"Current repo ({repo.name}) does not have directives/AGENTS.md yet. "
            "Pass --init to bootstrap this repo as the master repo."
        ),
    }


def resolve_extra_paths(
    saved_extras: list[str],
    cli_extras: list[str],
) -> tuple[list[pathlib.Path], list[str]]:
    resolved: list[pathlib.Path] = []
    missing: list[str] = []
    seen: set[pathlib.Path] = set()
    for raw in [*saved_extras, *cli_extras]:
        p = pathlib.Path(raw).expanduser().resolve()
        if p.name == "AGENTS.md" and p.is_file():
            p = p.parent
        if not p.is_dir() or not (p / "AGENTS.md").is_file():
            missing.append(raw)
            continue
        if p not in seen:
            seen.add(p)
            resolved.append(p)
    return resolved, missing


def discover_projects(
    projects_dir: pathlib.Path,
    extra_repos: list[pathlib.Path],
) -> list[tuple[pathlib.Path, str]]:
    found: dict[pathlib.Path, str] = {}
    for entry in sorted(projects_dir.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
            continue
        resolved = entry.resolve()
        if (resolved / "AGENTS.md").is_file():
            found[resolved] = "parent_dir"
    for extra in extra_repos:
        if extra not in found:
            found[extra] = "extra"
    return sorted(found.items(), key=lambda item: (item[0].name.lower(), str(item[0])))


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
    master_repo, err = validate_master_repo(cwd, allow_init=args.init)
    if err or master_repo is None:
        print(json.dumps(err, indent=2), file=sys.stderr)
        return 2

    projects_dir = master_repo.parent
    state_path = pathlib.Path(args.state).expanduser().resolve()
    state = load_state(state_path)

    extra_repos, missing_extras = resolve_extra_paths(state.get("extra_projects", []), args.extra or [])
    discovered = discover_projects(projects_dir, extra_repos)

    master_file = master_repo / "directives" / "AGENTS.md"
    master_key = str(master_file.resolve())
    master_info = inspect_file_state(
        master_repo,
        master_file,
        "directives/AGENTS.md",
        f"{master_repo.name}/directives/AGENTS.md",
        True,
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

    for repo, source in discovered:
        is_git = True if repo == master_repo else is_own_git_repo(repo)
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
        info["source"] = source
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
        "missing_extra_projects": missing_extras,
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
    master_repo, err = validate_master_repo(cwd, allow_init=False)
    if err or master_repo is None:
        print(json.dumps(err, indent=2), file=sys.stderr)
        return 2

    projects_dir = master_repo.parent
    state_path = pathlib.Path(args.state).expanduser().resolve()
    state = load_state(state_path)
    skipped = set(args.skip_project or [])
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()

    extra_repos, _ = resolve_extra_paths(state.get("extra_projects", []), args.extra or [])
    # Persist extra projects that live outside projects_dir and still exist.
    state["extra_projects"] = sorted(
        {str(p) for p in extra_repos if p.parent != projects_dir and p.name not in skipped}
    )

    master_file = master_repo / "directives" / "AGENTS.md"
    master_blob = compute_blob_hash(master_repo, master_file, True)
    state["masters"][str(master_file.resolve())] = {"blob": master_blob, "recorded_at": now}

    recorded_projects: list[str] = []
    active_keys: set[str] = set()
    for repo, _source in discover_projects(projects_dir, extra_repos):
        key = str(repo)
        active_keys.add(key)
        if repo.name in skipped:
            continue
        agents_file = repo / "AGENTS.md"
        if agents_file.is_file():
            is_git = True if repo == master_repo else is_own_git_repo(repo)
            blob = compute_blob_hash(repo, agents_file, is_git)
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
                "recorded_master": True,
                "recorded_projects": recorded_projects,
                "extra_projects": state["extra_projects"],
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
        p.add_argument("--cwd", default=".", help="Path inside the master repo (default: .)")
        p.add_argument("--state", default=str(DEFAULT_STATE_PATH), help="State JSON path")
        p.add_argument(
            "--extra",
            action="append",
            default=[],
            help="Extra project directory outside the parent folder to include (repeatable)",
        )
        if name == "scan":
            p.add_argument(
                "--init",
                action="store_true",
                help="Allow scanning before directives/AGENTS.md exists (first run)",
            )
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
