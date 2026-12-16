# OVYA AI marketplace, piece 1 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn this repo into the OVYA plugin marketplace: one catalog, five pinned third-party pointers, and an `ovya` plugin holding `ovya-guideline-go` and a cleaned `activity-report`.

**Architecture:** A single Claude-format catalog (`.claude-plugin/marketplace.json`) serves Claude Code and Codex. Antigravity cannot read a catalog, so a `mise` task installs one entry at its pinned commit from a local checkout. A second `mise` task checks the repo.

**Tech Stack:** JSON manifests, `mise` tasks (bash), `jq`, the existing bash and Python scripts of `activity-report`. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-14-ovya-marketplace-design.md`

## Global Constraints

- **The repo is public.** Never commit: internal hostnames or addresses, colleague names, the map of repos to Redmine projects, client names, real ticket numbers, credentials. Allowed: names of OVYA projects and skills, names of tools (Redmine, Forgejo).
- **A file is cleaned before its first commit.** Never commit, then fix.
- **This plan and every commit message describe forbidden strings, never quote them.** Locations are given as line numbers in the personal copy, which is not modified.
- **Never commit a file or script that lists the forbidden strings.** Working lists live in one fixed folder outside the repo, `~/.cache/ovya-marketplace-clean` (mode 700), created in Task 2 and deleted in Task 6.
- **Shell variables do not survive from one command call, or one task, to the next.** Every block that uses `SRC`, `DST` or `W` starts by setting them, as shown.
- **Stage explicit paths, never `git add -A`**: an untracked scratch file must not reach a public history.
- Personal copy, read-only: `~/.claude/skills/activity-report/` (called `SRC` below). Never read `~/.config/activity-report/settings.conf` or `~/.claude.json`.
- Third-party entries: `url` form (repo root) or `git-subdir` form (subfolder), never `github`; each has a 40-hex `sha`. Own entries: relative path, no pin.
- The `ovya` plugin sets **no `version`**, in its manifest or its catalog entry. `claude plugin validate` is run **without** `--strict`.
- No `SKILL.md` under `plugins/` may exceed 24,000 bytes.
- No change inside cpro2 or mmw. No CI. No copy of third-party plugin content.
- `activity-report` stays in French. A user whose own settings file is already filled in must see no change in behaviour.
- Work on branch `piece-1`. **Do not push, and do not install anything into the user's Claude Code or Antigravity, without the user's say-so** (Task 6 says where to ask).

## Review Focus

1. **Redmine served under a sub-path** (`https://host/redmine/`): ticket links must keep the sub-path and have no double slash. Test in Task 3.
2. **`mise run agy-install` with a name that is not in the catalog, or no name:** a clear error, exit non-zero, nothing installed. Test in Task 4.
3. **A pinned commit that no longer exists upstream:** `agy-install` fails before `agy` is called. Test in Task 4.
4. **First run with a team-file path that does not exist, or a file that holds tokens:** the skill must not read the file into the conversation, and must ask again when the path is wrong. Text check in Task 2.
5. **First run when `~/.config/activity-report/` does not exist, or when the settings file already exists:** the folder is created; an existing file is never overwritten. Shell check in Task 2.

## File structure

| File | Responsibility |
|---|---|
| `.claude-plugin/marketplace.json` | the one catalog (Task 1) |
| `plugins/ovya/.claude-plugin/plugin.json` | manifest of OVYA's own plugin (Task 1) |
| `plugins/ovya/skills/ovya-guideline-go/SKILL.md` | copied unchanged (Task 1) |
| `plugins/ovya/skills/activity-report/{SKILL.md,collect-commits.sh,collect-remote.py,settings.example.conf}` | imported and cleaned (Task 2), link base (Task 3) |
| `mise.toml` | `check` (Task 1, extended in Task 2) and `agy-install` (Task 4) |
| `README.md` | Task 5 |

---

### Task 1: Catalog, `ovya` plugin skeleton, `check` task

**Files:**
- Create: `.claude-plugin/marketplace.json`, `plugins/ovya/.claude-plugin/plugin.json`, `plugins/ovya/skills/ovya-guideline-go/SKILL.md`, `mise.toml`

**Interfaces:**
- Produces: marketplace name `ovya`; entry names `ovya`, `superpowers`, `cc-skills-golang`, `modern-go-guidelines`, `skill-creator`, `figma`; `mise run check` (exit 0 and last line `check OK` when the repo is well-formed).

- [ ] **Step 1: Branch and commit the approved documents**

```bash
git switch -c piece-1
git add docs/superpowers/specs/2026-12-14-ovya-marketplace-design.md docs/superpowers/plans/2026-12-15-ovya-marketplace-piece-1.md
git commit -m "docs: revised marketplace design and the plan for piece 1"
```

- [ ] **Step 2: Write `mise.toml` with the `check` task**

```toml
[tools]
jq = "latest"

[tasks.check]
description = "Validate the catalog, the plugins and the bundled scripts"
run = '''
#!/usr/bin/env bash
set -euo pipefail
command -v claude >/dev/null || { echo "check: the claude CLI is required" >&2; exit 1; }
claude plugin validate .
for p in plugins/*/; do claude plugin validate "$p"; done
jq -e '[.plugins[].source | select(type == "object")]
       | all(.source != "github" and ((.sha // "") | test("^[0-9a-f]{40}$")))' \
  .claude-plugin/marketplace.json >/dev/null \
  || { echo "check: a pointer uses the github form or has no 40-hex sha" >&2; exit 1; }
big=$(find plugins -name SKILL.md -size +24000c)
[ -z "$big" ] || { echo "check: SKILL.md over 24000 bytes: $big" >&2; exit 1; }
echo "check OK"
'''
```

- [ ] **Step 3: Run it to see it fail**

Run: `mise trust && mise run check`
Expected: FAIL (no `.claude-plugin/marketplace.json` yet).

- [ ] **Step 4: Write the plugin manifest and copy the Go guideline skill**

`plugins/ovya/.claude-plugin/plugin.json`:

```json
{
  "name": "ovya",
  "description": "OVYA's own cross-project skills: Go guidelines and the weekly activity report.",
  "author": { "name": "OVYA" }
}
```

```bash
mkdir -p plugins/ovya/skills/ovya-guideline-go
cp ~/code/ovya/cpro2/stow/common/.agents/skills/ovya/SKILL.md plugins/ovya/skills/ovya-guideline-go/SKILL.md
```

The copy is byte-for-byte; its frontmatter `name` is already `ovya-guideline-go`.

- [ ] **Step 5: Write `.claude-plugin/marketplace.json`**

```json
{
  "name": "ovya",
  "owner": { "name": "OVYA" },
  "metadata": {
    "description": "Skills OVYA writes itself, and the public plugins the team has chosen, each pinned to a commit someone at OVYA has looked at."
  },
  "plugins": [
    {
      "name": "ovya",
      "source": "./plugins/ovya",
      "description": "OVYA's own cross-project skills: Go guidelines and the weekly activity report."
    },
    {
      "name": "superpowers",
      "source": { "source": "url", "url": "https://github.com/obra/superpowers.git", "sha": "522986dabe61efd8bee711a6ffe30df679cf6195" },
      "description": "Workflow skills (brainstorming, plans, TDD, debugging, review): the team's default way of working with an agent."
    },
    {
      "name": "cc-skills-golang",
      "source": { "source": "url", "url": "https://github.com/samber/cc-skills-golang.git", "sha": "545e9d9aaf00df6a5ac8ff6c7bb3f977a6621bbf" },
      "description": "Go skills by samber, used on OVYA's Go back-ends."
    },
    {
      "name": "modern-go-guidelines",
      "source": { "source": "git-subdir", "url": "https://github.com/JetBrains/go-modern-guidelines.git", "path": "plugin", "sha": "155dc7ca10da5e1f6c841503086957b1b37f5815" },
      "description": "JetBrains' version-aware modern Go guidance, used whenever Go code is written."
    },
    {
      "name": "skill-creator",
      "source": { "source": "git-subdir", "url": "https://github.com/anthropics/claude-plugins-official.git", "path": "plugins/skill-creator", "sha": "13c93bde72a6e3b1d001eab1bec73f9177f4fe1c" },
      "description": "Anthropic's skill for writing and testing skills. Use it before adding a skill here."
    },
    {
      "name": "figma",
      "source": { "source": "url", "url": "https://github.com/figma/mcp-server-guide.git", "sha": "68e6bc05f47ab860cb320d422a264e9a119f7c81" },
      "description": "Figma's MCP server and design-to-code skills. Required by cproapp's figma-component skill."
    }
  ]
}
```

Each entry name equals the `name` in the upstream's `.claude-plugin/plugin.json` at that commit (checked 2026-12-15). Before committing, clone each upstream at its `sha` into a scratch folder outside the repo and write one line per pointer: its hooks, its MCP servers, how many skills and commands. Show the five lines to the user and put them in the body of the Step 8 commit message, so "someone looked" is on record. Anything surprising (a hook that runs on every prompt, an MCP server that calls out): stop and ask the user before pinning it.

- [ ] **Step 6: Run the check**

Run: `mise run check`
Expected: one warning from `claude` about the missing `version` (wanted), last line `check OK`, exit 0.

- [ ] **Step 7: Prove the check can fail** (each mutation is undone by the `git checkout`/`rm` shown)

```bash
git add .claude-plugin plugins/ovya mise.toml   # stage, so `git checkout -- <file>` restores the good version
sed -i 's/"source": "url", "url": "https:\/\/github.com\/figma\/mcp-server-guide.git"/"source": "github", "repo": "figma\/mcp-server-guide"/' .claude-plugin/marketplace.json
mise run check; echo "exit=$?"     # expected: github-form message, exit=1
git checkout -- .claude-plugin/marketplace.json
sed -i 's/522986dabe61efd8bee711a6ffe30df679cf6195/522986d/' .claude-plugin/marketplace.json
mise run check; echo "exit=$?"     # expected: same message, exit=1
git checkout -- .claude-plugin/marketplace.json
mkdir -p plugins/ovya/skills/big && { printf -- '---\nname: big\ndescription: x\n---\n'; head -c 24001 /dev/zero | tr '\0' 'x'; } > plugins/ovya/skills/big/SKILL.md
mise run check; echo "exit=$?"     # expected: "over 24000 bytes", exit=1
rm -r plugins/ovya/skills/big
mise run check                      # expected: check OK
```

- [ ] **Step 8: Commit**

```bash
git status --short   # expected: only .claude-plugin/, plugins/ovya/ and mise.toml
git add .claude-plugin plugins/ovya mise.toml
git commit -m "feat: the ovya catalog, the ovya plugin with the Go guideline skill, and the check task"
```

---

### Task 2: Import and clean `activity-report`

Nothing in this task is committed until Step 9. All line numbers refer to the personal copy (`SRC`).

**Files:**
- Create: `plugins/ovya/skills/activity-report/{SKILL.md,collect-commits.sh,collect-remote.py,settings.example.conf}`
- Modify: `mise.toml` (two lines in `check`)

**Interfaces:**
- Produces: the four files, cleaned, with both `--self-test` runs passing. `SKILL.md`'s "Mise en forme" rule already refers to a `base` line that Task 3 makes `collect-remote.py` print; until then the rule's fallback applies.

- [ ] **Step 1: Copy, without staging**

```bash
SRC=~/.claude/skills/activity-report; DST=plugins/ovya/skills/activity-report; W=~/.cache/ovya-marketplace-clean
mkdir -p -m 700 "$W" && mkdir -p "$DST" && cp "$SRC"/{SKILL.md,collect-commits.sh,collect-remote.py,settings.example.conf} "$DST"/
bash "$DST/collect-commits.sh" --self-test && python3 "$DST/collect-remote.py" --self-test
```

Expected: both print their OK line (baseline before any edit).

- [ ] **Step 2: Build the swap table outside the repo**

Write `$W/swap.tsv`, one line per real string: `real<TAB>invented`. Read the real strings at the places below; use these invented values (same shape as the original, so the examples and tests keep their meaning).

| Role | Where to read the real string (`SRC`) | Invented |
|---|---|---|
| Redmine host | `settings.example.conf` L40–41; `SKILL.md` L185 | `redmine.exemple.fr` |
| Forgejo host | `settings.example.conf` L46 | `forge.exemple.fr` |
| One-word repo name | `collect-commits.sh` L240, pattern | `boutique` |
| Its Redmine project identifier (also `SKILL.md` L167, `collect-remote.py` L599) | `collect-commits.sh` L240, after `project:` | `btq` |
| Same identifier in capitals (Redmine display name) | `collect-remote.py` L444 | `BTQ` |
| `<group>/<repo>` pattern (also the Forgejo repo path in `collect-remote.py` and `SKILL.md` L138) | `collect-commits.sh` L241, pattern | `equipe/btq` |
| Its project identifier | `collect-commits.sh` L241, after `project:` | `btq_v2` |
| Third repo name (also inside the "not on a segment boundary" test, L258) | `collect-commits.sh` L242, pattern | `intra` |
| Its project identifier (also `SKILL.md` L107) | `collect-commits.sh` L242, after `project:` | `intra_net` |
| Wildcard repo family, its member repo, its identifier | `collect-commits.sh` L243 and L259 | `outils`, `outils-lib`, `outils_lib` |
| Identifier of the deep doc path | `collect-commits.sh` L245 | `doc_tech` |
| The group word wherever it still stands alone | `collect-commits.sh` L245 | `equipe` |
| Two SSH host aliases | `collect-commits.sh` L256 and L257 | `forge`, `depot` |
| Colleague's first name | `SKILL.md` L191 | `Camille` |
| Colleague's name with initial | `collect-remote.py` L446 | `Camille D` |
| Colleague's login initials, **written with their double quotes** | `collect-remote.py` L496 | `"CDU"` |
| The account's own login initials, **written with their double quotes** | `collect-remote.py` L497 | `"ABC"` |
| Every number of six digits or more in `SKILL.md` (tickets, a journal entry id) | `grep -ohE '[0-9]{6,}' "$SRC/SKILL.md" \| sort -u` | `1000001`, `1000002`, … one per distinct number, same length |
| Feature slug of the second branch-name example | `SKILL.md` L114 | `ajout-export` |
| Commit hash in the marker example | `SKILL.md` L138 | `0a1b2c3d` |

The two login rows carry their quotes on both sides of the table because the bare initials are short enough to occur inside ordinary words (one of them sits inside `API`); a bare replacement would corrupt the scripts.

Then list every host the four files mention and add any that is neither generic (`github.com`, `api.github.com`, `github.test`, `h`, `127.0.0.1`, `hôte`) nor already in the table:

```bash
SRC=~/.claude/skills/activity-report; DST=plugins/ovya/skills/activity-report; W=~/.cache/ovya-marketplace-clean
grep -ohE '(https?|ssh)://[^ )"'"'"'`/]+' "$SRC"/* | sed -E 's#^[a-z]+://##; s#^[^@]*@##' | sort -u
```

- [ ] **Step 3: Apply the table in one pass, longest real string first**

```bash
SRC=~/.claude/skills/activity-report; DST=plugins/ovya/skills/activity-report; W=~/.cache/ovya-marketplace-clean
python3 - "$W/swap.tsv" "$DST"/* <<'PY'
import re, sys
swap = dict(line.rstrip("\n").split("\t") for line in open(sys.argv[1], encoding="utf-8") if "\t" in line)
# One pass, longest real string first: an invented value is never itself rewritten.
reals = re.compile("|".join(re.escape(real) for real in sorted(swap, key=len, reverse=True)))
for path in sys.argv[2:]:
    text = open(path, encoding="utf-8").read()
    open(path, "w", encoding="utf-8").write(reals.sub(lambda found: swap[found.group(0)], text))
PY
bash "$DST/collect-commits.sh" --self-test && python3 "$DST/collect-remote.py" --self-test
for f in SKILL.md collect-commits.sh collect-remote.py settings.example.conf; do diff "$SRC/$f" "$DST/$f"; done | grep '^>'
```

Expected: both OK lines, and every changed line shown by the `diff` is one the table meant to change: no ordinary word altered because a real string happened to sit inside it. A failure means two real strings overlap in a way the table missed: read the failing check, fix the table, re-copy the file from `SRC`, re-apply.

- [ ] **Step 4: Clean `settings.example.conf` by hand**

- L29–30: the sentence saying the addresses are the team's becomes `Les adresses sont celles de votre équipe : renseignez-les dans votre settings.conf.`
- L41 becomes `# redmine_url = https://redmine.exemple.fr`; L46 becomes `# forgejo_url = https://forge.exemple.fr`.
- Every `section =` line (19 of them, L60–78) is deleted. In their place, two commented examples:
  `# section = boutique project:btq` and `# section = equipe/doc/* Divers`.
- The `order =` line (L82) becomes a commented example listing `btq` and `intra_net`, in the original line's format.

Check: `grep -cE '^[[:space:]]*(section|order|redmine_url|forgejo_url)[[:space:]]*=' "$DST/settings.example.conf"` prints `0`.

- [ ] **Step 5: Edit `SKILL.md` (three passages, exact French text)**

**"Première exécution", steps 3 and 4 (L35–37)** are replaced by steps 3, 4 and 5:

```markdown
3. Demande : « Votre équipe a-t-elle un fichier de réglages à reprendre ? (son chemin, ou rien) ». Ce fichier apporte les adresses et les lignes `section` et `order` de l'équipe. Sans lui, le modèle `settings.example.conf` sert de départ et les sections seront demandées dépôt par dépôt.
4. Crée le fichier sans jamais lire la source, qui peut contenir des jetons : `[ -f "<source>" ] && mkdir -p ~/.config/activity-report && [ ! -e ~/.config/activity-report/settings.conf ] && install -m 600 "<source>" ~/.config/activity-report/settings.conf`. `<source>` est le fichier d'équipe s'il a été donné, sinon le modèle ; garde les guillemets, le chemin peut contenir des espaces. Si la commande échoue parce que le chemin donné n'est pas un fichier, dis-le et redemande. Seulement après sa réussite, ajoute à la fin du fichier (`>>`) les lignes `repos_dir`, `journal` et `author`.
5. Dis à l'utilisateur d'ajouter lui-même au fichier, déjà protégé (mode 600), les adresses `redmine_url` et `forgejo_url` si le fichier d'équipe ne les apporte pas, puis ses jetons : `redmine_key` (Redmine, « Mon compte », « Clé d'accès API »), `forgejo_token` et `github_token` (un jeton en lecture seule suffit). Ces deux derniers sont inutiles si les serveurs MCP `forgejo` et `github` sont configurés dans Claude Code : le script prend alors leur jeton dans `~/.claude.json`. Sans aucun jeton, une source est collectée par son MCP : cela fonctionne, mais coûte bien plus cher.
```

**"Déroulé", step 4 (L50):** after the sentence ending `puis une ligne d'état.`, insert:

```markdown
Avant les événements Redmine, quand `redmine_url` est réglée et valide, il écrit une ligne `base`, `redmine`, puis l'adresse de base de Redmine, sans identifiants : elle sert aux liens des tickets.
```

**"Mise en forme", the `Ticket Redmine` rule (L185)** becomes:

```markdown
- **Ticket Redmine** : `[Sujet du ticket](<base>/issues/<id>)`, où `<base>` est le troisième champ de la ligne `base` de `collect-remote.py`. Sans ligne `base`, pas de lien : `#<id>`, puis le sujet. Ne lis jamais `redmine_url` pour construire un lien. Nettoie le sujet : sans préfixe du type `[production]`, sans nom du demandeur en fin de titre.
```

The secrets rule (L23) is not touched.

- [ ] **Step 6: Check the first-run command (Review Focus 4 and 5)**

```bash
DST=plugins/ovya/skills/activity-report; T=$(mktemp -d); mkdir "$T/a b"; cp "$DST/settings.example.conf" "$T/a b/team.conf"
cmd() { [ -f "$1" ] && mkdir -p "$T/.config/activity-report" && [ ! -e "$T/.config/activity-report/settings.conf" ] && install -m 600 "$1" "$T/.config/activity-report/settings.conf"; }
cmd "$T/missing.conf"; echo "exit=$?"; ls "$T/.config" 2>/dev/null | wc -l                # expected: exit=1, then 0 (nothing created)
cmd "$T/a b/team.conf"; stat -c %a "$T/.config/activity-report/settings.conf"            # expected: 600 (a path with a space works)
echo mine >> "$T/.config/activity-report/settings.conf"
cmd "$T/a b/team.conf"; echo "exit=$?"; tail -1 "$T/.config/activity-report/settings.conf"   # expected: exit=1, then "mine" (not overwritten)
rm -r "$T"
```

Run it as one block. Then read the new step 4 once more and confirm it tells the agent not to read the source, to ask again on a wrong path, and to append only after the command succeeded.

- [ ] **Step 7: Add the self-tests to `check`**

In `mise.toml`, before `echo "check OK"`:

```bash
bash plugins/ovya/skills/activity-report/collect-commits.sh --self-test
python3 plugins/ovya/skills/activity-report/collect-remote.py --self-test
```

Run: `mise run check`
Expected: both self-test OK lines, `check OK`. `SKILL.md` is under 24,000 bytes (`wc -c "$DST/SKILL.md"`, expected about 21,000).

- [ ] **Step 8: Search for leaks, before staging anything**

```bash
SRC=~/.claude/skills/activity-report; DST=plugins/ovya/skills/activity-report; W=~/.cache/ovya-marketplace-clean
# a. Every real string of the swap table: none may remain.
cut -f1 "$W/swap.tsv" | awk 'NF' > "$W/reals"; grep -rnF -f "$W/reals" plugins/ && echo LEAK || echo clean
# b. Every pattern and identifier of the removed map: none may remain.
#    Four characters or more: searched anywhere. Exactly three: searched as a whole word.
grep -E '^(section|order)[[:space:]]*=' "$SRC/settings.example.conf" | sed -E 's/^[a-z]+[[:space:]]*=[[:space:]]*//' \
  | tr -s ' ,\t' '\n' | sed -E 's/^project://; s#/?\*$##' | awk 'NF && $0 != "Divers"' | sort -u > "$W/map-all"
awk 'length >= 4' "$W/map-all" > "$W/map"; awk 'length == 3' "$W/map-all" > "$W/map3"
grep -rnF -f "$W/map" plugins/ && echo LEAK || echo clean
[ -s "$W/map3" ] && grep -rnFw -f "$W/map3" plugins/ && echo LEAK || echo clean
# c. What changed, read by a human eye.
diff -u "$SRC/SKILL.md" "$DST/SKILL.md"; diff -u "$SRC/settings.example.conf" "$DST/settings.example.conf"
```

Expected: `clean` three times. `grep -f` treats an empty line as "match everything", hence the `awk 'NF'` filters. A hit in (b) that is an ordinary word (`doc`, say), not an identifier, is acceptable; anything else is fixed (add it to the table, back to Step 3). In (c), read every remaining example in `SKILL.md` and both scripts' self-test data once for a name, host, project or ticket the table missed.

- [ ] **Step 9: Commit** (first commit of these files)

```bash
git add plugins/ovya/skills/activity-report mise.toml
git commit -m "feat(ovya): import the activity-report skill, with invented examples and an empty team map"
```

Leave `~/.cache/ovya-marketplace-clean` in place: Task 6 uses it, then deletes it.

---

### Task 3: Link base in `collect-remote.py`

**Files:**
- Modify: `plugins/ovya/skills/activity-report/collect-remote.py` (`redmine()`, the module docstring, `self_test()`)

**Interfaces:**
- Consumes: `Api.url`, already cleaned (no user, password, query or fragment; port and sub-path kept; no trailing slash).
- Produces: one stdout line `base<TAB>redmine<TAB><Api.url>`, printed by `redmine()` right after the `Api` is built and before the access check. Absent when `redmine_url` is unset or invalid. `SKILL.md` (Task 2) already reads it. `block()` keeps a line only when its **first** field is the source name (or the line is a `source` status line), so the `base` line stays out of every existing expectation.

- [ ] **Step 1: Write the failing checks in `self_test()`**

Add a helper next to `block()`:

```python
def has_base(out, value=None):
    lines = [line for line in out.splitlines() if line.startswith("base\t")]
    return lines == [f"base\tredmine\t{value}"] if value else bool(lines)
```

Then these checks, each next to the run it reads:

```python
# after the first run (redmine_conf: a key, and a trailing slash on the address)
check("base : présente avec une clé, sans barre finale", True, has_base(out, url))
# after the existing run with credentials in the address (with_login)
check("base : sans les identifiants de l'adresse", True, has_base(out, url))
# new run: no key, Redmine under a sub-path
code, out, err = run(f"redmine_url = {url}/sous/chemin/\n")
check("base : sans clé, code", 0, code)
check("base : sans clé, sous-chemin gardé", True, has_base(out, f"{url}/sous/chemin"))
check("base : sans clé, état", "source\tredmine\tsans-acces\n", block(out, "redmine"))
# new run: no redmine_url at all
code, out, err = run(forgejo_conf)
check("base : sans redmine_url, code", 0, code)
check("base : absente sans redmine_url", False, has_base(out))
# after the existing run with an invalid address
check("base : absente si l'adresse est invalide", False, has_base(out))
```

- [ ] **Step 2: Run to see them fail**

Run: `python3 plugins/ovya/skills/activity-report/collect-remote.py --self-test`
Expected: three `FAIL: base : …` lines (the three "present" checks), non-zero exit.

- [ ] **Step 3: Print the line in `redmine()`**

One statement, after `api = …` and before the `sans-acces` test: when `api` is set, `print("base", "redmine", api.url, sep="\t")`. Add the line's description to the output section of the module docstring. No new address handling.

- [ ] **Step 4: Run to see them pass**

Run: `mise run check`
Expected: `self-test OK`, `check OK`. No existing check was edited.

- [ ] **Step 5: Commit**

```bash
git add plugins/ovya/skills/activity-report/collect-remote.py
git commit -m "feat(activity-report): print the Redmine base address so links need no hardcoded host"
```

---

### Task 4: `agy-install` task

**Files:**
- Modify: `mise.toml`

**Interfaces:**
- Consumes: the catalog of Task 1.
- Produces: `mise run agy-install <name>`.

Behaviour, in a `[tasks.agy-install]` block with `usage = 'arg "<name>" help="Catalog entry name"'` (the value arrives as `$usage_name`), `#!/usr/bin/env bash`, `set -euo pipefail`:

- Read the entry's `source` from `.claude-plugin/marketplace.json` with `jq`. No entry: print `agy-install: no catalog entry named <name>` on stderr, exit 1.
- `source` is a string: the folder to install is that relative path.
- `source` is an object: `mktemp -d`, `trap 'rm -rf "$tmp"' EXIT`, `git clone -q <url> "$tmp"`, `git -C "$tmp" checkout -q <sha>` (no `cd`: the working directory must not sit inside the folder the trap removes), folder is the clone, or its `path` subfolder when the entry has one.
- Last command: `${AGY:-agy} plugin install "<folder>"`. The `AGY` variable exists so the task can be tested without installing.

- [ ] **Step 1: Write the task as described**

- [ ] **Step 2: Test it without installing** (needs network: the pointer case clones from GitHub)

```bash
AGY=echo mise run -q agy-install ovya                  # expected last line: plugin install ./plugins/ovya
out=$(AGY=echo mise run -q agy-install modern-go-guidelines | tail -1); echo "$out"   # expected: plugin install /tmp/…/plugin
[ ! -e "${out#plugin install }" ] && echo "clone removed"                          # expected: clone removed
AGY=echo mise run agy-install nope; echo "exit=$?"  # expected: "no catalog entry named nope", exit=1
mise run agy-install; echo "exit=$?"                # expected: mise reports the missing <name>, non-zero
```

- [ ] **Step 3: Test a commit that does not exist (Review Focus 3)**

```bash
sed -i 's/155dc7ca10da5e1f6c841503086957b1b37f5815/0000000000000000000000000000000000000000/' .claude-plugin/marketplace.json
AGY=echo mise run agy-install modern-go-guidelines; echo "exit=$?"   # expected: git error, no "plugin install" line, non-zero
git checkout -- .claude-plugin/marketplace.json
```

- [ ] **Step 4: Commit**

```bash
git add mise.toml
git commit -m "feat: agy-install, a pinned install path for Antigravity"
```

---

### Task 5: README

**Files:**
- Create: `README.md` (English, like the design; the reader has never used a plugin marketplace)

Seven sections, in this order, with these exact commands:

1. **What this is**, three lines, and the rule: a skill lives next to the code whose conventions it enforces; this repo points at it.
2. **Install.**
   - Claude Code: `claude plugin marketplace add OVYA/ai-marketplace`, then `claude plugin install <name>@ovya` (or `/plugin` inside a session).
   - Codex, marked **not yet tested**: `codex plugin marketplace add OVYA/ai-marketplace`, then `codex plugin add <name>@ovya`.
   - Antigravity: `git clone https://github.com/OVYA/ai-marketplace.git`, `cd ai-marketplace`, `mise trust` (once), `mise run agy-install <name>`. One sentence: a plain GitHub URL is not used because it cannot be pinned to a commit.
3. **Catalog**, a table of the six entries: name, what it is for, own or pointer. Same wording as the catalog descriptions.
4. **Install each plugin from one place.** Several of these are also in the agents' official catalogs; installed from two marketplaces, a plugin shows up twice.
5. **Staying up to date.** Claude Code: turn auto-update on for `ovya` (`/plugin`, Marketplaces tab) or run `claude plugin marketplace update ovya` then `claude plugin update <name>@ovya`. Codex: `auto_update = true` under `[marketplaces.ovya]` in `config.toml`, not yet tested. Antigravity: `git pull`, then `mise run agy-install <name>` again. A commit whose message starts with `security:` bumps a pin for a security reason: update that day.
6. **Contributing.** Adding a skill to `plugins/ovya/skills/`; adding a pointer (`url` or `git-subdir` form, a `sha`, a description, after reading what the upstream ships); bumping a pin (change the `sha`, commit message names the old and new commit, `security:` prefix when it applies); `mise run check` before every commit.
7. **This repo is public.** The never-commit list from Global Constraints, and "clean a file before its first commit".

- [ ] **Step 1: Write `README.md`** as outlined.
- [ ] **Step 2: Verify.** Every command in the README appears in this plan or the spec; the table has six rows; `mise run check` still prints `check OK`.
- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: README with install, update and contribution instructions per agent"
```

---

### Task 6: First checks and final sweep

**Files:**
- Modify: `docs/superpowers/specs/2026-12-14-ovya-marketplace-design.md` (record results), `README.md` or `mise.toml` only if a check fails.

- [ ] **Step 1: Whole-repo leak search**

```bash
W=~/.cache/ovya-marketplace-clean
grep -rnF -f "$W/reals" --exclude-dir=.git . ; grep -rnF -f "$W/map" --exclude-dir=.git .
[ -s "$W/map3" ] && grep -rnFw -f "$W/map3" --exclude-dir=.git .
git log -p --all | grep -nF -f "$W/reals" -f "$W/map"
```

Expected: no hit under `plugins/`, `.claude-plugin/`, `README.md`, `mise.toml` or `docs/superpowers/plans/`. Hits in the spec are acceptable only inside the names of OVYA projects the user allowed. A hit in history that is not such a name: **stop and tell the user**; do not rewrite history unasked. Then `rm -rf ~/.cache/ovya-marketplace-clean` and confirm it is gone.

- [ ] **Step 2: STOP. Ask the user** before each of the following, since they change the user's own setup:
  (a) install into Antigravity with `mise run agy-install ovya` and `mise run agy-install modern-go-guidelines`;
  (b) add this marketplace to Claude Code from the local folder and install `ovya@ovya`.

- [ ] **Step 3: Antigravity (with say-so)**

Run both installs, then `agy plugin list`. Confirm: both plugins are listed with their skills, **under their catalog names** (`ovya`, `modern-go-guidelines`) and not under the name of the folder they were installed from (`plugin`, `tmp.…`); they are still listed after the task has removed its temporary clone; running `mise run agy-install ovya` a second time succeeds. If the second run is refused, make the task run `${AGY:-agy} plugin uninstall <name>` first, ignoring its failure, and re-run Task 4 Step 2. If a plugin is listed under a folder name, the uninstall and the README must use the name `agy` shows: record it in the spec and adjust both. If the pointer is lost with the clone, clone into `${XDG_CACHE_HOME:-$HOME/.cache}/ovya-marketplace/<name>` instead of a temporary folder.

- [ ] **Step 4: Claude Code (with say-so)**

`claude plugin marketplace add ./`, `claude plugin install ovya@ovya`, then in a new session check that `ovya:ovya-guideline-go` and `ovya:activity-report` are offered. Then probe the "no `version`" behaviour with a commit that is removed straight after: `git commit --allow-empty -m "probe: update check"`, `claude plugin marketplace update ovya`, `claude plugin update ovya@ovya`, and note whether the installed copy moved to the new commit. Whatever the result, remove the probe: check `git log -1 --format=%s` prints `probe: update check`, then `git reset --soft HEAD~1`, then check `git log -1 --format=%s` prints the README commit's subject. If a local-folder marketplace does not track commits at all, record that and repeat the probe against GitHub after the push. Tell the user the personal copy in `~/.claude/skills/activity-report/` now duplicates the plugin; removing it is their decision.

- [ ] **Step 5: Record the results**

In the spec: set `Status:` to `built`, and under "First checks" write one line per check with what was observed and the date. Codex stays "not yet tested".

- [ ] **Step 6: Commit, then ask about publishing**

```bash
mise run check
git status --short   # expected: only the spec, and mise.toml or README.md if a check made you change them
git add docs/superpowers/specs/2026-12-14-ovya-marketplace-design.md   # plus mise.toml / README.md if changed
git commit -m "docs: results of the first checks"
```

Check `git log --oneline master..piece-1` holds no `probe:` commit. Ask the user whether to merge `piece-1` into `master` and push. Pushing publishes. After a push, remind them that their Claude Code still reads the marketplace from the local folder: `claude plugin marketplace remove ovya`, then `claude plugin marketplace add OVYA/ai-marketplace`, to follow GitHub like the rest of the team.
