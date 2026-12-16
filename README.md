# OVYA AI marketplace

The skills and plugins the OVYA team uses with its coding agents: Claude Code,
Codex and Antigravity (`agy`).

It holds two kinds of things:

- the skills OVYA writes itself that apply across projects, in the `ovya` plugin;
- pointers to public plugins the team has chosen, each pinned to a commit that
  someone at OVYA has looked at.

**The rule:** a skill lives next to the code whose conventions it enforces.
This repo points at it and does not hold a copy. Only skills with no other
natural home are stored here.

## Install

### Everything, for every agent you have

From a clone of this repo, with [`mise`](https://mise.jdx.dev) and `git`:

```sh
git clone https://github.com/OVYA/ai-marketplace.git
cd ai-marketplace
mise trust        # once
mise run install
```

It installs every plugin of the catalog below into each agent it finds on
your machine (Claude Code, Antigravity, Codex), and updates the ones already
there. Run it again after a `git pull` to update. It first compares your clone
with the published catalog and stops when they differ, because Claude Code
and Codex read GitHub while Antigravity is installed from your clone. Two
things it will not do:

- In Claude Code, a plugin you already have from another marketplace is
  skipped and named, so you never get it twice.
- In Claude Code, it cannot move a plugin whose pin changed while its version
  did not: see "Staying up to date".

To install one plugin at a time, use the commands below. Replace `<name>`
with a name from the catalog.

### Claude Code

```sh
claude plugin marketplace add OVYA/ai-marketplace
claude plugin install <name>@ovya
```

Inside a session, `/plugin` does the same from a menu.

### Codex

Not yet tested. Written from Codex's documentation and source.

```sh
codex plugin marketplace add OVYA/ai-marketplace
codex plugin add <name>@ovya
```

Codex does not run a plugin's hooks until you have reviewed and trusted them.

### Antigravity

Antigravity cannot read a team catalog, so each plugin is installed from a
clone of this repo. You need [`mise`](https://mise.jdx.dev) and `git`.

```sh
git clone https://github.com/OVYA/ai-marketplace.git
cd ai-marketplace
mise trust        # once
mise run agy-install <name>
```

The task reads the catalog, fetches the plugin at its pinned commit and hands
that folder to `agy plugin install`. A plain GitHub URL is not used because
Antigravity cannot pin one to a commit.

## Catalog

| Name | What it is for | Kind |
|---|---|---|
| [`ovya`](plugins/ovya) | OVYA's own cross-project skills: Go guidelines (`ovya-guideline-go`) and the weekly activity report (`activity-report`). | own |
| [`superpowers`](https://github.com/obra/superpowers) | Workflow skills (brainstorming, plans, TDD, debugging, review): the team's default way of working with an agent. | pointer |
| [`cc-skills-golang`](https://github.com/samber/cc-skills-golang) | Go skills by samber, used on OVYA's Go back-ends. | pointer |
| [`modern-go-guidelines`](https://github.com/JetBrains/go-modern-guidelines) | JetBrains' version-aware modern Go guidance, used whenever Go code is written. | pointer |
| [`skill-creator`](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/skill-creator) | Anthropic's skill for writing and testing skills. Use it before adding a skill here. | pointer |
| [`mmw`](https://github.com/piprim/mmw) | Hexagonal + DDD rules for Go monoliths built with mmw: the `hexago-ddd` skill, and a hook that makes the agent load it before its first Go write in an mmw project. | pointer |
| [`second-opinion`](https://github.com/trailofbits/skills/tree/main/plugins/second-opinion) | Trail of Bits' skill for an independent review of uncommitted changes, a branch diff or a commit by another vendor's CLI (Codex, Antigravity or Gemini). You install and sign in to that CLI yourself, and the diff is sent to its provider. | pointer |
| [`mattpocock-skills`](https://github.com/mattpocock/skills) | Matt Pocock's engineering skills: grilling interviews, spec and ticket flows, glossary and ADRs, module design, handoff. It overlaps `superpowers` on TDD, debugging and review, so decide which of the two drives your sessions. Its ticket skills expect GitHub or GitLab issues; anything else is described in free text at setup. | pointer |

## Install each plugin from one place

Several of these plugins are also listed in the agents' official catalogs. A
plugin installed from two marketplaces shows up twice, with every skill
duplicated. If you already have one of them from elsewhere, either keep that
copy or uninstall it before installing from `ovya`.

## Staying up to date

Nothing updates by itself.

- **Claude Code.** Turn auto-update on for `ovya` once (`/plugin`,
  Marketplaces tab), or update by hand:

  ```sh
  claude plugin marketplace update ovya
  claude plugin update <name>@ovya
  ```

- **Codex.** Not yet tested: `codex plugin marketplace upgrade ovya`, which
  also refreshes the plugins installed from it.
- **Antigravity.** It gives no notice. From your clone: `git pull`, then
  `mise run agy-install <name>` again. A second install replaces the first.
- **All at once.** From your clone: `git pull`, then `mise run install`.

**When a pin moves but the plugin's version does not.** Claude Code decides
whether an installed plugin is out of date by the version in the plugin's own
manifest. The `ovya` plugin sets none, so every commit here is an update.
`superpowers`, `cc-skills-golang`, `modern-go-guidelines`, `second-opinion`
and `mattpocock-skills` carry their own version. If the pin of one of them moves to a commit where
that version is unchanged, `claude plugin update` reports nothing to do.
Reinstall instead:

```sh
claude plugin marketplace update ovya
claude plugin uninstall <name>@ovya
claude plugin install <name>@ovya
```

**`security:` commits.** A commit whose message starts with `security:` moves
a pin for a security reason. Update that day, and reinstall as above if the
commit message says the plugin's version did not change.

**When an entry leaves the catalog.** Nothing uninstalls it for you: the
plugin stays in each agent until you remove it. Antigravity lists a plugin
under its plain name, without `@ovya`.

```sh
claude plugin uninstall <name>@ovya
agy plugin uninstall <name>
codex plugin remove <name>@ovya    # not yet tested
```

## Contributing

Run `mise run check` before every commit. It validates the catalog and the
plugins, runs the bundled scripts' self-tests, and fails if a pointer has no
pinned commit or a `SKILL.md` exceeds 24,000 bytes (Antigravity silently drops
what comes after). It needs the `claude` CLI.

- **Add a skill of our own:** a folder under `plugins/ovya/skills/` with a
  `SKILL.md`. Only if the skill has no better home next to the code it is about.
- **Add a pointer:** one entry in `.claude-plugin/marketplace.json`. Use the
  `url` form for a repo root or the `git-subdir` form for a subfolder, never
  the `github` form: the first two are the ones both Claude Code and Codex
  document. Give it a `sha` (the full 40-character commit) and a one-line
  `description`. Before pinning, read what that commit ships: its hooks and MCP
  servers run on every teammate's machine. Write what you found in the commit
  message.
- **Move a pin:** change the `sha` after reading the upstream diff. The commit
  message names the old and the new commit, says whether the plugin's version
  changed, and starts with `security:` when that is the reason.

## This repo is public

Never commit:

- internal hostnames or addresses;
- colleague names;
- which repo belongs to which Redmine project;
- client names;
- real ticket numbers;
- credentials or tokens.

Clean a file **before** its first commit. A fix in a later commit leaves the
original in the history.

## License

MIT, see `LICENSE`.
