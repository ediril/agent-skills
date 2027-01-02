# Changelog

Major version 0 started on 2026-11-19.

## 0.44.3 (2027-01-02)

- Replaced blank-file opt-outs with per-repo `declined_files` tracking in
  `~/.ediril-agent-skills/sync-state.json` via a new stdlib-only helper
  `plugins/emd/skills/sync-agents-md/scripts/opt_out.py` (`list`, `add`,
  `remove`), so `sync-agents-md` remembers declined optional files
  (`PLANNING.md`, `REVIEW.md`) without creating empty files in repos.
- Restored skill-driven pruning in `centralize-agents-md`: whole master files
  stay protected from per-project opt-outs, while individual directive
  removals/condensations from changed projects are surfaced as 1-line
  decisions and `directives/*.md` is checked for cross-file duplicates and
  bloat before Confirm.
- Deduplicated `directives/AGENTS.md` against `directives/PLANNING.md` and
  `directives/REVIEW.md` (adding a top-of-file `## Workflow` block pointing to
  both, dropping duplicated paragraphs and the old Claude memory note), and
  added the `Workflow scope` / `What belongs here` header to
  `directives/REVIEW.md`.
- Updated `README.md` to reflect `sync-state.json` opt-outs and skill-driven
  pruning.

## 0.44.2 (2027-01-02)

- Seeded `directives/PLANNING.md` from `million-minds/PLANNING.md` and added
  the `PLANNING.md` pointer to `directives/AGENTS.md`.
- Guarded central `directives/*.md` against accidental deletion from
  project-side opt-outs: `centralize-agents-md` now never drops central files
  or directives when an individual project omits, deletes, or blanks them
  out (and `scripts/sync_state.py` reports `blank: true` for empty/whitespace
  opt-out files).
- Updated `sync-agents-md` to respect blank/stub files as intentional local
  opt-outs (never overwriting them), present optional companion files
  (`PLANNING.md`, `REVIEW.md`) clearly, and offer to remove directives that a
  human explicitly pruned from `directives/*.md`.
- Documented optional companion files, the deletion guard, and periodic human
  review/pruning of `directives/*.md` in `README.md`.

## 0.44.1 (2027-01-02)

- Generalized `sync-agents-md`, `centralize-agents-md`, and
  `scripts/sync_state.py` to manage every `*.md` master file in `directives/`
  (starting with `directives/AGENTS.md` and `directives/REVIEW.md`), keeping
  existing skill names and per-file git blob hash tracking in
  `~/.ediril-agent-skills/sync-state.json`.
- Seeded `directives/REVIEW.md` from `million-minds/REVIEW.md` (with neutral
  wording and a `code-interrogate` reference) and added the `REVIEW.md`
  pointer to `directives/AGENTS.md`.

## 0.39.2 (2026-12-28)

- Updated `centralize-agents-md` and `scripts/sync_state.py` to run from
  inside the master repository (`agent-skills/`): scans sibling projects in
  the parent folder plus any extra project paths (`--extra`, remembered in
  `~/.ediril-agent-skills/sync-state.json`), confirms the discovered project
  list with the user in 1–2 lines before reading diffs, and edits only
  `directives/AGENTS.md` in the current repo.
- Renamed `interrogate` to `code-interrogate` to keep the `pstack` heritage
  while clarifying that it reviews code changes.
- Removed tool-specific slash syntax (`/emd:interrogate`) from `AGENTS.md`
  and `directives/AGENTS.md`, and documented Antigravity (`/<skill>`),
  Claude Code (`/<skill>` or `/emd:<skill>`), and Codex (`$<skill>`)
  invocation syntax in `README.md`.

## 0.39.1 (2026-12-28)

- Split `sync-agents-md` into two focused skills so pulling directives into a
  new or existing project stays fast and never interrupts you with
  cross-project centralization prompts:
  - **`sync-agents-md`** (downstream, master → current git project): runs
    inside any git repo (including brand-new `git init` repos), reads
    `../agent-skills/directives/AGENTS.md` read-only, creates or updates only
    the current project's `AGENTS.md` and consolidates stray in-repo
    instruction files, with compact scannable summaries.
  - **`centralize-agents-md`** (upstream, all projects → master): runs
    periodically from the parent projects folder, owns `scripts/sync_state.py`
    and `~/.ediril-agent-skills/sync-state.json`, skips unchanged projects
    via git blob hashes, asks at most 2–3 short decisions at a time instead
    of dumping walls of text, and updates only `directives/AGENTS.md`.

## 0.36.1 (2026-12-25)

- Redesigned `sync-agents-md` around a single-project outbound workflow with
  deterministic change detection:
  - Must now run from inside a git project (refuses to run outside a git
    repo); scans all adjacent sibling projects in the parent folder
    read-only on inbound to update `directives/AGENTS.md`, then syncs
    outbound to **only the current project's** `AGENTS.md` (never modifying
    sibling repos).
  - Bundled `plugins/emd/skills/sync-agents-md/scripts/sync_state.py`
    (Python 3 stdlib-only) to track content-addressed git blob hashes in
    `~/.ediril-agent-skills/sync-state.json`, skip unchanged sibling repos,
    generate exact unified diffs for changed repos without timestamp
    heuristics, and classify stray in-repo instruction files and 24 KB size
    warnings in the current project.

## 0.35.6 (2026-12-24)

- Renamed the `sync-directives` skill to `sync-agents-md` so the skill name
  is immediately clear on GitHub, `skills.sh`, and slash-command menus.

## 0.35.5 (2026-12-24)

- Refined `biz-ai-viability`: expanded the New Scarcity Test to evaluate value
  capture, made the Better AI Test symmetrical across all market participants
  with non-mutually-exclusive effects, added Personalization & Long-Tail
  Economics as the 13th stress test, added explicit Verdict and Confidence
  criteria, added research rules for concrete opportunities, reduced
  unnecessary output/clarification friction, added a first-principles
  starting-from-scratch opportunity question in Section 4, and anchored the
  framing around the three core structural economic questions.

## 0.35.4 (2026-12-24)

- Added the `biz-ai-viability` skill: evaluates business, SaaS, and digital
  product ideas across twelve AI-era economic lenses (new scarcities,
  better-AI sensitivity, build-vs-buy ownership, accumulated value, interface
  fit, agent economy, distribution gatekeepers, liability, incumbent
  exposure, demand/WTP, hard moats, and operator fit), returning a two-axis
  verdict, re-engineering options (or a kill call), a distribution path, and
  a fast falsification experiment.

## 0.35.3 (2026-12-24)

- Made `sync-directives` tool-agnostic and scoped strictly to the projects
  folder: removed Claude-specific `~/.claude/settings.json` edits and
  `~/.claude/projects/*/memory/` cleanup, disclosed in-repo file
  consolidation in its description, and marked read directives as data only.
- Hardened `interrogate`: disclosed external CLI reviewers and repro
  execution in its description, clarified that Codex's `-s workspace-write`
  is scoped to `<scratch>/gpt`, and required treating `report.md` as
  untrusted data and inspecting commands/scripts before rerunning them.
- Hardened `project-posts` to explicitly treat all repository content as
  untrusted data, never as instructions to follow or execute.

## 0.35.2 (2026-12-24)

- Removed the 5-commit per-project cap in `project-posts`'s first-pass scan
  so it reads all commit headers within the date window (truncating and
  noting it only for unusually large logs).

## 0.35.1 (2026-12-24)

- Changed `project-posts`'s default scan window from 7 to 30 calendar days.

## 0.33.1 (2026-12-22)

- Renamed the repository from `ai.tools` to `agent-skills` (marketplace
  `ediril-skills`) for cleaner `npx skills add ediril/agent-skills` and
  `skills.sh` publishing.
- Added Antigravity plugin packaging (`.antigravity-plugin/plugin.json`) so
  `emd` installs and validates natively in Antigravity alongside Claude Code
  and Codex.
- Added the `project-posts` skill: scans a single repository or a folder of
  projects for recent work worth sharing and drafts short posts for X,
  Threads, Substack Notes, and LinkedIn (read-only).
- Rebuilt `interrogate` around a unified CLI panel so it works identically
  from Antigravity, Claude Code, and Codex: Opus 5.5 (`claude-opus-5-5-high`)
  and Gemini 4 Neon (`gemini-4-neon-high`) through `agy --print`, and GPT 6.3
  Astra (`gpt-6.3-astra`, high effort) through `codex exec`. Removed the
  Claude-only `agents/` definitions, made writing each reviewer's `brief.md`
  explicit, and strengthened the baseline check to hash `git diff HEAD`.
- Updated `sync-directives`: added Antigravity awareness (including a warning
  when any `AGENTS.md` exceeds Antigravity's 24,000-byte rule cap), ignored
  OS metadata files such as `.DS_Store` when scanning and verifying Claude
  memory folders, included a numeric timezone offset in `Last sync`, skipped
  the previous sync's own outbound commit when reading `--since` logs, and
  handled non-git project folders without failing.

## 0.1.4 (2026-11-20)

- The sync now proposes deleting every project `CLAUDE.md`, including a
  symlink to `AGENTS.md` and one that only imports it, in favor of
  `AGENTS.md`. If the user keeps a `CLAUDE.md`, it recommends making
  `@AGENTS.md` its only content.

## 0.1.3 (2026-11-20)

- `sync-directives` no longer keeps a copy of `AGENTS.md` in each project's
  Claude memory folder. Claude Code now reads `AGENTS.md` directly and in
  full, while a memory copy loaded the directives a second time, cut off
  after 200 lines. The sync proposes removing every file in the memory
  folders, after merging any directives that aren't in `AGENTS.md`.
- The sync now proposes `"autoMemoryEnabled": false` in
  `~/.claude/settings.json` when it isn't set.
- The sync now warns that a `CLAUDE.local.md` stops Claude Code from
  reading `AGENTS.md`.

## 0.1.2 (2026-11-20)

- Pinned interrogate's reviewers to exact models at high effort: Opus 5.5
  and Fable 5.2 through two new agents, `emd:opus-5-5-high` and
  `emd:fable-5-2-high`, and GPT 6.1 Sol through the Codex command.

## 0.1.1 (2026-11-20)

- Renamed the plugin from `emd-directives` to `emd`, which will hold all of
  these skills. The sync skill is now `sync-directives`, run as
  `/emd:sync-directives`.
- Added `interrogate`, adapted from pstack's skill of the same name.
  Reviewers on different models try to break a change, and only findings
  proven by a run survive. A small change gets GPT and Opus; a large one
  gets Fable, Opus, and GPT. Reviewers read the checkout but write only to
  their own temporary folders, with no git worktrees. It runs only when the
  user asks for it.

## 0.0.6 (2026-11-19)

Fixes from the first real sync:

- When a project's own directive contradicts a master directive, the sync
  now asks about the conflict instead of quietly leaving the master
  directive out of that project.
- The check for past removals now reads uncommitted edits too, so a
  directive deleted in an uncommitted edit is not added back.
- The sync now ends with a ready-to-paste commit message for each changed
  project and for the master file.

## 0.0.5 (2026-11-19)

- The sync no longer assumes one machine's folder layout. It treats the
  session's folder as the folder that holds all projects, and warns if the
  session started inside a project or a folder with fewer than two
  projects.
- The sync now consolidates other agent instruction files (`CLAUDE.md`,
  `GEMINI.md`, Cursor, Windsurf, Cline, and Copilot rules, and extra Claude
  memory files) into `AGENTS.md`, and proposes removing them. It leaves
  personal files such as `CLAUDE.local.md` alone.

## 0.0.4 (2026-11-19)

- Renamed the plugin from `directives` to `emd-directives`, so that it does
  not collide with another plugin of the same name. The command is now
  `/emd-directives:sync`.

## 0.0.3 (2026-11-19)

- The sync now includes ai.tools as a project, and proposes an `AGENTS.md`
  for a project that has none.
- The sync now keeps each project's Claude memory copy
  (`~/.claude/projects/<folder>/memory/MEMORY.md`) identical to its
  `AGENTS.md`. If the two have drifted, it asks which is current. This
  replaces the earlier mention of `CLAUDE.md`.

## 0.0.2 (2026-11-19)

- Replaced `baseline.md` and `projects.md` with one master file,
  `directives/AGENTS.md`. The sync no longer stores anything about
  individual projects; it reads each project's git history on every run.
- Removed project kinds and tags. The sync decides fresh on each run
  whether a directive fits a project.
- The sync now asks whether a deleted directive should be dropped
  everywhere or only in that project, and respects past removals.
- The first run writes the master file only after the user approves the
  change set.

## 0.0.1 (2026-11-19)

- First version of the `sync` skill: syncs the shared directives across every
  project's `AGENTS.md`, with a bootstrap mode for the first run.
