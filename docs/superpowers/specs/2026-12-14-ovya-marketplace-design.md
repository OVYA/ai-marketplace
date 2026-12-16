# OVYA AI marketplace — design

Date: 2026-12-14, revised 2026-12-15 after three reviews
Status: built and published 2026-12-16 (plan: `docs/superpowers/plans/2026-12-15-ovya-marketplace-piece-1.md`); results under "First checks"
This document is committed and public (first published in `eb600a1`).
Repo: `github.com/OVYA/ai-marketplace` (public, MIT, currently a `LICENSE` and
this document)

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
| 2 | Rewrite `hexago-ddd` as a generic, strongly enforcing skill inside mmw, then add its catalog entry here | done 2026-12-16, see "Piece 2" below |
| 3 | cpro2 wiring: take `hexago-ddd` from mmw, declare the plugins cpro2 needs, drop superseded copies | designed 2026-12-16 and handed to cpro2, where it is built and where its design lives; the copied skills stay there for now |

Pieces 2 and 3 are out of scope here. Nothing in piece 1 may make them harder:
the catalog must be able to take an entry that points at a subfolder of
`piprim/mmw`.

## Goals

- One catalog file that Claude Code and Codex both read.
- A README that lets an Antigravity user install the same things by hand.
- OVYA's own skills installable as a plugin from this repo.
- Third-party plugins listed as pointers to their upstream repos, pinned to a
  commit.
- The one dependency of cproapp's `figma-component` skill that nothing
  installs today, the Figma plugin, available from the catalog.
- A pinned install path for Antigravity users too.
- `activity-report` imported with its internal details removed.
- One command that checks the repo is well-formed.

## Non-goals

- `point-hebdo`. Explicitly left out; it stays a personal skill.
- Moving or editing `figma-component` or `hexago-ddd` (pieces 2 and 3).
- Any change inside cpro2 or mmw.
- A catalog file per agent, or a generator that produces them (see Approaches,
  option B). Only built if a first check fails.
- CI. A local check command is enough until a second person contributes.
- **An Angular MCP plugin.** An earlier draft had one. Dropped: cproapp
  already installs that server through its own `mise` tasks, its version has
  to match the project's `@angular/cli`, and by this repo's own rule it
  belongs next to the project. A marketplace copy would register the server a
  second time and run an unpinned `npx` download. Piece 3 adds the missing
  Codex and Antigravity variants inside cproapp.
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
  without a pinned commit is a defect. This holds for all three agents, so
  the Antigravity install path must honour the pin as well.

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
- An installed plugin is updated only when its computed version changes, and
  the `version` in the plugin's own manifest comes first; a `version` on the
  catalog entry cannot override it (docs, read 2026-12-16).
- A manifest with no `version` is a warning, on the plugin and on the catalog
  that lists it (run on a scratch plugin, 2026-12-15). So `--strict` cannot be
  used together with "no `version`"; without `--strict`, warnings are printed
  and errors still fail.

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
- A subfolder URL (`https://github.com/<owner>/<repo>/tree/<branch>/<path>`)
  is fetched correctly by `agy plugin validate` (run against a public
  third-party repo on 2026-12-15). For `install` it is still **unverified**.
- The `<branch>` part must be a branch or tag name. A commit hash there fails:
  `agy` passes it to `git clone --branch` (verified, same date). So a GitHub
  URL cannot pin Antigravity to a commit.
- It loads only the first 24,000 bytes of a `SKILL.md` and warns about the
  rest. `activity-report`'s is about 20,000.
- A plugin's MCP config for Antigravity is a root `mcp_config.json`; a plain
  `.mcp.json` is ignored when loading natively.
- `agy plugin validate <dir>` is read-only and reports what the loader skips.
  On a plugin that has only a Claude manifest it **fails** ("looks like a
  Claude Code plugin: `plugin install` converts it, but it doesn't load as
  is"; run on a scratch plugin, 2026-12-15). So it cannot check this repo's
  plugins as they sit in the tree.
- Installing from a GitHub URL takes the upstream's current state. A pinned
  install therefore goes through a local checkout (see "Pinning and
  updates").

**All three** read plain skills from a project's `.agents/skills/`. That is how
cpro2 works today and it is not changed by this piece.

## Approaches

**A. One Claude-format catalog, plus install lines for Antigravity — chosen.**
A single `.claude-plugin/marketplace.json`. Claude Code and Codex add the
marketplace and install from it. Antigravity users run one command per plugin
from a clone of this repo. Cost: Antigravity users install by hand and get no
update notice. One thing is unverified: Codex actually accepting this catalog.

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
│   └── ovya/                     OVYA's own cross-project skills
│       ├── .claude-plugin/plugin.json
│       └── skills/
│           ├── ovya-guideline-go/SKILL.md
│           └── activity-report/
│               ├── SKILL.md
│               ├── collect-commits.sh
│               ├── collect-remote.py
│               └── settings.example.conf
├── docs/superpowers/specs/       this document
├── mise.toml                     the `check`, `agy-install` and `install` tasks
├── README.md
└── LICENSE
```

*(my call)* One `ovya` plugin holds all of OVYA's own skills rather than one
plugin per skill: two skills do not justify more manifests. Split it when
someone wants one without the other.

### What may appear in the public repo

This document is itself published in the repo, and it names OVYA's internal
projects. The user confirmed that is acceptable ("fine, not nice"), so
*(my reading)* project names appear where the text needs them and are not
added beyond that. The rule:

- **Allowed in committed text:** the names of OVYA's projects and skills, and
  the names of the tools the team uses (Redmine, Forgejo).
- **Never allowed:** internal hostnames and addresses, colleague names, the map
  of repos to Redmine projects, client names, real ticket numbers, credentials.
- **The build plan** is committed only if it can be written without the
  literal forbidden strings. It refers to them by description ("the Redmine
  host in the formatting rule"); the builder finds the literals by reading the
  source files.
- **The final search for forbidden strings covers the whole repo**, not only
  `plugins/`.

### Catalog entries

Marketplace name: `ovya`. Owner: OVYA.

| Entry | Kind | Source |
|---|---|---|
| `ovya` | own | `./plugins/ovya` |
| `superpowers` | pointer | `github.com/obra/superpowers`, repo root |
| `cc-skills-golang` | pointer | `github.com/samber/cc-skills-golang`, repo root |
| `modern-go-guidelines` | pointer | `github.com/JetBrains/go-modern-guidelines`, subfolder `plugin` |
| `skill-creator` | pointer | `github.com/anthropics/claude-plugins-official`, subfolder `plugins/skill-creator` |
| `figma` | pointer, **removed 2026-12-16** (see below) | `github.com/figma/mcp-server-guide`, repo root |

Rules for entries:

- Every pointer uses the `url` form (repo root) or the `git-subdir` form
  (subfolder), never the `github` form, because `url` and `git-subdir` are the
  forms both Claude Code and Codex document.
- Every pointer carries a `sha`: the upstream's default-branch commit on the
  day it is added, after a look at what that commit contains.
- All five targets were checked on 2026-12-15: each has a
  `.claude-plugin/plugin.json` at the path the entry points to, so no entry
  needs to define the plugin's contents itself.
- Claude Code accepts `url` plus `sha` with no `ref` (Anthropic's own catalog
  lists `figma` that way). Whether Codex does is part of the Codex check.
- Own entries use relative paths and are not pinned.
- Each entry has a one-line `description` saying what it is for at OVYA.

*(my call)* The starting list of pointers is the plugins cpro2 depends on plus
the ones that help the team write skills. The user's other personal plugins
(ponytail, caveman, open-code-review) are left out as personal taste. Adding
one is a single catalog entry.

`hexago-ddd` is **not** added in this piece. It gets a `git-subdir` entry
pointing at `piprim/mmw` when piece 2 puts the skill there. Whether that
entry is pinned is decided in piece 2: the repo sits under a personal account,
outside the OVYA organisation.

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
line giving the Redmine base address, whether or not a Redmine key is set.
The value is the address the script already computes for its event links
(`Api.url`): parsed with `urlsplit`, user and password removed, query and
fragment dropped, port and sub-path kept, no trailing slash. **No second
cleaner is written.** `SKILL.md` builds every Redmine link from that line.
With no `redmine_url` configured, or an invalid one, the line is absent and a
ticket is written as a bare `#<id>`.

New self-test cases, added to the existing ones: the line is present and
carries no secret when the address holds credentials; it is present with no
Redmine key; it is absent when `redmine_url` is unset; it is absent when
`redmine_url` is invalid.

**First-run copy.** First run only happens when the settings file does not
exist, so nothing can be overwritten; the copy is still guarded by a "does
not exist" test, and is made with `install -m 600`, so the file has mode 600
from the moment it exists, before the user is told to add tokens.

Constraints on that work:

- Behaviour must not change for a user whose own
  `~/.config/activity-report/settings.conf` is already filled in.
- `bash collect-commits.sh --self-test` and
  `python3 collect-remote.py --self-test` must pass after the edits.
- The skill forbids reading `redmine_url` raw, because it can contain
  credentials. Change 1 must not introduce such a read.
- After cleaning, a search of the whole repo for the internal domain, the
  colleague names and the real project identifiers must find nothing. Do this
  search by hand with patterns typed at the terminal; do **not** commit a
  script or file that lists the forbidden strings, since that would publish
  them.

The skill stays in French.

### Pinning and updates

- Third-party pointers are pinned by `sha`. To update one: change the `sha` in
  the catalog in a commit whose message names the old and new commit, after
  reading the upstream diff. No tooling.
- OVYA's own plugins are not pinned; teammates get the repo's main branch.
  How a teammate's installed copy picks up a change is covered under "First
  checks".
- **Antigravity.** `mise run agy-install <name>`, run from a clone of this
  repo, reads the entry from the catalog. For an own plugin it installs the
  local folder. For a pointer it clones the upstream into a temporary folder,
  checks out the catalogued `sha`, and installs that folder (or its
  subfolder). The catalog stays the only place a commit is written down.
  The temporary folder is removed when the task ends, whether it succeeded or
  not. *(my call)* This is a few lines of shell in `mise.toml`, not a
  separate tool.

**How a change reaches teammates.** Nothing arrives by itself:

- **Claude Code** auto-updates only Anthropic's marketplace. Each person
  turns auto-update on for `ovya` once (`/plugin`, Marketplaces tab), or runs
  `claude plugin update <plugin>@ovya`. A project can also register the
  marketplace with `"autoUpdate": true` in its `.claude/settings.json`;
  that is for piece 3 to do in cpro2.
- **A pin that moves without a version change does not update anyone.** Four
  of the five pinned plugins carry their own `version`. Moving a `sha` to a
  commit with the same version leaves installed copies where they are, even
  with auto-update on. The documented way through is uninstall, then install.
  So the commit message of a pin bump says whether the version changed, and
  the README gives the reinstall commands.
- **Codex** refreshes a marketplace, and the plugins installed from it, with
  `codex plugin marketplace upgrade ovya` (docs and source, read 2026-12-16).
  Untested, like the rest of the Codex path.
- **Antigravity** gives no notice. Its users `git pull` their clone of this
  repo, then re-run `mise run agy-install <name>`.

*(my call)* No notification tooling is built. A commit that bumps a pin for a
security reason starts its message with `security:`, and whoever makes it
tells the team through the usual channel. Teammates who want every change
can watch the repo on GitHub.

### README

Written for a teammate who has never used a plugin marketplace. In order:

1. What this repo is, in three lines, and the rule that skills live next to
   their code.
2. Install, per agent:
   - **Claude Code:** add the marketplace, install a plugin.
   - **Codex:** add the marketplace, install a plugin.
   - **Antigravity:** clone this repo, then `mise run agy-install <name>`.
     One sentence on why a plain GitHub URL is not used (it cannot be pinned).
3. The catalog as a table: name, what it is for, own or pointer.
4. A warning that a plugin installed from two marketplaces shows up twice
   (several of these are also in the agents' official catalogs): install each
   from one place.
5. How to stay up to date, per agent (for Antigravity: `git pull`, then
   `mise run agy-install <name>` again), and what a `security:` commit means.
6. How to add a skill or a pointer, and how to bump a pin.
7. The public-repo rule: what must never be committed here.

### The check

`mise run check`, in `mise.toml`, runs:

- `claude plugin validate .` (the catalog) and the same on each folder under
  `plugins/`, **without** `--strict`: the missing-`version` warning is wanted
  (see "First checks", item 2) and `--strict` would turn it into a failure.
  Other warnings are printed and are fixed by hand;
- both `activity-report` self-tests;
- a `jq` assertion on the catalog: no entry uses the `github` source form,
  and every pointer has a 40-character hexadecimal `sha`;
- a size guard: no `SKILL.md` under `plugins/` is larger than 24,000 bytes,
  the point past which Antigravity silently drops the rest.
  `activity-report`'s starts near 20,000 and this design adds to it.

`claude` and `jq` are required: without either the check fails, so it can
never pass having validated nothing. `mise.toml` lists `jq` under `[tools]`
so `mise` supplies it.

*(my call)* `agy plugin validate` is **not** part of the check. It fails on
any Claude-format plugin (see Constraints), and the alternative, a second
manifest kept in step just to satisfy it, is not worth it for two skills. The
size guard covers the one silent Antigravity failure known today; the real
install is exercised in "First checks".

### First checks, before the rest is built

Build the catalog and the `ovya` plugin skeleton first, then settle what is
still unverified:

1. **Antigravity install.** With the user's say-so, `mise run agy-install`
   for one own plugin and one pointer. Confirm three things: the converted
   plugin's skills show up in `agy plugin list` and load; the installed copy
   survives deleting the temporary clone (if not, the task clones into a
   stable folder instead); and running the same command a second time
   updates cleanly (if `agy` refuses to overwrite, the task uninstalls
   first).
2. **Own-plugin updates in Claude Code.** Settled from the docs, to confirm
   once in practice. A `version` in the manifest keeps every user on their
   cached copy until someone changes that string. With no `version`, the commit
   hash is the version and each commit is an update. So **the `ovya` plugin
   sets no `version`**, in its manifest or its catalog entry. Both Claude
   Code's validator and Antigravity warn about a missing version; that
   warning is accepted, which is why the check does not use `--strict`. Auto-update is off by
   default for any marketplace that is not Anthropic's, so the README tells
   teammates to turn it on for `ovya` or to run
   `claude plugin update ovya@ovya`.
3. **Codex and the Claude-format catalog.** Codex is not installed on the
   design machine. *(my call)* The README's Codex section is written from the
   documented behaviour and marked "not yet tested" until someone with Codex
   runs it, including an entry that has a `sha` and no `ref`. If it fails, add
   `.agents/plugins/marketplace.json` alongside (option B, for Codex only).

**Results, 2026-12-16** (branch `piece-1`):

- Catalog and `ovya` plugin: `mise run check` passes; the only manifest warning
  is the wanted one about the missing `version`. The validator also prints a
  plugin-directory warning, "No icon", which by its own words does not change
  the result and is left as is.
- `agy-install`, run with a stand-in for `agy`: an own plugin resolves to its
  local folder; a pointer is checked out at exactly the catalogued commit, with
  its manifest at the installed path; the temporary clone is gone afterwards;
  an unknown name and an unknown commit both fail before anything is installed.
- Pin bumps and versions: settled from the docs, see "How a change reaches
  teammates". Not tested by installing.
- Antigravity, real install (item 1): `ovya` and `modern-go-guidelines` are
  listed by `agy plugin list` under their catalog names, with 2 skills and
  1 skill, after the task had removed its temporary clone. A second run of the
  same command replaces the first installation (observed later the same day
  in a throwaway config folder).
- Claude Code (item 2): the marketplace was added and `superpowers@ovya`
  installed at the pinned commit (it reports version 7.1.0). The update probe
  for a plugin with no `version` was not run.
- Codex: not tested (item 3).

**Added after piece 1, 2026-12-16: `mise run install`.** One command that
installs or updates every catalog entry in each agent found on the machine.
Claude Code: add and refresh the marketplace, then install and update each
plugin, skipping one already installed from another marketplace. Antigravity:
`agy-install` for each entry. Codex: add and upgrade the marketplace, then add
each plugin. Run twice for real against Claude Code and Antigravity in
throwaway config folders; the Codex part is written from its docs and source.
It stops before touching any agent when the catalog or the plugins of the
clone differ from the published ones (or GitHub cannot be reached): the names
and the Antigravity installs come from the clone, the two other agents read
GitHub, and a stale clone would otherwise leave Antigravity on an old pin
without a word.

**Piece 2, 2026-12-16: the `mmw` entry.** The skill was rewritten and reviewed
in mmw itself; this repo only gained the catalog entry, in the `git-subdir`
form mmw's README gives (folder `plugin`). The entry is named `mmw`, after the
plugin's manifest, so the skill shows as `mmw:hexago-ddd`.

- *(my call)* It is pinned like every other pointer. The repo sits under a
  personal account, which is a reason more to pin, and `check` and
  `agy-install` both require a 40-hex sha anyway.
- The plugin has no `version`, so its version is the pinned commit and a pin
  bump reaches everybody through a normal update.
- It brings a `PreToolUse` hook: in a project whose `go.mod` requires mmw, the
  first Go write of a session is refused once with a request to load the skill.
  Elsewhere it stays silent. Everybody who runs `mise run install` gets it.
- Checked for real in throwaway config folders: Claude Code installs the skill
  and the hook (executable); Antigravity installs both too and maps the hook
  to its own tool names. Whether the hook then fires in an Antigravity session
  was not tried. Codex: not tested.

**`figma` removed, 2026-12-16.** The entry was there because cproapp's
`figma-component` skill needed the Figma plugin. cpro2 has since changed its
mind: under Claude Code the skill uses the native `claude.ai Figma` connector
and tells people not to install the plugin, which duplicates the connector and
loads some twenty skills into every session. `mise run install` was giving it
to everybody. The other agents need a Figma MCP server, not the plugin: one
`mcp add` command each, which belongs in cproapp next to the Angular ones
(piece 3). Somebody who already installed it removes it by hand:
`claude plugin uninstall figma@ovya`, `agy plugin uninstall figma`,
`codex plugin remove figma@ovya`.

### Actions that need the user's say-so

- Anything that changes the user's own agent setup to test the result: adding
  this marketplace to their Claude Code, installing a plugin into Claude Code
  or Antigravity. Validation commands are read-only and need no confirmation.
- Pushing to GitHub. The repo is public; a push publishes.

## Left to the builder

- Exact JSON of the catalog and manifests, within the rules above.
- Plugin `description`, `author` and keyword fields. Not `version`: see
  "First checks", item 2.
- The exact form of the link-base line `collect-remote.py` prints.
- The shell of the `agy-install` task and of the size guard.
- README wording.
- The invented names, numbers and hosts used as replacement examples.

## After this piece

For the user, not the builder: once the `ovya` plugin is installed, the
personal copy in `~/.claude/skills/activity-report/` duplicates it and can be
removed.
