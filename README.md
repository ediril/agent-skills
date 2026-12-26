# agent-skills

My agent skills, packaged as a plugin for Antigravity, Claude Code, and Codex.

## Skills

All skills ship in one plugin, `emd`. In Antigravity, invoke them as
`/<skill>`; in Claude Code, invoke them as `/emd:<skill>`.

| Skill | What it does |
| --- | --- |
| `sync-agents-md` | Scans adjacent projects read-only for shared `AGENTS.md` changes, merges them into one central master, and syncs only the current git project's `AGENTS.md` without touching sibling repos. |
| `interrogate` | Has reviewers on different models try to break a change, and reports only the findings that a run proves. Runs only when you ask for it. |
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

## Running the directives sync

`sync-agents-md` assumes that all your projects sit side by side under one
parent folder, together with your clone of this repo:

```text
projects/
├── agent-skills/        # holds directives/AGENTS.md (master)
├── project-a/           # run /sync-agents-md from inside any git project
└── project-b/           # read-only on inbound, never modified
```

Start the session **inside a git project** and run `/sync-agents-md` (or
`/emd:sync-agents-md` in Claude Code). The skill refuses to run outside a git
repository.

1. **Deterministic scan:** Its bundled Python 3 helper
   (`scripts/sync_state.py`, stdlib-only) checks git blob hashes of every
   adjacent project's `AGENTS.md` against
   `~/.ediril-agent-skills/sync-state.json`, skipping unchanged repos and
   producing exact unified diffs for changed ones.
2. **Inbound (all siblings → master):** Merges shared changes from any
   changed sibling project (and the current project) into
   `agent-skills/directives/AGENTS.md`.
3. **Outbound (master → current project only):** Updates only the current
   project's `AGENTS.md` (and folds any stray in-repo instruction files like
   `CLAUDE.md`, `GEMINI.md`, or `.cursorrules` in the current project into
   `AGENTS.md` after approval). Sibling projects are never modified until you
   run `/sync-agents-md` inside them.

It warns if the current project's `AGENTS.md` exceeds 24,000 bytes, and does
not modify global settings for any coding tool.

## Running interrogate

`interrogate` reviews the current change: the uncommitted changes plus the
branch's commits, or whatever you name. A small change gets two reviewers,
GPT and Opus. A large one gets three: Neon, Opus, and GPT. You can name the
size or the reviewers yourself.

The models are pinned, all at high effort: Opus 5.5 (`claude-opus-5-5-high`)
and Gemini 4 Neon (`gemini-4-neon-high`) through the `agy` CLI, and GPT 6.3
Astra (`gpt-6.3-astra`) through the `codex` CLI. To change a model, edit
the commands in `plugins/emd/skills/interrogate/SKILL.md`.

Because every reviewer runs through the `agy` and `codex` CLIs,
`interrogate` works from Antigravity, Claude Code, and Codex alike. Both
CLIs must be installed and logged in. Reviewers read your checkout and write
their repro scripts only in a temporary folder outside the repo; the main
agent checks the repo's git status and diff hash before and after to confirm
nothing changed, and inspects each reviewer command before rerunning it.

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
- `directives/AGENTS.md`: the master copy of the shared directives, which
  `sync-agents-md` reads and writes.
