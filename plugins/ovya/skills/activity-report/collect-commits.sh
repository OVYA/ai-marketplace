#!/usr/bin/env bash
# collect-commits.sh : collecte git pour /activity-report.
#
# Usage : collect-commits.sh [AAAA-Wnn | AAAA-MM-JJ]
#         collect-commits.sh --self-test
#
# Sans argument : la semaine ISO précédente.
# Le script n'écrit rien : ni dans les dépôts, ni dans le journal, ni dans les réglages.
#
# ponytail: GNU date requis (date -d). Sur un poste sans GNU date, installer
# coreutils et faire en sorte que « date » soit la version GNU.
set -euo pipefail

# --- Réglages ----------------------------------------------------------------

settings_file() {
  echo "${ACTIVITY_REPORT_SETTINGS:-${XDG_CONFIG_HOME:-$HOME/.config}/activity-report/settings.conf}"
}

require_settings() {
  local f
  f=$(settings_file)
  if [[ ! -f $f ]]; then
    echo "Réglages absents : $f. Lancez /activity-report pour les créer." >&2
    exit 2
  fi
}

# setting <clé> : chaque valeur de la clé, une par ligne, dans l'ordre du fichier.
setting() {
  local key=$1 line value
  while IFS= read -r line || [[ -n $line ]]; do
    line=${line%$'\r'}
    [[ $line =~ ^[[:space:]]*([a-z_]+)[[:space:]]*=[[:space:]]*(.*[^[:space:]])[[:space:]]*$ ]] || continue
    [[ ${BASH_REMATCH[1]} == "$key" ]] || continue
    value=${BASH_REMATCH[2]}
    # shellcheck disable=SC2088  # on compare au caractère ~, on ne cherche pas à le développer
    if [[ $value == '~' || $value == '~/'* ]]; then value=$HOME${value:1}; fi
    printf '%s\n' "$value"
  done < "$(settings_file)"
}

# --- Semaine -----------------------------------------------------------------

# Calcul de calendrier pur : en UTC, pour qu'un changement d'heure ne décale rien.
utc_date() { TZ=UTC date -d "$@"; }

# week_bounds [<AAAA-Wnn | AAAA-MM-JJ>] : fixe ISO_WEEK, MONDAY, SUNDAY, SINCE, HEADING, HEADING_PREFIX.
week_bounds() {
  local arg=${1:-} friday
  [[ -n $arg ]] || arg=$(date -d '7 days ago' +%F)
  if [[ $arg =~ ^([0-9]{4})-W([0-9]{2})$ ]]; then
    local year=${BASH_REMATCH[1]} nn=${BASH_REMATCH[2]} offset
    # Le 4 janvier est toujours dans la semaine 1. 10# : « 08 » n'est pas de l'octal.
    offset=$(((10#$nn - 1) * 7 - ($(utc_date "$year-01-04" +%u) - 1)))
    MONDAY=$(utc_date "$year-01-04 $offset days" +%F)
    if [[ $(utc_date "$MONDAY" +%G-W%V) != "$arg" ]]; then
      echo "Semaine invalide : $arg." >&2
      exit 2
    fi
  elif [[ $arg =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] && utc_date "$arg" +%F >/dev/null 2>&1; then
    MONDAY=$(utc_date "$arg -$(($(utc_date "$arg" +%u) - 1)) days" +%F)
  else
    echo "Semaine invalide : $arg. Attendu : AAAA-Wnn ou AAAA-MM-JJ." >&2
    exit 2
  fi
  ISO_WEEK=$(utc_date "$MONDAY" +%G-W%V)
  SUNDAY=$(utc_date "$MONDAY +6 days" +%F)
  SINCE=$(utc_date "$MONDAY -7 days" +%F)
  friday=$(utc_date "$MONDAY +4 days" +%F)
  HEADING_PREFIX="## Semaine $(utc_date "$MONDAY" +%-V) ($(utc_date "$MONDAY" +%-d/%m/%Y)"
  HEADING="$HEADING_PREFIX - $(utc_date "$friday" +%-d/%m/%Y))"
}

# --- Sections ----------------------------------------------------------------

# remote_path <url> : l'URL sans barre finale, sans « .git » final et sans
# identifiants (un jeton ne doit pas sortir du script). En http(s), tout ce qui
# précède « @ » part : « compte:secret@ » comme un jeton seul, « ghp_…@ ».
# Ailleurs, seul « compte:secret@ » part : « ssh://git-user@hôte » garde son compte.
remote_path() {
  local url=${1%/}
  url=${url%.git}
  if [[ $url =~ ^(https?://)[^/@]+@(.*)$ || $url =~ ^([a-z+]+://)[^/@:]+:[^/@]+@(.*)$ ]]; then
    url=${BASH_REMATCH[1]}${BASH_REMATCH[2]}
  fi
  printf '%s\n' "$url"
}

# section_for <chemin distant> : la section de la ligne « section » qui correspond, ou « ? ».
# Le motif (glob) est comparé à la fin du chemin, sur une frontière de segment ; le plus long gagne.
section_for() {
  local path=$1 best='?' best_len=0 pattern section
  while read -r pattern section; do
    [[ -n $section ]] || continue
    # shellcheck disable=SC2053  # motif volontairement non protégé : c'est un glob
    if [[ $path == $pattern || $path == *[/:]$pattern ]] && ((${#pattern} > best_len)); then
      best=$section
      best_len=${#pattern}
    fi
  done < <(setting section)
  printf '%s\n' "$best"
}

# --- Collecte ----------------------------------------------------------------

# seen_commits <journal> : les hash (8 caractères) déjà notés dans les marqueurs
# du bloc de la semaine. Le bloc commence à la ligne qui débute par HEADING_PREFIX
# et finit au titre de semaine suivant. Un marqueur va de « <!-- activity-report vu: »
# à « --> », même si un éditeur l'a replié sur plusieurs lignes.
seen_commits() {
  [[ -f $1 ]] || return 0
  awk -v prefix="$HEADING_PREFIX" '
    /^## Semaine / { in_block = (index($0, prefix) == 1); in_marker = 0 }
    in_block && /<!-- activity-report vu:/ { in_marker = 1 }
    in_block && in_marker {
      rest = $0
      while (match(rest, /commit:[0-9a-f]+/)) {
        if (RLENGTH == 15) print substr(rest, RSTART + 7, 8)
        rest = substr(rest, RSTART + RLENGTH)
      }
      if ($0 ~ /-->/) in_marker = 0
    }' "$1"
}

# repo_remote_path <dépôt> : chemin distant de origin, à défaut du premier
# distant, à défaut le nom du dossier.
repo_remote_path() {
  local repo=$1 url remote
  url=$(git -C "$repo" remote get-url origin 2>/dev/null || true)
  if [[ -z $url ]]; then
    remote=$(git -C "$repo" remote 2>/dev/null | head -n 1 || true)
    [[ -z $remote ]] || url=$(git -C "$repo" remote get-url "$remote" 2>/dev/null || true)
  fi
  if [[ -n $url ]]; then remote_path "$url"; else basename "$repo"; fi
}

collect() {
  require_settings
  week_bounds "${1:-}"

  local journal='' journal_repo='' value sep=$'\x1f'
  local -A authors=() seen=() seen_key=() listed=()
  local -a keys=() lines=()
  # Première ligne « journal » seulement (pas de « | head » : SIGPIPE sous pipefail).
  IFS= read -r journal < <(setting journal) || true
  if [[ -z $(setting author) ]]; then
    echo "Réglages incomplets : aucune ligne « author » dans $(settings_file)." >&2
    exit 2
  fi
  if [[ -z $(setting repos_dir) ]]; then
    echo "Réglages incomplets : aucune ligne « repos_dir » dans $(settings_file)." >&2
    exit 2
  fi
  while IFS= read -r value; do
    if [[ ! -d $value ]]; then
      echo "Dossier de dépôts introuvable : $value (ligne « repos_dir » de $(settings_file))." >&2
      exit 2
    fi
  done < <(setting repos_dir)
  # Le dépôt qui contient le journal n'est pas de l'activité à rapporter.
  # Dossier absent ou hors de git : la commande échoue, aucun dépôt n'est sauté.
  if [[ -n $journal ]]; then
    journal_repo=$(git -C "$(dirname "$journal")" rev-parse --show-toplevel 2>/dev/null || true)
  fi
  while IFS= read -r value; do authors[${value,,}]=1; done < <(setting author)
  while IFS= read -r value; do seen[$value]=1; done < <(seen_commits "$journal")

  printf 'week\t%s\t%s\t%s\n' "$ISO_WEEK" "$MONDAY" "$SUNDAY"
  printf 'heading\t%s\n' "$HEADING"

  local dir entry repo rpath refs hash day stamp mail ref subject key
  while IFS= read -r dir; do
    # Dépôts jusqu'à trois niveaux sous le dossier : leur entrée .git (dossier,
    # ou fichier pour un sous-module) est à quatre niveaux au plus.
    while IFS= read -r entry; do
      repo=${entry%/.git}
      if [[ -n $journal_repo && $(git -C "$repo" rev-parse --show-toplevel 2>/dev/null || true) == "$journal_repo" ]]; then
        continue
      fi
      rpath=$(repo_remote_path "$repo")
      printf 'repo\t%s\t%s\t%s\n' "$rpath" "$(section_for "$rpath")" "$repo"

      # --since porte sur la date de commit : borne large seulement. Le vrai
      # filtre est fait ici, sur la date d'auteur. Pas de --all : il lirait
      # aussi refs/stash.
      # HEAD en plus des branches : un commit fait en HEAD détachée (sous-module).
      # HEAD vient après les branches, sinon %S vaudrait « HEAD » au lieu du nom de branche.
      refs=(--branches --remotes)
      if git -C "$repo" rev-parse -q --verify HEAD >/dev/null 2>&1; then refs+=(HEAD); fi
      while IFS=$sep read -r hash day stamp mail ref subject; do
        [[ -n $mail && -n ${authors[${mail,,}]:-} ]] || continue
        [[ ! $day < $MONDAY && ! $day > $SUNDAY ]] || continue
        # Un commit rebasé, amendé ou repris ailleurs change de hash : auteur,
        # date d'auteur et sujet le désignent encore.
        key="${mail,,}$sep$stamp$sep$subject"
        # Déjà noté dans le journal sous l'un de ses hash : noté pour tous.
        if [[ -n ${seen[${hash:0:8}]:-} ]]; then seen_key[$key]=1; fi
        ref=${ref#refs/heads/}
        ref=${ref#refs/remotes/}
        keys+=("$key")
        lines+=("$(printf 'commit\t%s\t%s\t%s\t%s\t%s' \
          "$rpath" "${hash:0:8}" "$day" "$ref" "${subject//$'\t'/ }")")
      done < <(git -C "$repo" log "${refs[@]}" --no-merges --since="$SINCE" \
        --date=format-local:%Y-%m-%d --format="%H$sep%ad$sep%at$sep%ae$sep%S$sep%s" 2>/dev/null || true)
    done < <(find -H "$dir" -maxdepth 4 -name .git -prune -print 2>/dev/null | LC_ALL=C sort)
  done < <(setting repos_dir)
  # Sortie une fois tous les dépôts lus : un commit n'est écrit qu'une fois (le
  # premier hash vu), et pas du tout si le journal le note déjà.
  local i
  for i in "${!keys[@]}"; do
    key=${keys[$i]}
    [[ -z ${seen_key[$key]:-} && -z ${listed[$key]:-} ]] || continue
    listed[$key]=1
    printf '%s\n' "${lines[$i]}"
  done
}

# --- Test intégré ------------------------------------------------------------

FAILS=0

check() { # check <nom> <attendu> <obtenu>
  if [[ $2 != "$3" ]]; then
    echo "FAIL: $1 : attendu <$2>, obtenu <$3>"
    FAILS=$((FAILS + 1))
  fi
}

exit_code() { # exit_code <commande…> : écrit le code de sortie, sans arrêter le test
  if ("$@") >/dev/null 2>&1; then echo 0; else echo $?; fi
}

self_test_part1() {
  local tmp=$1
  export ACTIVITY_REPORT_SETTINGS="$tmp/part1.conf"
  printf '%s\n' \
    '# commentaire' \
    'repos_dir = ~/x' \
    'section = boutique project:btq' \
    'section   =   equipe/btq   project:btq_v2' \
    'section = intra project:intra_net' \
    'section = outils/* project:outils_lib' \
    'section = doc/* Divers' \
    $'section = equipe/doc/tech/all project:doc_tech\r' \
    > "$ACTIVITY_REPORT_SETTINGS"

  check 'setting repos_dir' "$HOME/x" "$(setting repos_dir)"
  check 'setting section, nombre' 6 "$(setting section | wc -l)"
  check 'remote_path sans .git ni barre' 'https://h/x/boutique' "$(remote_path 'https://h/x/boutique.git/')"
  check 'remote_path sans identifiants' 'https://h/x/y' "$(remote_path 'https://user:jeton@h/x/y.git')"
  check 'remote_path garde le compte ssh' 'ssh://git-user@h:2222/x/y' "$(remote_path 'ssh://git-user@h:2222/x/y.git')"
  check 'remote_path sans jeton seul' 'https://github.com/o/r' "$(remote_path 'https://ghp_jeton@github.com/o/r.git')"
  check 'remote_path sans jeton seul, http' 'http://h/o/r' "$(remote_path 'http://jeton@h/o/r')"
  check 'section boutique' 'project:btq' "$(section_for 'ssh://h/srv/git/boutique')"
  check 'section equipe/btq' 'project:btq_v2' "$(section_for 'ssh://forge/equipe/btq')"
  check 'section après deux-points' 'project:intra_net' "$(section_for 'depot:intra')"
  check 'section hors frontière de segment' '?' "$(section_for 'ssh://h/git/foointra')"
  check 'section avec *' 'project:outils_lib' "$(section_for 'ssh://h/git/outils/outils-lib')"
  check 'section, motif le plus long' 'project:doc_tech' "$(section_for 'ssh://h/git/equipe/doc/tech/all')"

  week_bounds 2026-W50
  check 'W50 lundi' '2026-12-07' "$MONDAY"
  check 'W50 dimanche' '2026-12-13' "$SUNDAY"
  check 'W50 titre' '## Semaine 50 (7/12/2026 - 11/12/2026)' "$HEADING"
  week_bounds 2026-12-13
  check 'date vers semaine' '2026-W50' "$ISO_WEEK"
  week_bounds 2026-W53
  check 'W53 lundi' '2026-12-28' "$MONDAY"
  check 'W53 titre' '## Semaine 53 (28/12/2026 - 1/01/2027)' "$HEADING"
  week_bounds 2026-W08
  check 'W08 lundi' '2026-02-16' "$MONDAY"
  check 'W08 titre' '## Semaine 8 (16/02/2026 - 20/02/2026)' "$HEADING"
  week_bounds
  check 'semaine par défaut' "$(date -d '7 days ago' +%G-W%V)" "$ISO_WEEK"
  check 'W54 refusée' 2 "$(exit_code week_bounds 2026-W54)"
  check 'abc refusé' 2 "$(exit_code week_bounds abc)"

  local err
  err=$(ACTIVITY_REPORT_SETTINGS=/nonexistent bash "$SELF" 2026-W50 2>&1 >/dev/null || true)
  check 'réglages absents, code' 2 "$(ACTIVITY_REPORT_SETTINGS=/nonexistent exit_code bash "$SELF" 2026-W50)"
  check 'réglages absents, message' 'oui' "$([[ $err == *'/nonexistent'* ]] && echo oui || echo non)"
}

self_test_part2() {
  local tmp=$1
  local root="$tmp/mes depots" r1
  r1="$root/r1"
  export TZ=Europe/Paris GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

  g() { git -c commit.gpgsign=false -c user.name=Test "$@"; }
  new_repo() { mkdir -p "$1" && git init -q -b essai "$1"; }
  mk() { # mk <dépôt> <sujet> <adresse> <date d'auteur> [<date de commit>]
    GIT_AUTHOR_DATE=$4 GIT_COMMITTER_DATE=${5:-$4} \
      g -C "$1" -c user.email="$3" commit -q --allow-empty -m "$2"
  }

  new_repo "$r1"
  git -C "$r1" remote add origin ssh://h/git/intra.git
  mk "$r1" dans moi@test 2026-12-09T10:00:00+01:00
  local dans8
  dans8=$(git -C "$r1" rev-parse HEAD | cut -c1-8)
  mk "$r1" hors moi@test 2026-12-02T10:00:00+01:00
  mk "$r1" autre autre@test 2026-12-09T11:00:00+01:00
  mk "$r1" rebase moi@test 2026-12-10T10:00:00+01:00 2026-12-24T10:00:00+01:00
  local neuf8 vieux8
  neuf8=$(git -C "$r1" rev-parse HEAD | cut -c1-8)
  mk "$r1" ancien moi@test 2026-12-03T10:00:00+01:00 2026-12-08T10:00:00+01:00
  mk "$r1" vu moi@test 2026-12-09T12:00:00+01:00
  local vu8
  vu8=$(git -C "$r1" rev-parse HEAD | cut -c1-8)
  mk "$r1" $'a\tb' MOI@test 2026-12-11T10:00:00+01:00
  mk "$r1" dimanche moi@test 2026-12-13T23:30:00+01:00
  mk "$r1" lundi moi@test 2026-12-14T00:10:00+01:00

  # Le même commit « rebase » sous un autre hash, resté sur une autre branche.
  git -C "$r1" checkout -q -b avant-rebase "$dans8"
  mk "$r1" rebase moi@test 2026-12-10T10:00:00+01:00 2026-12-10T10:00:00+01:00
  vieux8=$(git -C "$r1" rev-parse HEAD | cut -c1-8)
  # Un commit sans adresse d'auteur ne doit pas arrêter le script.
  GIT_AUTHOR_DATE=2026-12-09T09:00:00+01:00 GIT_COMMITTER_DATE=2026-12-09T09:00:00+01:00 \
    GIT_AUTHOR_EMAIL='' GIT_COMMITTER_EMAIL='' g -C "$r1" commit -q --allow-empty -m sans-adresse
  git -C "$r1" checkout -q essai

  git clone -q "$r1" "$root/r1 copie"
  git -C "$root/r1 copie" remote set-url origin ssh://h/git/intra.git

  echo x > "$r1/f"
  git -C "$r1" add f
  GIT_AUTHOR_DATE=2026-12-10T12:00:00+01:00 GIT_COMMITTER_DATE=2026-12-10T12:00:00+01:00 \
    g -C "$r1" -c user.email=moi@test stash -q

  new_repo "$root/vide"
  new_repo "$root/local"
  mk "$root/local" local-dans moi@test 2026-12-09T10:00:00+01:00
  git -C "$root/local" checkout -q --detach
  mk "$root/local" detache moi@test 2026-12-09T15:00:00+01:00
  new_repo "$root/amont"
  git -C "$root/amont" remote add upstream https://h/x/boutique.git
  new_repo "$root/notes"
  mk "$root/notes" notes-dans moi@test 2026-12-09T10:00:00+01:00

  printf '%s\n' \
    '# Rapport' '' \
    '## Semaine 50 (7/12/2026 - 11/12/2026) ' '' '- x' \
    '<!-- activity-report vu: redmine:1@2' "commit:$vu8-->" '' \
    '## Semaine 49 (30/11/2026 - 4/12/2026)' '' \
    "<!-- activity-report vu: commit:$dans8 -->" \
    > "$root/notes/journal.md"

  conf() { # conf <fichier> <journal>
    printf '%s\n' "repos_dir = $root" "journal = $2" 'author = moi@test' \
      'section = intra project:intra_net' 'section = boutique project:btq' > "$1"
  }
  conf "$tmp/p2.conf" "$root/notes/journal.md"
  conf "$tmp/p2-absent.conf" "$root/notes/absent.md"
  conf "$tmp/p2-nulle-part.conf" "$tmp/nulle part/journal.md"

  local out tab=$'\t'
  out=$(ACTIVITY_REPORT_SETTINGS="$tmp/p2.conf" bash "$SELF" 2026-W50)
  subjects() { awk -F'\t' '$1 == "commit" { print $6 }' | LC_ALL=C sort | paste -sd'|'; }
  has() { grep -qF -- "$1" <<< "$out" && echo oui || echo non; }

  check 'ligne 1' "week${tab}2026-W50${tab}2026-12-07${tab}2026-12-13" "$(sed -n 1p <<< "$out")"
  check 'ligne 2' "heading${tab}## Semaine 50 (7/12/2026 - 11/12/2026)" "$(sed -n 2p <<< "$out")"
  check 'sujets sortis' 'a b|dans|detache|dimanche|local-dans|rebase' "$(subjects <<< "$out")"
  check 'six champs par commit' '' "$(awk -F'\t' '$1 == "commit" && NF != 6' <<< "$out")"
  check 'r1 et sa copie, section' 2 "$(grep -c "^repo${tab}ssh://h/git/intra${tab}project:intra_net${tab}" <<< "$out")"
  check 'dépôt vide listé' oui "$(has "repo${tab}vide${tab}?${tab}")"
  check 'dépôt sans distant' oui "$(has "repo${tab}local${tab}?${tab}")"
  check 'distant autre que origin' oui "$(has "repo${tab}https://h/x/boutique${tab}project:btq${tab}")"
  check 'dépôt du journal sauté' non "$(has "$root/notes")"
  # « dimanche » n'est que sur essai (et sur origin/essai dans la copie) : pas de préfixe refs/.
  check 'branche de « dimanche »' essai "$(awk -F'\t' '$1 == "commit" && $6 == "dimanche" { sub(/^origin\//, "", $5); print $5 }' <<< "$out")"
  check 'hash de 8 caractères' "$dans8" "$(awk -F'\t' '$1 == "commit" && $6 == "dans" { print $3 }' <<< "$out")"
  check 'date du commit rebasé' 2026-12-10 "$(awk -F'\t' '$1 == "commit" && $6 == "rebase" { print $4 }' <<< "$out")"

  out=$(ACTIVITY_REPORT_SETTINGS="$tmp/p2-absent.conf" bash "$SELF" 2026-W50)
  check 'journal absent' 'a b|dans|detache|dimanche|local-dans|rebase|vu' "$(subjects <<< "$out")"
  { cat "$tmp/p2.conf"; echo "journal = $tmp/autre.md"; } > "$tmp/p2-deux-journaux.conf"
  out=$(ACTIVITY_REPORT_SETTINGS="$tmp/p2-deux-journaux.conf" bash "$SELF" 2026-W50 || true)
  check 'deux lignes journal : la première sert' 'a b|dans|detache|dimanche|local-dans|rebase' "$(subjects <<< "$out")"
  grep -v '^author' "$tmp/p2.conf" > "$tmp/p2-sans-auteur.conf"
  check 'aucune ligne author, code' 2 "$(ACTIVITY_REPORT_SETTINGS="$tmp/p2-sans-auteur.conf" exit_code bash "$SELF" 2026-W50)"
  sed "s#^repos_dir = .*#repos_dir = $tmp/absent#" "$tmp/p2.conf" > "$tmp/p2-sans-depots.conf"
  check 'repos_dir inexistant, code' 2 "$(ACTIVITY_REPORT_SETTINGS="$tmp/p2-sans-depots.conf" exit_code bash "$SELF" 2026-W50)"
  ln -s "$root" "$tmp/lien"
  sed "s#^repos_dir = .*#repos_dir = $tmp/lien#" "$tmp/p2.conf" > "$tmp/p2-lien.conf"
  out=$(ACTIVITY_REPORT_SETTINGS="$tmp/p2-lien.conf" bash "$SELF" 2026-W50)
  check 'repos_dir en lien symbolique' 'a b|dans|detache|dimanche|local-dans|rebase' "$(subjects <<< "$out")"

  # Relance après un rebase : un seul des deux hash du commit est dans le marqueur.
  local h8
  for h8 in "$vieux8" "$neuf8"; do
    printf '%s\n' '## Semaine 50 (7/12/2026 - 11/12/2026)' "<!-- activity-report vu: commit:$h8 -->" > "$root/notes/rebase.md"
    conf "$tmp/p2-rebase.conf" "$root/notes/rebase.md"
    out=$(ACTIVITY_REPORT_SETTINGS="$tmp/p2-rebase.conf" bash "$SELF" 2026-W50)
    check "commit rebasé déjà noté ($h8)" 'a b|dans|detache|dimanche|local-dans|vu' "$(subjects <<< "$out")"
  done

  out=$(ACTIVITY_REPORT_SETTINGS="$tmp/p2-nulle-part.conf" bash "$SELF" 2026-W50)
  check 'dossier du journal inexistant' 'a b|dans|detache|dimanche|local-dans|notes-dans|rebase|vu' "$(subjects <<< "$out")"
}

self_test() {
  local tmp
  tmp=$(mktemp -d)
  # shellcheck disable=SC2064
  trap "rm -rf '$tmp'" EXIT
  self_test_part1 "$tmp"
  self_test_part2 "$tmp"
  if ((FAILS > 0)); then
    echo "self-test : $FAILS échec(s)"
    exit 1
  fi
  echo 'self-test OK'
}

# --- Programme principal -----------------------------------------------------

SELF=$(realpath "${BASH_SOURCE[0]}")

case ${1:-} in
  --self-test) self_test ;;
  *) collect "${1:-}" ;;
esac
