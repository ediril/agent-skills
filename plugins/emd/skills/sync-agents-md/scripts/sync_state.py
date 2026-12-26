#!/usr/bin/env python3
"""Deterministic scanner and state tracker for the sync-agents-md skill.

Tracks content-addressed git blob hashes of AGENTS.md files in a central
user-level state file (~/.ediril-agent-skills/sync-state.json by default) so
unchanged sibling projects are skipped deterministically and changed ones yield
exact unified diffs without relying on commit timestamps.

Usage:
  sync_state.py scan   [--cwd PATH] [--master PATH] [--state PATH] [--projects-dir PATH]
  sync_state.py record [--cwd PATH] [--master PATH] [--state PATH] [--projects-dir PATH] [--skip-project NAME]...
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
SIZE_WARN_BYTES = 24_000
STRAY_FILES = (
    "CLAUDE.md",
    "GEMINI.md",
    ".cursorrules",
    ".windsurfrules",
    ".clinerules",
    ".github/copilot-instructions.md",
)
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


def classify_stray_file(
    repo: pathlib.Path,
    stray_path: pathlib.Path,
    agents_path: pathlib.Path,
    agents_bytes: bytes | None,
) -> dict[str, str]:
    rel = str(stray_path.relative_to(repo))
    if stray_path.is_symlink():
        try:
            target = stray_path.resolve()
            if agents_path.exists() and target == agents_path.resolve():
                return {"path": rel, "kind": "symlink_to_agents_md"}
        except OSError:
            pass
        return {"path": rel, "kind": "symlink_other"}

    try:
        raw = stray_path.read_bytes()
    except OSError:
        return {"path": rel, "kind": "unreadable"}

    if agents_bytes is not None and raw == agents_bytes:
        return {"path": rel, "kind": "exact_copy"}

    if rel == "CLAUDE.md":
        stripped = raw.decode("utf-8", errors="replace").strip()
        if stripped == "@AGENTS.md":
            return {"path": rel, "kind": "agents_md_import_only"}

    return {"path": rel, "kind": "has_extra_content"}


def find_stray_files(repo: pathlib.Path) -> tuple[list[dict[str, str]], list[str]]:
    agents_path = repo / "AGENTS.md"
    agents_bytes = agents_path.read_bytes() if agents_path.is_file() else None
    found: list[dict[str, str]] = []
    warnings: list[str] = []

    for rel in STRAY_FILES:
        p = repo / rel
        if p.exists() or p.is_symlink():
            found.append(classify_stray_file(repo, p, agents_path, agents_bytes))

    cursor_rules_dir = repo / ".cursor" / "rules"
    if cursor_rules_dir.is_dir() and not cursor_rules_dir.is_symlink():
        for child in sorted(cursor_rules_dir.rglob("*")):
            if child.is_file() or child.is_symlink():
                found.append(classify_stray_file(repo, child, agents_path, agents_bytes))

    claude_local = repo / "CLAUDE.local.md"
    if claude_local.exists() or claude_local.is_symlink():
        warnings.append(
            "CLAUDE.local.md is present (left untouched; it may override AGENTS.md in tools that prioritize it)."
        )

    if agents_bytes is not None and len(agents_bytes) > SIZE_WARN_BYTES:
        warnings.append(
            f"AGENTS.md is {len(agents_bytes)} bytes, exceeding the {SIZE_WARN_BYTES}-byte per-file rule cap."
        )

    return found, warnings


def discover_projects(
    projects_dir: pathlib.Path,
    current_repo: pathlib.Path,
) -> list[pathlib.Path]:
    repos: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for entry in sorted(projects_dir.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
            continue
        resolved = entry.resolve()
        if resolved == current_repo or (resolved / "AGENTS.md").is_file():
            repos.append(resolved)
            seen.add(resolved)
    if current_repo not in seen:
        repos.append(current_repo)
    return sorted(repos, key=lambda p: p.name.lower())


def cmd_scan(args: argparse.Namespace) -> int:
    cwd = pathlib.Path(args.cwd).expanduser().resolve()
    current_repo = git_toplevel(cwd)
    if current_repo is None:
        print(
            json.dumps(
                {
                    "error": "not_a_git_repo",
                    "message": (
                        f"Current directory ({cwd}) is not inside a git repository. "
                        "Run sync-agents-md from inside a git project folder."
                    ),
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    projects_dir = (
        pathlib.Path(args.projects_dir).expanduser().resolve()
        if args.projects_dir
        else current_repo.parent
    )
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
    current_details: dict[str, Any] = {}

    for repo in discover_projects(projects_dir, current_repo):
        is_current = repo == current_repo
        is_git = True if is_current else is_own_git_repo(repo)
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
        info["is_current"] = is_current

        if is_current:
            stray_files, warnings = find_stray_files(repo)
            info["stray_files"] = stray_files
            info["warnings"] = warnings
            current_details = info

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
        "current_project": current_details,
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
    current_repo = git_toplevel(cwd)
    if current_repo is None:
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

    projects_dir = (
        pathlib.Path(args.projects_dir).expanduser().resolve()
        if args.projects_dir
        else current_repo.parent
    )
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
    for repo in discover_projects(projects_dir, current_repo):
        key = str(repo)
        active_keys.add(key)
        if repo.name in skipped:
            continue
        agents_file = repo / "AGENTS.md"
        if agents_file.is_file():
            is_git = True if repo == current_repo else is_own_git_repo(repo)
            blob = compute_blob_hash(repo, agents_file, is_git)
            state["projects"][key] = {"blob": blob, "recorded_at": now}
            recorded_projects.append(repo.name)

    # Prune deleted projects inside this projects_dir while preserving entries elsewhere.
    for key in list(state["projects"].keys()):
        p = pathlib.Path(key)
        if p.parent == projects_dir and key not in active_keys:
            del state["projects"][key]

    save_state(state_path, state)

    current_agents = current_repo / "AGENTS.md"
    current_bytes = current_agents.stat().st_size if current_agents.is_file() else 0
    warnings = []
    if current_bytes > SIZE_WARN_BYTES:
        warnings.append(
            f"Current project's AGENTS.md is {current_bytes} bytes, exceeding the {SIZE_WARN_BYTES}-byte cap."
        )

    print(
        json.dumps(
            {
                "state_file": str(state_path),
                "recorded_master": recorded_master,
                "recorded_projects": recorded_projects,
                "skipped_projects": sorted(skipped),
                "current_project_bytes": current_bytes,
                "warnings": warnings,
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic scanner and state tracker for sync-agents-md.")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("scan", "record"):
        p = sub.add_parser(name)
        p.add_argument("--cwd", default=".", help="Working directory inside the target git project (default: .)")
        p.add_argument("--master", default=None, help="Path to the master repo (or its directives/AGENTS.md)")
        p.add_argument("--projects-dir", default=None, help="Parent folder holding sibling projects")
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
