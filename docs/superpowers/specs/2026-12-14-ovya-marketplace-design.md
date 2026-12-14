# OVYA AI marketplace — design

Date: 2026-12-14
Status: awaiting approval
Repo: `github.com/OVYA/ai-marketplace` (public, MIT, currently only a `LICENSE`)

## Intent

OVYA's developers use coding agents with a growing set of skills and plugins.
Today these are scattered: each person adds half a dozen third-party
marketplaces by hand, cpro2 keeps copies of public skills inside its own tree,
and skills written at OVYA live in one project or on one person's machine.

This repo becomes the one place a teammate goes to:

1. install the skills OVYA writes itself that apply across projects, and
2. find and install the public plugins the team has chosen to use, at a version
   someone at OVYA has looked at.

The team uses three agents: Claude Code, Antigravity (`agy`), and Codex. The
repo has to serve all three.

## The rule that shapes everything

**A skill lives next to the code whose conventions it enforces. The marketplace
points at it; it does not hold a copy.**

Consequences already decided:

- `figma-component` stays in cpro2 (`modules/core/web/cproapp`). The
  marketplace supplies what it depends on.
- `hexago-ddd` will move to the mmw repo (`github.com/piprim/mmw`) and appear
  in this catalog as an external reference. That is a separate piece of work.
- Only skills with no other natural home (cross-project OVYA skills) are stored
  in this repo.

## Scope: this is piece 1 of 3

| Piece | What | Status |
|---|---|---|
| 1 | This repo: catalog, public pointers, OVYA's own cross-project skills | **this document** |
| 2 | Rewrite `hexago-ddd` as a generic, strongly enforcing skill inside mmw, then add its catalog entry here | later, own design |
| 3 | cpro2 wiring: take `hexago-ddd` from mmw, declare the plugins cpro2 needs, drop superseded copies | later, own design |

Pieces 2 and 3 are out of scope here. Nothing in piece 1 may make them harder:
the catalog must be able to take an entry that points at a subfolder of
`piprim/mmw`.

## Goals

- One catalog file that Claude Code and Codex both read.
- A README that lets an Antigravity user install the same things by hand.
- OVYA's own skills installable as a plugin from this repo.
- Third-party plugins listed as pointers to their upstream repos, pinned to a
  commit.
- The dependencies of cproapp's `figma-component` skill available from the
  catalog: the Figma plugin and the Angular MCP server.
- `activity-report` imported with its internal details removed.
- One command that checks the repo is well-formed.

## Non-goals

- `point-hebdo`. Explicitly left out; it stays a personal skill.
- Moving or editing `figma-component` or `hexago-ddd` (pieces 2 and 3).
- Any change inside cpro2 or mmw.
- A catalog file per agent, or a generator that produces them (see Approaches,
  option B). Only built if a first check fails.
- CI. A local check command is enough until a second person contributes.
- Automatic bumping of pinned commits.
- Rewriting skills so they avoid Claude Code tool names. Skills are imported as
  they are unless a check shows they fail to load.
- Replacing cpro2's vendored copies of samber's Go skills.

## Anti-goals

These would make the result a failure even if it works:

- **Publishing internal details.** The repo is public. No internal hostnames,
  no colleague names beyond what the user has accepted, no map of OVYA repos to
  Redmine projects, no client names, no real ticket numbers. This applies to
  the git history too: a file is cleaned **before** its first commit, never
  committed and then fixed.
- **Copying third-party plugin content into this repo.** Third-party plugins
  are pointers only.
- **A pointer that silently follows a third party's latest commit.** Plugins
  can run hooks and MCP servers on a teammate's machine. A third-party entry
  without a pinned commit is a defect.

## Constraints

Facts established during design. "Verified" means read in official docs or
source, or run locally; "unverified" means likely but not yet tested.

**Claude Code** (verified in docs)

- Catalog: `.claude-plugin/marketplace.json` at the repo root.
- Entry sources: a relative path (`"./plugins/x"`), `{"source":"url","url":…}`,
  `{"source":"github","repo":…}`, `{"source":"git-subdir","url":…,"path":…}`.
  The object forms accept `ref` and `sha`; `sha` wins.
- A plugin can carry MCP config as a root `.mcp.json`.
- A project can register a marketplace and switch plugins on in its
  `.claude/settings.json`, but each teammate still installs once.
- `claude plugin validate <path>` checks a marketplace or a plugin; `--strict`
  fails on warnings.

**Codex** (verified in docs and `openai/codex` source; not installed on the
design machine, so nothing was run)

- Reads `.claude-plugin/marketplace.json` as well as its own
  `.agents/plugins/marketplace.json`.
- Reads `.claude-plugin/plugin.json` as a plugin manifest.
- Documented entry sources: relative path, `url`, `git-subdir`, `npm`, with
  `ref`/`sha`. The `github` form is **not** in its documented list.
- `codex plugin marketplace add owner/repo`, then `codex plugin add
  name@marketplace`.

**Antigravity** (`agy` 1.5.29, verified locally)

- Has no way to add a custom catalog. Only Google's two built-in catalogs
  exist, and it rejects a Claude-format `marketplace.json`.
- `agy plugin install <target>` takes a GitHub repo URL or a local directory.
  It converts a Claude-style plugin on install (commands become skills,
  `.mcp.json` is migrated).
- Installing from a subfolder URL
  (`https://github.com/<owner>/<repo>/tree/<branch>/<path>`) is documented for
  `validate` only. For `install` it is **unverified**.
- A plugin's MCP config for Antigravity is a root `mcp_config.json`; a plain
  `.mcp.json` is ignored when loading natively.
- `agy plugin validate <dir>` is read-only and reports what the loader skips.
- It installs the upstream's current state. **Pins in the catalog do not apply
  to Antigravity users.**

**All three** read plain skills from a project's `.agents/skills/`. That is how
cpro2 works today and it is not changed by this piece.

## Approaches

**A. One Claude-format catalog, plus install lines for Antigravity — chosen.**
A single `.claude-plugin/marketplace.json`. Claude Code and Codex add the
marketplace and install from it. Antigravity users follow a README table with
one `agy plugin install` line per plugin. Cost: Antigravity users install by
hand, get no update notice, and are not held to the pinned commit. Two things
are unverified (Codex actually accepting this catalog; Antigravity installing
from a subfolder).

**B. One source file, a generated catalog per agent.** A script turns a single
`catalog.yaml` into Claude's catalog, Codex's catalog, and an install script
for Antigravity. Gain: each agent gets exactly its own format and Antigravity
gets a one-command install. Cost: a generator and a check to keep outputs in
step, for formats that mostly agree already. Kept as the fallback for whichever
check fails under A.

**Dropped: skills only, through `npx skills`** (what cpro2 does with samber's
skills). It reaches all three agents the same way, but it cannot carry plugins,
MCP config or external references, which is the point of this repo.

The user chose A.

## Design

### Layout

```
ai-marketplace/
├── .claude-plugin/
│   └── marketplace.json          the one catalog, marketplace name "ovya"
├── plugins/
│   ├── ovya/                     OVYA's own cross-project skills
│   │   ├── .claude-plugin/plugin.json
│   │   └── skills/
│   │       ├── ovya-guideline-go/SKILL.md
│   │       └── activity-report/
│   │           ├── SKILL.md
│   │           ├── collect-commits.sh
│   │           ├── collect-remote.py
│   │           └── settings.example.conf
│   └── angular-mcp/              Angular MCP server config, nothing else
│       ├── .claude-plugin/plugin.json
│       ├── .mcp.json             Claude Code, Codex
│       └── mcp_config.json       Antigravity
├── docs/superpowers/specs/       this document
├── mise.toml                     the `check` task
├── README.md
└── LICENSE
```

*(my call)* One `ovya` plugin holds all of OVYA's own skills rather than one
plugin per skill: two skills do not justify more manifests. Split it when
someone wants one without the other. The Angular MCP config is a separate
plugin because an MCP server starts for everyone who installs the plugin that
carries it, and Go-only developers should not get it.

### Catalog entries

Marketplace name: `ovya`. Owner: OVYA.

| Entry | Kind | Source |
|---|---|---|
| `ovya` | own | `./plugins/ovya` |
| `angular-mcp` | own | `./plugins/angular-mcp` |
| `superpowers` | pointer | `github.com/obra/superpowers`, repo root |
| `cc-skills-golang` | pointer | `github.com/samber/cc-skills-golang`, repo root |
| `modern-go-guidelines` | pointer | `github.com/JetBrains/go-modern-guidelines`, subfolder `plugin` |
| `skill-creator` | pointer | `github.com/anthropics/claude-plugins-official`, subfolder `plugins/skill-creator` |
| `figma` | pointer | `github.com/figma/mcp-server-guide`, repo root |

Rules for entries:

- Every pointer uses the `url` form (repo root) or the `git-subdir` form
  (subfolder), never the `github` form, because `url` and `git-subdir` are the
  forms both Claude Code and Codex document.
- Every pointer carries a `sha`: the upstream's current default-branch commit
  on the day it is added. For `figma`, start from the commit Anthropic's
  official marketplace pins.
- Own entries use relative paths and are not pinned.
- Each entry has a one-line `description` saying what it is for at OVYA.

*(my call)* The starting list of pointers is the plugins cpro2 depends on plus
the ones that help the team write skills. The user's other personal plugins
(ponytail, caveman, open-code-review) are left out as personal taste. Adding
one is a single catalog entry.

`hexago-ddd` is **not** added in this piece. It gets a `git-subdir` entry
pointing at `piprim/mmw` when piece 2 puts the skill there. As one of OVYA's
own repos it will follow mmw's main branch rather than a pinned commit.

### The `ovya` plugin

**`ovya-guideline-go`** — copied unchanged from cpro2
(`stow/common/.agents/skills/ovya/SKILL.md`). It contains nothing internal.
The copy in cpro2 is left alone (piece 3 decides its fate).

**`activity-report`** — copied from `~/.claude/skills/activity-report/` (four
files) and cleaned before its first commit. The user's personal copy is not
modified.

Decided changes:

1. **Addresses.** In `settings.example.conf`, `redmine_url` and `forgejo_url`
   are live values pointing at OVYA's servers; they become commented
   placeholder lines (for example
   `# redmine_url = https://redmine.exemple.fr`). In `SKILL.md`, the
   "Mise en forme" rule for a Redmine ticket hardcodes the Redmine host in the
   link; it must build the link from an address the collect script supplies
   (see "Link base" below).
2. **Colleague names.** The colleague's first name used in a `SKILL.md`
   formatting example, and the names and login initials in the self-test data
   of `collect-remote.py`, are replaced with invented ones.
3. **Repo-to-project map.** The 19 `section =` lines and the `order =` line
   come out of `settings.example.conf`. The template keeps two invented example
   lines, commented, to show the syntax.
4. **Team settings file.** Because the template no longer hands a teammate the
   team's map, the first-run step in `SKILL.md` asks for an optional path to a
   team settings file to start from, and copies that instead of the template
   when given. Without one, the skill's existing behaviour applies: it asks
   "which section?" once per unknown repo and remembers the answer. Where OVYA
   keeps its real team file is OVYA's business and is not recorded in this
   repo.
5. *(my call)* **Incidental internals swapped at the same time:** SSH host
   aliases in the `collect-commits.sh` self-test, real ticket numbers and
   branch names used as examples in `SKILL.md`, and real repo or project names
   in either script's self-test data. Replace with made-up values of the same
   shape so the examples still teach the same thing.

**Link base** *(my call)*. A ticket can be cited only by a commit (scope,
subject or branch name), with no event line and so no ready-made link. The
skill may not read `redmine_url` itself. So the scripts may change beyond their
self-test data, as little as this needs: `collect-remote.py` prints one extra
line giving the Redmine base address with any credentials removed (it already
builds event links from such an address), whether or not a Redmine key is set.
`SKILL.md` builds every Redmine link from that line. With no `redmine_url`
configured, a ticket is written as a bare `#<id>`. The self-test covers the new
line, including an address that carries credentials.

Constraints on that work:

- Behaviour must not change for a user whose own
  `~/.config/activity-report/settings.conf` is already filled in.
- `bash collect-commits.sh --self-test` and
  `python3 collect-remote.py --self-test` must pass after the edits.
- The skill forbids reading `redmine_url` raw, because it can contain
  credentials. Change 1 must not introduce such a read.
- After cleaning, a search of the plugin folder for the internal domain, the
  colleague names and the real project identifiers must find nothing. Do this
  search by hand with patterns typed at the terminal; do **not** commit a
  script or file that lists the forbidden strings, since that would publish
  them.

The skill stays in French.

### The `angular-mcp` plugin

Carries one MCP server, the one cproapp already sets up through its `mise`
tasks: command `npx`, arguments `-y @angular/cli mcp`, server name `angular`.
Two config files with the same content in each agent's expected shape
(`.mcp.json` and `mcp_config.json`). No skills.

### Pinning and updates

- Third-party pointers are pinned by `sha`. To update one: change the `sha` in
  the catalog in a commit whose message names the old and new commit, after
  reading the upstream diff. No tooling.
- OVYA's own plugins are not pinned; teammates get the repo's main branch.
- The README says plainly that Antigravity users get upstream's latest, not
  the pinned commit.

### README

Written for a teammate who has never used a plugin marketplace. In order:

1. What this repo is, in three lines, and the rule that skills live next to
   their code.
2. Install, per agent:
   - **Claude Code:** add the marketplace, install a plugin.
   - **Codex:** add the marketplace, install a plugin.
   - **Antigravity:** a table, one row per catalog entry, with the exact
     `agy plugin install …` line.
3. The catalog as a table: name, what it is for, own or pointer.
4. A warning that a plugin installed from two marketplaces shows up twice
   (several of these are also in the agents' official catalogs): install each
   from one place.
5. How to add a skill or a pointer, and how to bump a pin.
6. The public-repo rule: what must never be committed here.

### The check

`mise run check`, in `mise.toml`, runs:

- `claude plugin validate . --strict` (the catalog) and the same on each folder
  under `plugins/`;
- `agy plugin validate` on each folder under `plugins/`;
- both `activity-report` self-tests.

It skips a tool that is not installed and says so, rather than failing.

### First checks, before the rest is built

Build the catalog and the `ovya` plugin skeleton first, then settle the two
unverified points:

1. **Antigravity and subfolders.** `agy plugin validate ./plugins/ovya` locally.
   Installing from a subfolder URL can only be tested once the repo is pushed.
   If subfolder install does not work, the README tells Antigravity users to
   clone the repo and run `agy plugin install <local folder>`.
2. **Codex and the Claude-format catalog.** Codex is not installed on the
   design machine. *(my call)* The README's Codex section is written from the
   documented behaviour and marked "not yet tested" until someone with Codex
   runs it. If it fails, add `.agents/plugins/marketplace.json` alongside
   (option B, for Codex only).

### Actions that need the user's say-so

- Anything that changes the user's own agent setup to test the result: adding
  this marketplace to their Claude Code, installing a plugin into Claude Code
  or Antigravity. Validation commands are read-only and need no confirmation.
- Pushing to GitHub. The repo is public; a push publishes.

## Left to the builder

- Exact JSON of the catalog and manifests, within the rules above.
- Plugin `description`, `version` and keyword fields.
- Whether an upstream Angular plugin already exists that makes `angular-mcp`
  unnecessary; if a trustworthy one does, point at it instead.
- The exact form of the link-base line `collect-remote.py` prints.
- README wording.
- The invented names, numbers and hosts used as replacement examples.

## After this piece

For the user, not the builder: once the `ovya` plugin is installed, the
personal copy in `~/.claude/skills/activity-report/` duplicates it and can be
removed.
