# agent-skills

My agent skills, packaged as a plugin for Antigravity, Claude Code, and Codex.

## Skills

All skills ship in one plugin, `emd`. In Antigravity, invoke them as
`/<skill>`; in Claude Code, invoke them as `/emd:<skill>`.

| Skill | What it does |
| --- | --- |
| `sync-directives` | Syncs the shared, project-agnostic directives across every project's `AGENTS.md`, without touching project-specific directives. |
| `interrogate` | Has reviewers on different models try to break a change, and reports only the findings that a run proves. Runs only when you ask for it. |
| `project-posts` | Scans one project or a folder of projects for recent work worth sharing, and drafts short posts for X, Threads, Substack Notes, or LinkedIn. |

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

`sync-directives` assumes that all your projects sit side by side in one
folder, together with your clone of this repo:

```text
projects/
├── agent-skills/
├── project-a/
└── project-b/
```

Start the session from that folder, then run `/sync-directives` (or
`/emd:sync-directives` in Claude Code). The sync sees only the projects
inside the folder the session started in. Started from inside one project,
or with projects spread across several folders, it can't read or update the
projects it can't see, so the shared directives drift apart again.

The sync also folds other agent instruction files, such as `CLAUDE.md`,
`GEMINI.md`, or `.cursorrules`, into each project's `AGENTS.md`, and removes
them after you approve. Antigravity, Claude Code, and Codex all read
`AGENTS.md` directly, so the sync also clears Claude's per-project memory
folders and turns auto memory off (`"autoMemoryEnabled": false` in
`~/.claude/settings.json`), so that no directives live outside `AGENTS.md`.
It also warns if any project's `AGENTS.md` exceeds Antigravity's 24,000-byte
per-file rule cap. When run from Codex, edits outside the projects folder
(such as `~/.claude/settings.json` or Claude memory folders) may require
sandbox approval.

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
their repro scripts only in a temporary folder outside the repo; the skill
checks the repo's git status and diff hash before and after to confirm
nothing changed.

## Running project posts

`project-posts` scans either the current git repository or, when started
outside a repo, every project folder beneath the chosen directory (defaulting
to the last seven calendar days). It reads commits, working-tree changes,
and notes in two passes, verifies each lead against the underlying changes,
and delivers a short ranked shortlist of copy-ready drafts. It is read-only:
it never publishes, schedules, edits projects, or runs their code.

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
  `sync-directives` reads and writes.
