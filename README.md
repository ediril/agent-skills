# agent-skills

My agent skills, packaged as a plugin for Antigravity, Claude Code, and Codex.

## Skills

All skills ship in one plugin, `emd`. Invocation syntax depends on the host
and install method:

- **Antigravity:** `/<skill>`
- **Claude Code:** `/<skill>` (via `npx skills`) or `/emd:<skill>` (via native plugin)
- **Codex:** `$<skill>`

| Skill | What it does |
| --- | --- |
| `sync-agents-md` | Pulls shared directive files (`AGENTS.md`, `PLANNING.md`, `REVIEW.md`) from the central `directives/` folder into the current git project (creating or updating them) without touching sibling repos, remembering declined optional files in `~/.ediril-agent-skills/sync-state.json`. |
| `centralize-agents-md` | Run from inside this repo (`agent-skills/`): scans sibling projects' directive files (`AGENTS.md`, `PLANNING.md`, `REVIEW.md`, plus any extra paths you confirm), merges shared changes into `directives/*.md`, and surfaces removals and cross-file duplicates for pruning while skipping unchanged files via git blob hashes. |
| `code-interrogate` | Has reviewers on different models try to break a change, and reports only the findings that a run proves. Runs only when you ask for it. |
| `project-posts` | Scans one project or a folder of projects for recent work worth sharing, and drafts short posts for X, Threads, Substack Notes, or LinkedIn. |
| `biz-ai-viability` | Stress-tests business, SaaS, and digital product ideas against AI-era economics, returning a two-axis verdict, re-engineering options, a distribution play, and a kill test. |

## Install

Any agent via the [skills CLI](https://skills.sh/) (installs into `~/.agents/skills/` and links into the agents you pick; do not combine with a native plugin install below, or agents will load duplicate copies):

```sh
# List available skills
npx skills add ediril/agent-skills --list

# Install all skills (add -g for global, or --skill <name> for one)
npx skills add ediril/agent-skills
```

Antigravity:

```sh
# From GitHub
agy plugin install https://github.com/ediril/agent-skills/tree/main/plugins/emd

# Or from a local checkout
agy plugin install <path to agent-skills>/plugins/emd
```

Claude Code:

```sh
claude plugin marketplace add ediril/agent-skills
claude plugin install emd@ediril-skills
```

Codex:

```sh
codex plugin marketplace add ediril/agent-skills
codex plugin add emd@ediril-skills
```

To try a plugin in Claude Code without installing it, load it for one
session: `claude --plugin-dir <path to agent-skills>/plugins/emd`.

## Syncing and centralizing `AGENTS.md`, `PLANNING.md`, and `REVIEW.md`

Both skills manage every `*.md` master file in `directives/` (currently
`directives/AGENTS.md`, `directives/PLANNING.md`, and `directives/REVIEW.md`).
Both run inside a git repository and only ever modify the repo you run them
in. They assume your projects sit side by side under one parent folder,
together with your clone of this repo:

```text
projects/
├── agent-skills/       # run centralize-agents-md here (updates directives/*.md)
├── project-a/          # run sync-agents-md inside any git project
└── project-b/
```

- **`sync-agents-md` (master → current project):** Start inside any **git
  project** (including a brand-new `git init` repo) and invoke
  `sync-agents-md`. It reads `../agent-skills/directives/*.md` read-only,
  creates or updates only the current project's `AGENTS.md`, `PLANNING.md`,
  and `REVIEW.md` (respecting fit, declined optional files recorded in
  `~/.ediril-agent-skills/sync-state.json` via `scripts/opt_out.py`, and past
  removals, without touching project-specific lines or sibling repos), folds
  any stray in-repo instruction files (`CLAUDE.md`, `GEMINI.md`,
  `.cursorrules`, etc.) into `AGENTS.md` after approval, and warns if
  `AGENTS.md` exceeds 24,000 bytes.
- **`centralize-agents-md` (all projects → master):** Run periodically from
  inside this repo (`agent-skills/`). Its bundled Python 3 helper
  (`scripts/sync_state.py`, stdlib-only) scans sibling projects in the parent
  folder (plus any extra project paths you add, remembered in
  `~/.ediril-agent-skills/sync-state.json`) for every managed file in
  `directives/*.md`, confirms the project list with you, skips unchanged
  files via git blob hashes, and produces exact unified diffs for changed
  ones. It merges shared changes into `directives/*.md`, surfaces directive
  removals and cross-file duplicates for pruning after approval, and never
  modifies any other project.

### Optional companion files & pruning

Companion files such as `PLANNING.md` (pre-proposal plan review) and
`REVIEW.md` (post-change review lenses) are especially useful on complex
projects, but **optional per project**. When you decline an optional file
during `sync-agents-md`, the opt-out is recorded for that repo in
`~/.ediril-agent-skills/sync-state.json` (`declined_files`) so future syncs
won't ask again—with no blank placeholder files in your repos.

`centralize-agents-md` never deletes an entire master file from
`directives/` just because simpler projects omit or opt out of it, but it
actively handles pruning inside the central docs: it surfaces individual
directive removals/condensations from changed projects as short decisions and
flags cross-file duplicates or bloat across `directives/*.md` before Confirm.
Once a directive is pruned from `directives/*.md` and committed, future
`sync-agents-md` runs offer to remove it from individual projects too.

## Running code-interrogate

`code-interrogate` reviews the current change: the uncommitted changes plus
the branch's commits, or whatever you name. A small change gets two
reviewers, GPT and Opus. A large one gets three: Neon, Opus, and GPT. You
can name the size or the reviewers yourself.

The models are pinned, all at high effort: Opus 5.5 (`claude-opus-5-5-high`)
and Gemini 4 Neon (`gemini-4-neon-high`) through the `agy` CLI, and GPT 6.3
Astra (`gpt-6.3-astra`) through the `codex` CLI. To change a model, edit
the commands in `plugins/emd/skills/code-interrogate/SKILL.md`.

Because every reviewer runs through the `agy` and `codex` CLIs,
`code-interrogate` works from Antigravity, Claude Code, and Codex alike.
Both CLIs must be installed and logged in. Reviewers read your checkout and
write their repro scripts only in a temporary folder outside the repo; the
main agent checks the repo's git status and diff hash before and after to
confirm nothing changed, and inspects each reviewer command before rerunning
it.

## Running project posts

`project-posts` scans either the current git repository or, when started
outside a repo, every project folder beneath the chosen directory (defaulting
to the last 30 calendar days). It reads commits, working-tree changes,
and notes in two passes, verifies each lead against the underlying changes,
and delivers a short ranked shortlist of copy-ready drafts. It is read-only:
it never publishes, schedules, edits projects, or runs their code.

## Running biz-ai-viability

`biz-ai-viability` evaluates a business, SaaS, or digital product idea across
thirteen AI-era lenses—including new scarcities and value capture,
symmetrical better-AI sensitivity, personalization and long-tail economics,
build-vs-buy ownership, accumulated value, interface fit, agent economy,
distribution gatekeepers, liability, incumbent exposure, and willingness to
pay. It returns a concise two-axis verdict (`AI Exposure` and
`Recommendation`) with explicit criteria, first-principles opportunities,
concrete pivots (or a walk-away call), an initial distribution path, and a
fast falsification experiment.

## Update

Each plugin's version lives in its three `plugin.json` files. The tools
update an installed plugin only when this version changes, so bump it with
every completed change.

A version is `<major>.<days since the major version started>.<increment
within that day>`. Each plugin's `CHANGELOG.md` records the start date of
each major version.

1. Change the plugin.
2. Run `scripts/bump-version <plugin>`. It sets the version in all three
   manifests and adds an entry to the plugin's `CHANGELOG.md`. To start a
   new major version today, run `scripts/bump-version <plugin> major`.
3. Describe the change in that entry, then commit and push.
4. Refresh the installed plugin:
   - `skills` CLI: `npx skills update`
   - Antigravity: `agy plugin install https://github.com/ediril/agent-skills/tree/main/plugins/emd` (or `<path to agent-skills>/plugins/emd`)
   - Claude Code: `claude plugin marketplace update ediril-skills && claude plugin update emd@ediril-skills`
   - Codex: `codex plugin marketplace upgrade`

## Layout

- `plugins/<plugin>/`: each plugin, with a manifest for each tool in
  `.antigravity-plugin/`, `.claude-plugin/`, and `.codex-plugin/`, and its
  skills in `skills/`.
- `directives/`: the central master copies of shared directive files
  (`AGENTS.md`, `PLANNING.md`, `REVIEW.md`), which `centralize-agents-md`
  updates and `sync-agents-md` reads.
