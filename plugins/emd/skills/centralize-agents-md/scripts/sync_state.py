#!/usr/bin/env python3
"""Deterministic scanner and state tracker for the centralize-agents-md skill.

Run from inside the master repository (e.g. agent-skills/, which holds
directives/*.md such as AGENTS.md, PLANNING.md, and REVIEW.md). Scans
sibling projects in the parent folder plus any extra project paths for every
managed directive file, tracks content-addressed git blob hashes in
~/.ediril-agent-skills/sync-state.json so unchanged files are skipped
deterministically, and generates exact unified diffs for changed files.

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


def discover_managed_files(master_repo: pathlib.Path) -> list[str]:
    directives_dir = master_repo / "directives"
    if not directives_dir.is_dir():
        return []
    names = [
        p.name
        for p in sorted(directives_dir.iterdir())
        if p.is_file() and not p.is_symlink() and p.suffix == ".md" and not p.name.startswith(".")
    ]
    # Keep AGENTS.md first for stable, predictable output ordering.
    if "AGENTS.md" in names:
        names.remove("AGENTS.md")
        names.insert(0, "AGENTS.md")
    return names


def load_state(state_path: pathlib.Path) -> dict[str, Any]:
    if not state_path.exists():
        return {"version": 2, "masters": {}, "projects": {}, "extra_projects": []}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"Failed to read state file {state_path}: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"Invalid state file format in {state_path}: expected JSON object.")
    data["version"] = 2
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

    if discover_managed_files(repo) or allow_init:
        return repo, None

    siblings_with_master = []
    for entry in sorted(repo.parent.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
            continue
        if discover_managed_files(entry):
            siblings_with_master.append(entry.resolve())

    if siblings_with_master:
        names = ", ".join(str(p) for p in siblings_with_master)
        return None, {
            "error": "not_master_repo",
            "message": (
                f"Current repo ({repo.name}) does not contain directives/*.md, "
                f"but {names} does. Run centralize-agents-md from inside that repo."
            ),
        }

    return None, {
        "error": "master_not_initialized",
        "message": (
            f"Current repo ({repo.name}) does not have any directives/*.md master files yet. "
            "Pass --init to bootstrap this repo as the master repo."
        ),
    }


def has_any_managed_file(directory: pathlib.Path, managed_files: list[str]) -> bool:
    return any((directory / name).is_file() for name in managed_files)


def resolve_extra_paths(
    saved_extras: list[str],
    cli_extras: list[str],
    managed_files: list[str],
) -> tuple[list[pathlib.Path], list[str]]:
    resolved: list[pathlib.Path] = []
    missing: list[str] = []
    seen: set[pathlib.Path] = set()
    for raw in [*saved_extras, *cli_extras]:
        p = pathlib.Path(raw).expanduser().resolve()
        if p.is_file() and p.name in managed_files:
            p = p.parent
        if not p.is_dir() or not has_any_managed_file(p, managed_files):
            missing.append(raw)
            continue
        if p not in seen:
            seen.add(p)
            resolved.append(p)
    return resolved, missing


def discover_projects(
    projects_dir: pathlib.Path,
    extra_repos: list[pathlib.Path],
    managed_files: list[str],
) -> list[tuple[pathlib.Path, str]]:
    found: dict[pathlib.Path, str] = {}
    for entry in sorted(projects_dir.iterdir()):
        if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
            continue
        resolved = entry.resolve()
        if has_any_managed_file(resolved, managed_files):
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
    saved_blob = saved_entry.get("blob") if isinstance(saved_entry, dict) else None
    if not file_path.is_file():
        return {
            "exists": False,
            "path": str(file_path),
            "status": "removed" if saved_blob is not None else "missing",
            "previous_blob": saved_blob,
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


def saved_project_files(state: dict[str, Any], repo_key: str) -> dict[str, Any]:
    entry = state.get("projects", {}).get(repo_key)
    if isinstance(entry, dict) and isinstance(entry.get("files"), dict):
        return entry["files"]
    return {}


def cmd_scan(args: argparse.Namespace) -> int:
    cwd = pathlib.Path(args.cwd).expanduser().resolve()
    master_repo, err = validate_master_repo(cwd, allow_init=args.init)
    if err or master_repo is None:
        print(json.dumps(err, indent=2), file=sys.stderr)
        return 2

    managed_files = discover_managed_files(master_repo) or ["AGENTS.md"]
    projects_dir = master_repo.parent
    state_path = pathlib.Path(args.state).expanduser().resolve()
    state = load_state(state_path)

    extra_repos, missing_extras = resolve_extra_paths(
        state.get("extra_projects", []),
        args.extra or [],
        managed_files,
    )
    discovered = discover_projects(projects_dir, extra_repos, managed_files)

    masters_out: dict[str, dict[str, Any]] = {}
    for fname in managed_files:
        master_file = master_repo / "directives" / fname
        master_key = str(master_file.resolve())
        info = inspect_file_state(
            master_repo,
            master_file,
            f"directives/{fname}",
            f"{master_repo.name}/directives/{fname}",
            True,
            state["masters"].get(master_key),
        )
        info["repo"] = str(master_repo)
        if master_file.is_file():
            m = LAST_SYNC_RE.search(master_file.read_text(encoding="utf-8", errors="replace"))
            info["last_sync"] = m.group(1) if m else None
        else:
            info["last_sync"] = None
        masters_out[fname] = info

    projects_out: list[dict[str, Any]] = []
    unchanged_names: list[str] = []
    changed_names: list[str] = []
    new_names: list[str] = []
    changed_files: list[str] = []

    for repo, source in discovered:
        is_git = True if repo == master_repo else is_own_git_repo(repo)
        key = str(repo)
        saved_files = saved_project_files(state, key)
        files_out: dict[str, dict[str, Any]] = {}
        file_statuses: list[str] = []

        for fname in managed_files:
            file_path = repo / fname
            saved_entry = saved_files.get(fname)
            if not file_path.is_file() and saved_entry is None:
                continue
            finfo = inspect_file_state(
                repo,
                file_path,
                fname,
                f"{repo.name}/{fname}",
                is_git,
                saved_entry,
            )
            files_out[fname] = finfo
            file_statuses.append(finfo["status"])
            if finfo["status"] in ("changed", "new", "removed"):
                changed_files.append(f"{repo.name}/{fname} ({finfo['status']})")

        if any(s in ("changed", "removed") for s in file_statuses):
            proj_status = "changed"
            changed_names.append(repo.name)
        elif any(s == "new" for s in file_statuses):
            proj_status = "new"
            new_names.append(repo.name)
        else:
            proj_status = "unchanged"
            unchanged_names.append(repo.name)

        projects_out.append(
            {
                "name": repo.name,
                "repo": key,
                "source": source,
                "is_git": is_git,
                "status": proj_status,
                "declined_files": sorted(state.get("declined_files", {}).get(key, [])),
                "files": files_out,
            }
        )

    result = {
        "state_file": str(state_path),
        "state_exists": state_path.exists(),
        "projects_dir": str(projects_dir),
        "master_repo": str(master_repo),
        "managed_files": managed_files,
        "masters": masters_out,
        "missing_extra_projects": missing_extras,
        "summary": {
            "total_projects": len(projects_out),
            "managed_files": managed_files,
            "unchanged": unchanged_names,
            "changed": changed_names,
            "new": new_names,
            "changed_files": changed_files,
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

    managed_files = discover_managed_files(master_repo)
    projects_dir = master_repo.parent
    state_path = pathlib.Path(args.state).expanduser().resolve()
    state = load_state(state_path)
    skipped = set(args.skip_project or [])
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()

    extra_repos, _ = resolve_extra_paths(
        state.get("extra_projects", []),
        args.extra or [],
        managed_files,
    )
    state["extra_projects"] = sorted(
        {str(p) for p in extra_repos if p.parent != projects_dir and p.name not in skipped}
    )

    directives_dir = (master_repo / "directives").resolve()
    active_master_keys: set[str] = set()
    recorded_masters: list[str] = []
    for fname in managed_files:
        master_file = directives_dir / fname
        mkey = str(master_file)
        active_master_keys.add(mkey)
        master_blob = compute_blob_hash(master_repo, master_file, True)
        state["masters"][mkey] = {"blob": master_blob, "recorded_at": now}
        recorded_masters.append(fname)

    for mkey in list(state["masters"].keys()):
        if pathlib.Path(mkey).parent == directives_dir and mkey not in active_master_keys:
            del state["masters"][mkey]

    recorded_projects: list[str] = []
    active_keys: set[str] = set()
    for repo, _source in discover_projects(projects_dir, extra_repos, managed_files):
        key = str(repo)
        active_keys.add(key)
        if repo.name in skipped:
            continue
        is_git = True if repo == master_repo else is_own_git_repo(repo)
        file_records: dict[str, dict[str, str]] = {}
        for fname in managed_files:
            fpath = repo / fname
            if fpath.is_file():
                blob = compute_blob_hash(repo, fpath, is_git)
                file_records[fname] = {"blob": blob, "recorded_at": now}
        state["projects"][key] = {"files": file_records}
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
                "recorded_masters": recorded_masters,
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
                help="Allow scanning before directives/*.md exists (first run)",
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
