#!/usr/bin/env python3
"""collect-remote.py : collecte Redmine, Forgejo et GitHub pour /activity-report.

Usage : collect-remote.py <lundi AAAA-MM-JJ> <dimanche AAAA-MM-JJ>
        collect-remote.py --self-test

Pour chaque source, écrit une ligne par événement du compte dans la semaine
(heure locale), champs séparés par une tabulation :

    <source> <marqueur> <AAAA-MM-JJ> <projet ou dépôt> <numéro> <titre> <événement> <adresse>

puis une ligne d'état :

    source <source> <ok | sans-acces | refuse | injoignable | erreur>

Avant les événements Redmine, si redmine_url est réglée et valide, avec ou sans
clé, une ligne donne l'adresse de base de Redmine, sans identifiants :

    base redmine <adresse>

« sans-acces » : aucun jeton dans les réglages pour cette source.
« refuse » : jeton refusé ou sans droit de lecture. « erreur » couvre aussi un
quota de requêtes épuisé : la source n'est alors jamais donnée pour complète.

Événements : pour Redmine, entrées de journal et tickets créés ; pour Forgejo et
GitHub, tickets et PR créés, commentaires, revues soumises, fusions, et commits
de la branche par défaut (marqueur « commit:<hash> », numéro vide).

Réglages lus : redmine_url, redmine_key, forgejo_url, forgejo_token,
github_token, ignore. Sans jeton Forgejo ou GitHub dans les réglages, le script
prend celui du serveur MCP correspondant de Claude Code (~/.claude.json). Le script ne fait que des requêtes GET et n'affiche
jamais un jeton, ni les identifiants qu'une adresse peut contenir
(« https://compte:secret@hôte »).

Codes de sortie : 0 même si une source manque (voir sa ligne d'état),
2 réglages absents ou arguments invalides.
"""
import base64
import http.client
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, unquote, urlencode, urlparse, urlsplit, urlunsplit


def die(code, message):
    print(message, file=sys.stderr)
    sys.exit(code)


class Unavailable(Exception):
    """Une source ne peut pas être lue : l'état à écrire, et le message pour l'utilisateur."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


# --- Réglages ----------------------------------------------------------------

SECRETS = ("redmine_key", "forgejo_token", "github_token")


def settings_file():
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.environ.get("ACTIVITY_REPORT_SETTINGS") or os.path.join(config, "activity-report", "settings.conf")


def read_settings():
    """Les réglages « clé = valeur » : pour chaque clé, la liste de ses valeurs."""
    path = settings_file()
    if not os.path.isfile(path):
        die(2, f"Réglages absents : {path}. Lancez /activity-report pour les créer.")
    settings = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            key, equal, value = line.partition("=")
            if equal and not key.lstrip().startswith("#") and value.strip():
                settings.setdefault(key.strip(), []).append(value.strip())
    addresses = sum((settings.get(key, []) for key in ("redmine_url", "forgejo_url", "github_api")), [])
    secret = any(key in settings for key in SECRETS) or "@" in "".join(addresses)
    if secret and os.stat(path).st_mode & 0o077:
        print(f"Attention : {path} contient un secret et reste lisible par d'autres comptes (chmod 600).",
              file=sys.stderr)
    return settings


def first(settings, key):
    return settings.get(key, [""])[0]


def mcp_access(word):
    """L'adresse et le jeton du serveur MCP de Claude Code dont le nom ou la
    commande contient « word » (~/.claude.json), pour ne pas recopier un jeton
    déjà confié à Claude Code. Rend ("", "") si rien n'est trouvé."""
    path = os.environ.get("ACTIVITY_REPORT_CLAUDE_JSON") or os.path.expanduser("~/.claude.json")
    try:
        with open(path, encoding="utf-8") as handle:
            config = json.load(handle)
    except (OSError, ValueError):
        return "", ""
    scopes = [config.get("mcpServers")] + [project.get("mcpServers") for project in (config.get("projects") or {}).values()]
    for servers in scopes:
        for name, server in (servers or {}).items():
            args, env = server.get("args") or [], server.get("env") or {}
            if word not in f"{name} {server.get('command', '')} {server.get('url', '')}".lower():
                continue
            url = args[args.index("--url") + 1] if "--url" in args[:-1] else ""
            token = next((value for key, value in env.items() if key.endswith("ACCESS_TOKEN")), "")
            # « Bearer xxx » ou « token xxx » : seul le dernier mot est le jeton.
            token = token or ((server.get("headers") or {}).get("Authorization", "").split() or [""])[-1]
            if token:
                return url, token
    return "", ""


# --- Outils communs ----------------------------------------------------------

class Api:
    def __init__(self, url, headers, setting, path=""):
        """L'adresse peut porter des identifiants (« https://compte:secret@hôte ») :
        ils partent en en-tête d'authentification et quittent l'adresse, qui peut
        alors figurer dans un message sans rien exposer."""
        self.headers = {"Accept": "application/json", "User-Agent": "activity-report", **headers}
        try:
            parts = urlsplit(url)
            host = parts.hostname + (f":{parts.port}" if parts.port else "")
        except (ValueError, TypeError):
            raise Unavailable("erreur", f"Adresse invalide : vérifiez {setting} dans {settings_file()}.") from None
        if parts.username and "Authorization" not in headers:
            login = f"{unquote(parts.username)}:{unquote(parts.password or '')}"
            self.headers["Authorization"] = "Basic " + base64.b64encode(login.encode()).decode()
        # La barre finale part après la requête et le fragment, pour ne pas survivre devant eux.
        self.url = urlunsplit((parts.scheme, host, parts.path.rstrip("/") + path, "", ""))
        self.setting = setting

    def get(self, path, **params):
        """Une requête GET ; rend le JSON. Toute réponse d'erreur lève Unavailable :
        à utiliser pour ce dont la collecte dépend (le compte, une liste, une recherche)."""
        return self.request(path, params, tolerant=False)

    def find(self, path, **params):
        """Comme get, mais rend None si cet objet-là n'existe pas ou n'est pas lisible
        (403, 404, 409 pour un dépôt vide, 422). Un quota épuisé lève toujours
        Unavailable : une collecte tronquée ne doit jamais passer pour complète."""
        return self.request(path, params, tolerant=True)

    def request(self, path, params, tolerant):
        query = "?" + urlencode(params) if params else ""
        request = urllib.request.Request(self.url + path + query, headers=self.headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise Unavailable("refuse", f"Accès refusé par {self.url} (HTTP 401) : vérifiez {self.setting} "
                                            f"dans {settings_file()}.") from None
            limited = error.headers.get("X-RateLimit-Remaining") == "0" or error.headers.get("Retry-After")
            if error.code == 429 or (error.code == 403 and limited):
                raise Unavailable("erreur", f"Quota de requêtes épuisé sur {self.url} : relancez plus tard.") from None
            if tolerant and error.code in (403, 404, 409, 422):
                return None
            if error.code == 403:
                raise Unavailable("refuse", f"Accès refusé par {self.url} (HTTP 403) pour {path} : vérifiez les droits "
                                            f"de {self.setting} dans {settings_file()}.") from None
            raise Unavailable("erreur", f"{self.url} a répondu HTTP {error.code} pour {path}.") from None
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as error:
            # Le nom de l'erreur seulement : son texte peut reprendre l'adresse d'origine.
            raise Unavailable("injoignable", f"Injoignable : {self.url} ({type(error).__name__}).") from None


def paged(fetch, path, size_name, size, short_ends=False, **params):
    """Les éléments d'une liste, page après page, jusqu'à une page vide ou répétée
    (serveur qui ignore « page »). fetch est api.get (liste dont la collecte dépend)
    ou api.find (liste qui peut manquer). short_ends : une page incomplète est la
    dernière ; à ne pas activer si le serveur peut plafonner la taille de page."""
    page, previous = 1, None
    while True:
        items = fetch(path, page=page, **{size_name: size}, **params) or []
        if not items or items == previous:
            return
        yield from items
        if short_ends and len(items) < size:
            return
        page, previous = page + 1, items


def local(stamp):
    """Une date d'API, en heure locale."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()


def short(value, size=60):
    text = " ".join(str(value).split())
    return text if len(text) <= size else text[:size] + "…"


class Week:
    def __init__(self, monday, sunday):
        self.monday, self.sunday = monday, sunday
        # Les API filtrent en UTC, et « mis à jour » est la date de la dernière
        # modification, par n'importe qui : on demande depuis la veille du lundi,
        # sans borne de fin, et le tri exact se fait ici, en heure locale.
        self.before, self.after = monday - timedelta(days=1), sunday + timedelta(days=1)
        self.since = f"{self.before}T00:00:00Z"

    def has(self, stamp):
        return bool(stamp) and self.monday <= local(stamp).date() <= self.sunday


# --- Redmine -----------------------------------------------------------------

def describe(journal, issue, statuses):
    """Ce qu'une entrée de journal Redmine a changé, en une ligne."""
    fields = {str(field["id"]): field["name"] for field in issue.get("custom_fields", [])}
    assigned = issue.get("assigned_to") or {}
    parts = []
    for detail in journal.get("details", []):
        name, old, new = detail.get("name"), detail.get("old_value"), detail.get("new_value")
        label = name
        if detail.get("property") == "cf":
            label = fields.get(name, f"champ {name}")
        elif name == "status_id":
            label, old, new = "statut", statuses.get(old, old), statuses.get(new, new)
        elif name == "assigned_to_id":
            label = "affecté à"
            # Redmine ne donne que des numéros ; seul le nom de l'assigné actuel est connu.
            old, new = (assigned.get("name") if value == str(assigned.get("id")) else value and f"#{value}"
                        for value in (old, new))
        elif name == "done_ratio":
            label = "avancement"
        new = "aucun" if new in (None, "") else short(new)
        parts.append(f"{label} : {new}" if old in (None, "") else f"{label} : {short(old)} → {new}")
    if journal.get("notes"):
        parts.append("note : " + short(journal["notes"], 300))
    return " ; ".join(parts) or "modification"


def redmine(settings, week):
    url, key = first(settings, "redmine_url"), first(settings, "redmine_key")
    api = Api(url, {"X-Redmine-API-Key": key} if key else {}, "redmine_key" if key else "redmine_url") if url else None
    if key and not url:
        raise Unavailable("sans-acces", f"Redmine : redmine_key est réglée, mais redmine_url manque dans {settings_file()}.")
    if api:
        # Sert aux liens des tickets cités par un commit ; api.url est déjà sans identifiants.
        print("base", "redmine", api.url, sep="\t")
    if not api or not (key or "Authorization" in api.headers):
        raise Unavailable("sans-acces", f"Redmine : ni redmine_key ni identifiants dans {settings_file()}.")
    me = api.get("/users/current.json")["user"]["id"]
    statuses = {str(status["id"]): status["name"]
                for status in (api.find("/issue_statuses.json") or {}).get("issue_statuses", [])}

    def issues(**params):
        offset = 0
        while True:
            page = api.get("/issues.json", limit=100, offset=offset, status_id="*", **params)
            yield from page.get("issues", [])
            offset += len(page.get("issues", []))
            if not page.get("issues") or offset >= page.get("total_count", 0):
                return

    found = []
    for issue in issues(author_id="me", created_on=f"><{week.before}|{week.after}"):
        if issue["author"]["id"] == me and week.has(issue["created_on"]):
            found.append((issue["created_on"], "new", issue, "création du ticket"))
    for listed in list(issues(updated_by="me", updated_on=f">={week.before}")):
        issue = (api.find(f"/issues/{listed['id']}.json", include="journals") or {}).get("issue")
        for journal in (issue or {}).get("journals", []):
            # Une entrée d'un compte supprimé peut ne pas avoir de « user ».
            if (journal.get("user") or {}).get("id") == me and week.has(journal["created_on"]):
                found.append((journal["created_on"], journal["id"], issue, describe(journal, issue, statuses)))

    projects, events = {}, []
    for stamp, tag, issue, what in found:
        number = issue["project"]["id"]
        if number not in projects:
            project = api.find(f"/projects/{number}.json")
            projects[number] = project["project"]["identifier"] if project else f"?{number}"
        events.append((local(stamp), f"redmine:{issue['id']}@{tag}", projects[number], issue["id"],
                       issue["subject"], what, f"{api.url}/issues/{issue['id']}"))
    return events


# --- Forgejo et GitHub -------------------------------------------------------

# États d'une revue réellement soumise, chez Forgejo puis chez GitHub. Une demande de
# revue (REQUEST_REVIEW) porte le nom du relecteur demandé, pas celui de son auteur.
SUBMITTED = {"APPROVED", "REQUEST_CHANGES", "COMMENT", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED"}


def ticket_events(api, listing, base, prefix, repo, issue, me, week):
    """Les événements du compte sur un ticket ou une PR : création, commentaires,
    revues, fusion. Forgejo et GitHub nomment ces champs de la même façon.
    listing(chemin, **paramètres) parcourt une liste paginée de la source."""
    number, pull = issue["number"], issue.get("pull_request")
    found = []
    if (issue.get("user") or {}).get("login") == me and week.has(issue["created_at"]):
        found.append((issue["created_at"], "new", "création de la PR" if pull else "création du ticket",
                      issue["html_url"]))
    for comment in listing(f"{base}/issues/{number}/comments", since=week.since):
        if (comment.get("user") or {}).get("login") == me and week.has(comment["created_at"]):
            body = " : " + short(comment["body"], 300) if comment.get("body") else ""
            found.append((comment["created_at"], f"c{comment['id']}", "commentaire" + body,
                          comment.get("html_url") or issue["html_url"]))
    if pull:
        for review in listing(f"{base}/pulls/{number}/reviews"):
            mine = (review.get("user") or {}).get("login") == me and review.get("state") in SUBMITTED
            if mine and week.has(review.get("submitted_at")):
                body = " ; " + short(review["body"], 300) if review.get("body") else ""
                found.append((review["submitted_at"], f"r{review['id']}", f"revue : {review['state']}{body}",
                              review.get("html_url") or issue["html_url"]))
        # Une fusion n'est rapportée que si c'est le compte qui a fusionné.
        if week.has(pull.get("merged_at")):
            merged_by = (api.find(f"{base}/pulls/{number}") or {}).get("merged_by") or {}
            if merged_by.get("login") == me:
                found.append((pull["merged_at"], "merged", "fusion de la PR", issue["html_url"]))
    # Qui a clos un ticket n'est pas connu : la clôture n'est qu'une mention, sans auteur.
    closed = ""
    if week.has(issue.get("closed_at")) and not (pull or {}).get("merged_at"):
        closed = f" [clos le {local(issue['closed_at']).date()}]"
    return [(local(stamp), f"{prefix}:{repo}#{number}@{tag}", repo, number, issue["title"], what + closed, link)
            for stamp, tag, what, link in found]


def forgejo(settings, week):
    mcp_url, mcp_token = mcp_access("forgejo")
    url = first(settings, "forgejo_url") or mcp_url
    token = first(settings, "forgejo_token") or mcp_token
    if token and not url:
        raise Unavailable("sans-acces", f"Forgejo : un jeton est connu, mais forgejo_url manque dans {settings_file()}.")
    if not url or not token:
        raise Unavailable("sans-acces", f"Forgejo : ni forgejo_token dans {settings_file()}, "
                                        "ni serveur MCP forgejo dans ~/.claude.json.")
    api = Api(url, {"Authorization": f"token {token}"}, "forgejo_token", "/api/v1")
    me = api.get("/user")["login"]
    authors = {value.lower() for value in settings.get("author", [])}

    def pages(path, **params):
        # Le serveur peut plafonner la taille de page sous 50 : seule une page vide arrête.
        return paged(api.find, path, "limit", 50, **params)

    def commits(name):
        """Les commits du compte sur la branche par défaut du dépôt : ceux d'un dépôt
        sans copie locale ne sont vus nulle part ailleurs. Un dépôt vide répond 409."""
        for commit in pages(f"/repos/{name}/commits", since=week.since, stat="false",
                            verification="false", files="false"):
            detail = commit.get("commit") or {}
            author, committer = detail.get("author") or {}, detail.get("committer") or {}
            # Du plus récent au plus ancien : si le serveur ignore « since », on s'arrête ici.
            if committer.get("date") and local(committer["date"]).date() < week.before:
                return
            mine = ((commit.get("author") or {}).get("login") == me
                    or (author.get("email") or "").lower() in authors)
            if mine and len(commit.get("parents") or []) <= 1 and week.has(author.get("date")):
                yield (local(author["date"]), f"commit:{commit['sha'][:8]}", name, "",
                       (detail.get("message") or "").split("\n")[0], "commit", commit.get("html_url") or "")

    events = []
    for repo in list(paged(api.get, "/user/repos", "limit", 50)):
        name = repo["full_name"]
        events += commits(name)
        for issue in list(pages(f"/repos/{name}/issues", state="all", since=week.since)):
            events += ticket_events(api, pages, f"/repos/{name}", "forgejo", name, issue, me, week)
    return events


def github(settings, week):
    token = first(settings, "github_token") or mcp_access("github")[1]
    if not token:
        raise Unavailable("sans-acces", f"GitHub : ni github_token dans {settings_file()}, "
                                        "ni serveur MCP github dans ~/.claude.json.")
    api = Api(first(settings, "github_api") or "https://api.github.com",
              {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}, "github_token")
    me = api.get("/user")["login"]
    ignored = {value.lower() for value in settings.get("ignore", [])}

    def is_ignored(repo):
        return repo.lower() in ignored or repo.lower().split("/")[-1] in ignored

    def search(kind, query, required=True):
        # required=False : recherche de complément, qu'un propriétaire illisible ne doit pas faire échouer.
        page, got = 1, 0
        while True:
            result = (api.get if required else api.find)(f"/search/{kind}", q=query, per_page=100, page=page) or {}
            items = result.get("items", [])
            yield from items
            got, page = got + len(items), page + 1
            if not items or got >= result.get("total_count", 0):
                return

    events, owners = [], {me}
    # La recherche de commits ne couvre que la branche par défaut de chaque dépôt.
    for commit in search("commits", f"author:{me} merge:false author-date:{week.before}..{week.after}"):
        repo, stamp = commit["repository"]["full_name"], commit["commit"]["author"]["date"]
        if is_ignored(repo) or not week.has(stamp):
            continue
        owners.add(repo.split("/")[0])
        events.append((local(stamp), f"commit:{commit['sha'][:8]}", repo, "",
                       commit["commit"]["message"].split("\n")[0], "commit", commit["html_url"]))
    # « involves » ne voit pas une PR fusionnée sans y écrire : on cherche aussi les
    # PR fusionnées chez chaque propriétaire où le compte a poussé.
    # La date de fusion ne change plus : cette recherche-là se borne à la semaine.
    found = {}
    queries = [(f"involves:{me} updated:>={week.before}", True)]
    queries += [(f"is:pr is:merged merged:{week.before}..{week.after} user:{owner}", False) for owner in sorted(owners)]
    for query, required in queries:
        for item in search("issues", query, required):
            repo = item["repository_url"].split("/repos/")[-1]
            found.setdefault((repo, item["number"]), item)

    def pages(path, **params):
        return paged(api.find, path, "per_page", 100, short_ends=True, **params)

    for (repo, _), item in sorted(found.items()):
        if not is_ignored(repo):
            events += ticket_events(api, pages, f"/repos/{repo}", "github", repo, item, me, week)
    return events



# --- Programme principal -----------------------------------------------------

def main(args):
    try:
        monday, sunday = (date.fromisoformat(arg) for arg in args)
    except ValueError:
        die(2, "Usage : collect-remote.py <lundi AAAA-MM-JJ> <dimanche AAAA-MM-JJ>")
    settings = read_settings()
    week = Week(monday, sunday)
    for name, collect in (("redmine", redmine), ("forgejo", forgejo), ("github", github)):
        try:
            events = collect(settings, week)
        except Unavailable as problem:
            print(problem, file=sys.stderr)
            print("source", name, problem.status, sep="\t")
            continue
        for when, marker, container, number, title, what, link in sorted(events, key=lambda event: event[:2]):
            print(name, marker, when.date(), container, number, short(title, 200), what, link, sep="\t")
        print("source", name, "ok", sep="\t")


# --- Test intégré ------------------------------------------------------------

def fake_servers():
    """Un faux Redmine, un faux Forgejo et un faux GitHub sur le même port local."""
    def journal(jid, user, when, details=(), notes=""):
        return {"id": jid, "user": {"id": user}, "created_on": when,
                "details": list(details), "notes": notes}

    redmine_issues = {
        100: {"id": 100, "subject": "[production] Cron", "project": {"id": 1, "name": "BTQ"},
              "author": {"id": 7}, "created_on": "2026-11-01T10:00:00Z",
              "assigned_to": {"id": 8, "name": "Camille D"},
              "custom_fields": [{"id": 14, "name": "Réviseur", "value": "8"}],
              "journals": [
                  journal(9001, 5, "2026-12-09T22:10:00Z",
                          [{"property": "attr", "name": "status_id", "old_value": "1", "new_value": "5"}]),
                  journal(9002, 7, "2026-12-09T12:00:00Z", notes="d'un autre compte"),
                  journal(9003, 5, "2026-12-06T20:47:00Z", notes="dimanche d'avant"),
                  journal(9004, 5, "2026-12-13T22:30:00Z",
                          [{"property": "attr", "name": "assigned_to_id", "old_value": None, "new_value": "8"},
                           {"property": "cf", "name": "14", "old_value": "5", "new_value": "x" * 500}],
                          notes="Bonjour\n\tligne deux"),
                  journal(9005, 5, "2026-12-13T23:10:00Z", notes="lundi suivant"),
                  {"id": 9006, "created_on": "2026-12-09T12:00:00Z", "details": [], "notes": "compte supprimé"},
              ]},
        101: {"id": 101, "subject": "Sans moi", "project": {"id": 1, "name": "BTQ"},
              "author": {"id": 7}, "created_on": "2026-11-01T10:00:00Z",
              "journals": [journal(9100, 7, "2026-12-09T12:00:00Z", notes="un autre")]},
        102: {"id": 102, "subject": "Nouveau ticket", "project": {"id": 2, "name": "Fermé"},
              "author": {"id": 5}, "created_on": "2026-12-09T10:00:00Z", "journals": []},
        103: {"id": 103, "subject": "Créé avant", "project": {"id": 1, "name": "BTQ"},
              "author": {"id": 5}, "created_on": "2026-12-06T22:30:00Z", "journals": []},
    }

    def ticket(base, number, title, user, created, closed=None, pull=None, path="issues"):
        return {"number": number, "title": title, "user": {"login": user}, "created_at": created,
                "closed_at": closed, "pull_request": pull, "html_url": f"{base}/{path}/{number}"}

    def comment(cid, user, when, body, link):
        return {"id": cid, "user": {"login": user}, "created_at": when, "body": body,
                "html_url": f"{link}#issuecomment-{cid}"}

    fj = "https://forgejo.test/equipe/btq"
    forgejo_issues = [
        ticket(fj, 21, "POC calendrier", "ABC", "2026-12-07T09:00:00Z"),
        ticket(fj, 12, "Boucle de relecture", "ABC", "2026-11-19T09:00:00Z", closed="2026-12-09T22:00:00Z"),
        ticket(fj, 23, "POC appli", "LMN", "2026-12-10T08:00:00Z", path="pulls",
               pull={"merged": True, "merged_at": "2026-12-14T08:00:00Z"}),
        ticket(fj, 24, "Autre PR", "LMN", "2026-12-10T08:00:00Z", path="pulls", closed="2026-12-11T12:00:00Z",
               pull={"merged": True, "merged_at": "2026-12-11T12:00:00Z"}),
        ticket(fj, 25, "Clos par un autre", "LMN", "2026-12-01T08:00:00Z", closed="2026-12-10T10:00:00Z"),
        ticket(fj, 26, "Fusionnée par un autre", "LMN", "2026-12-10T08:00:00Z", path="pulls",
               pull={"merged": True, "merged_at": "2026-12-11T12:00:00Z"}),
    ]
    forgejo_data = {
        "/api/v1/repos/equipe/btq/issues/21/comments": [comment(302, "LMN", "2026-12-10T10:00:00Z", "poussé", f"{fj}/issues/21"),
                                                      comment(303, "ABC", "2026-12-10T11:00:00Z", None, f"{fj}/issues/21")],
        "/api/v1/repos/equipe/btq/issues/12/comments": [comment(301, "ABC", "2026-12-09T21:30:00Z", "voir le wiki", f"{fj}/issues/12")],
        "/api/v1/repos/equipe/btq/issues/23/comments": [comment(304, "ABC", "2026-12-10T15:00:00Z", "revue roborev\nverdict Fail", f"{fj}/pulls/23")],
        # Servies par pages de deux : la revue du compte est en seconde page.
        "/api/v1/repos/equipe/btq/pulls/23/reviews": [
            {"id": 402, "user": {"login": "LMN"}, "state": "APPROVED", "submitted_at": "2026-12-11T11:00:00Z", "body": ""},
            {"id": 403, "user": {"login": "ABC"}, "state": "PENDING", "submitted_at": "2026-12-11T10:30:00Z", "body": "brouillon"},
            # Demande de revue faite par un collègue : « user » est le relecteur demandé.
            {"id": 404, "user": {"login": "ABC"}, "state": "REQUEST_REVIEW", "submitted_at": "2026-12-11T09:00:00Z", "body": ""},
            {"id": 401, "user": {"login": "ABC"}, "state": "REQUEST_CHANGES", "submitted_at": "2026-12-11T10:00:00Z", "body": ""}],
        "/api/v1/repos/equipe/btq/pulls/24": {"merged_by": {"login": "ABC"}},
        "/api/v1/repos/equipe/btq/pulls/26": {"merged_by": {"login": "LMN"}},
    }

    def fcommit(sha, login, email, when, message, parents=1, committed=None):
        return {"sha": sha * 5, "html_url": f"{fj}/commit/{sha * 5}", "author": {"login": login} if login else None,
                "commit": {"message": message, "author": {"email": email, "date": when},
                           "committer": {"date": committed or when}},
                "parents": [{}] * parents}

    forgejo_commits = [
        fcommit("88888888", "ABC", "abc@test", "2026-12-14T00:10:00+01:00", "lundi suivant"),
        fcommit("99999999", "ABC", "abc@test", "2026-12-09T10:00:00+01:00", "Merge branch x", parents=2),
        fcommit("ffffffff", None, "Moi@Test", "2026-12-09T09:00:00+01:00", "par adresse d'auteur"),
        fcommit("eeeeeeee", "LMN", "lmn@test", "2026-12-08T11:00:00+01:00", "d'un autre"),
        fcommit("dddddddd", "ABC", "abc@test", "2026-12-08T10:00:00+01:00", "docs: en ligne\n\ncorps"),
        # Serveur qui ignore « since » : on s'arrête au premier commit antérieur à la semaine.
        fcommit("66666666", "ABC", "abc@test", "2026-11-01T10:00:00+01:00", "ancien"),
    ]
    forgejo_commits_page2 = [fcommit("77777777", "ABC", "abc@test", "2026-12-08T12:00:00+01:00", "jamais demandé")]

    gh = "https://github.test/o/compte"

    def commit(sha, repo, when, message):
        return {"sha": sha * 5, "commit": {"author": {"date": when}, "message": message},
                "repository": {"full_name": repo}, "html_url": f"https://github.test/{repo}/commit/{sha * 5}"}

    github_commits = [
        commit("bbbbbbbb", "o/perso", "2026-12-08T10:00:00+01:00", "ignoré"),
        commit("cccccccc", "autre/x", "2026-12-14T00:10:00+01:00", "lundi suivant"),
        commit("aaaaaaaa", "o/compte", "2026-12-08T10:00:00+01:00", "feat: un\n\ncorps"),
    ]
    github_issue = {**ticket(gh, 5, "Un ticket", "moi", "2026-12-09T10:00:00Z"),
                    "repository_url": "https://api.github.test/repos/o/compte"}
    github_perso = {**ticket("https://github.test/o/perso", 9, "Perso", "moi", "2026-12-09T10:00:00Z"),
                    "repository_url": "https://api.github.test/repos/o/perso"}
    github_merged = {**ticket(gh, 7, "Une PR", "autre", "2026-12-10T10:00:00Z", path="pull",
                              pull={"merged_at": "2026-12-11T15:00:00Z"}),
                     "repository_url": "https://api.github.test/repos/o/compte"}
    github_data = {
        # Cent commentaires d'un autre d'abord : celui du compte est en seconde page.
        "/repos/o/compte/issues/5/comments": [comment(1000 + i, "autre", "2026-12-10T09:00:00Z", "bruit", f"{gh}/issues/5")
                                              for i in range(100)]
                                             + [comment(900, "moi", "2026-12-10T10:00:00Z", "ok", f"{gh}/issues/5"),
                                                comment(901, "autre", "2026-12-10T11:00:00Z", "non", f"{gh}/issues/5")],
        "/repos/o/compte/issues/7/comments": [],
        "/repos/o/compte/pulls/7/reviews": [],
        "/repos/o/compte/pulls/7": {"merged_by": {"login": "moi"}},
    }
    seen = {"paths": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body=None, headers=()):
            data = json.dumps({} if body is None else body).encode()
            self.send_response(status)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlparse(self.path)
            query = {key: values[0] for key, values in parse_qs(url.query).items()}
            seen["paths"].append(self.path)
            auth, path = self.headers.get("Authorization"), url.path
            if path.startswith("/api/v1/"):
                if auth == "token jeton-403":  # jeton valide, sans droit de lecture
                    return self.reply(403)
                return self.forgejo(path, query) if auth == "token jeton-f" else self.reply(401)
            if path == "/user" or path.startswith(("/search/", "/repos/")):
                if auth == "Bearer jeton-quota" and path != "/user":
                    return self.reply(403, {"message": "API rate limit exceeded"}, [("X-RateLimit-Remaining", "0")])
                return self.github(path, query) if auth in ("Bearer jeton-g", "Bearer jeton-quota") else self.reply(401)
            basic = "Basic " + base64.b64encode(b"moi:s3cret").decode()
            if self.headers.get("X-Redmine-API-Key") != "bonne-cle" and auth != basic:
                return self.reply(401)
            return self.redmine(path, query)

        def redmine(self, path, query):
            if path == "/users/current.json":
                return self.reply(200, {"user": {"id": 5, "login": "moi"}})
            if path == "/issue_statuses.json":
                return self.reply(200, {"issue_statuses": [
                    {"id": 1, "name": "Nouveau"}, {"id": 5, "name": "Rejeté"}]})
            if path == "/issues.json":
                # Les tickets porteurs d'événements sont en seconde page.
                ids = [103, 102] if "author_id" in query else [101, 100]
                offset = int(query.get("offset", "0"))
                page = [{k: v for k, v in redmine_issues[i].items() if k != "journals"} for i in ids[offset:offset + 1]]
                return self.reply(200, {"issues": page, "total_count": len(ids), "offset": offset, "limit": 1})
            if path.startswith("/issues/"):
                return self.reply(200, {"issue": redmine_issues[int(path.split("/")[2].split(".")[0])]})
            if path == "/projects/1.json":
                return self.reply(200, {"project": {"id": 1, "identifier": "btq"}})
            return self.reply(403)

        def forgejo(self, path, query):
            page = int(query.get("page", "1"))
            if path == "/api/v1/user":
                return self.reply(200, {"login": "ABC", "id": 2})
            if path == "/api/v1/user/repos":
                # Le dépôt utile est en seconde page.
                return self.reply(200, [[{"full_name": "equipe/vide"}], [{"full_name": "equipe/btq"}]][page - 1:page][0]
                                  if page <= 2 else [])
            if path == "/api/v1/repos/equipe/btq/issues":
                if query.get("state") != "all" or "since" not in query:
                    return self.reply(200, [])
                return self.reply(200, forgejo_issues if page == 1 else [])
            if path == "/api/v1/repos/equipe/vide/issues":
                return self.reply(200, [])
            if path == "/api/v1/repos/equipe/vide/commits":
                return self.reply(409, {"message": "Git Repository is empty."})
            if path == "/api/v1/repos/equipe/btq/commits":
                return self.reply(200, [forgejo_commits, forgejo_commits_page2][page - 1] if page <= 2 else [])
            if path.endswith("/reviews"):
                return self.reply(200, forgejo_data.get(path, [])[(page - 1) * 2:page * 2])
            return self.reply(200, forgejo_data.get(path, []))

        def github(self, path, query):
            page = int(query.get("page", "1"))
            if path == "/user":
                return self.reply(200, {"login": "moi"})
            if path == "/search/commits":
                if "author:moi" not in query["q"] or "merge:false" not in query["q"]:
                    return self.reply(200, {"total_count": 0, "items": []})
                # Le commit utile est en seconde page.
                items = [github_commits[:2], github_commits[2:]][page - 1] if page <= 2 else []
                return self.reply(200, {"total_count": 3, "items": items})
            if path == "/search/issues":
                if page > 1:
                    return self.reply(200, {"total_count": 2, "items": []})
                if "involves:moi" in query["q"]:
                    return self.reply(200, {"total_count": 2, "items": [github_issue, github_perso]})
                bounded = "merged:2026-12-06..2026-12-14" in query["q"].split()
                if "is:merged" in query["q"] and "user:o" in query["q"].split() and bounded:
                    return self.reply(200, {"total_count": 1, "items": [github_merged]})
                return self.reply(200, {"total_count": 0, "items": []})
            if path not in github_data:
                return self.reply(404)
            data = github_data[path]
            return self.reply(200, data[(page - 1) * 100:page * 100] if isinstance(data, list) else data)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


def self_test():
    import contextlib
    import io
    import tempfile

    os.environ["TZ"] = "Europe/Paris"
    time.tzset()
    os.environ["ACTIVITY_REPORT_CLAUDE_JSON"] = "/nonexistent"
    server, seen = fake_servers()
    url = f"http://127.0.0.1:{server.server_port}"
    fails = []

    def check(name, expected, got):
        if expected != got:
            fails.append(f"FAIL: {name} : attendu <{expected}>, obtenu <{got}>")

    def run(settings, *args):
        """Lance main() avec ces réglages ; rend (code, stdout, stderr)."""
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as handle:
            handle.write(settings)
        os.chmod(handle.name, 0o600)
        os.environ["ACTIVITY_REPORT_SETTINGS"] = handle.name
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                main(list(args or ("2026-12-07", "2026-12-13")))
            except SystemExit as stop:
                code = stop.code or 0
            except Exception as error:
                code, _ = 4, err.write(type(error).__name__)
        os.unlink(handle.name)
        return code, out.getvalue(), err.getvalue()

    def block(out, name):
        return "".join(line + "\n" for line in out.splitlines() if line.split("\t")[0] == name
                       or line.startswith(f"source\t{name}\t"))

    def has_base(out, value=None):
        lines = [line for line in out.splitlines() if line.startswith("base\t")]
        return lines == [f"base\tredmine\t{value}"] if value else bool(lines)

    redmine_conf = f"redmine_url = {url}/\nredmine_key = bonne-cle\n"
    forgejo_conf = f"forgejo_url = {url}\nforgejo_token = jeton-f\n"
    github_conf = f"github_api = {url}\ngithub_token = jeton-g\nignore = perso\n"
    code, out, err = run(redmine_conf + forgejo_conf + github_conf)
    check("code de sortie", 0, code)
    check("rien sur stderr", "", err)
    redmine_out = "\n".join([
        f"redmine\tredmine:102@new\t2026-12-09\t?2\t102\tNouveau ticket\tcréation du ticket\t{url}/issues/102",
        f"redmine\tredmine:100@9001\t2026-12-09\tbtq\t100\t[production] Cron\tstatut : Nouveau → Rejeté\t{url}/issues/100",
        "redmine\tredmine:100@9004\t2026-12-13\tbtq\t100\t[production] Cron\t"
        "affecté à : Camille D ; Réviseur : 5 → " + "x" * 60 + f"… ; note : Bonjour ligne deux\t{url}/issues/100",
        "source\tredmine\tok"]) + "\n"
    check("redmine", redmine_out, block(out, "redmine"))
    check("base : présente avec une clé, sans barre finale", True, has_base(out, url))
    fj = "https://forgejo.test/equipe/btq"
    forgejo_out = "\n".join([
        f"forgejo\tforgejo:equipe/btq#21@new\t2026-12-07\tequipe/btq\t21\tPOC calendrier\tcréation du ticket\t{fj}/issues/21",
        f"forgejo\tcommit:dddddddd\t2026-12-08\tequipe/btq\t\tdocs: en ligne\tcommit\t{fj}/commit/{'dddddddd' * 5}",
        f"forgejo\tforgejo:equipe/btq#12@c301\t2026-12-09\tequipe/btq\t12\tBoucle de relecture\t"
        f"commentaire : voir le wiki [clos le 2026-12-09]\t{fj}/issues/12#issuecomment-301",
        f"forgejo\tforgejo:equipe/btq#21@c303\t2026-12-10\tequipe/btq\t21\tPOC calendrier\tcommentaire\t{fj}/issues/21#issuecomment-303",
        f"forgejo\tforgejo:equipe/btq#23@c304\t2026-12-10\tequipe/btq\t23\tPOC appli\t"
        f"commentaire : revue roborev verdict Fail\t{fj}/pulls/23#issuecomment-304",
        f"forgejo\tforgejo:equipe/btq#23@r401\t2026-12-11\tequipe/btq\t23\tPOC appli\trevue : REQUEST_CHANGES\t{fj}/pulls/23",
        f"forgejo\tforgejo:equipe/btq#24@merged\t2026-12-11\tequipe/btq\t24\tAutre PR\tfusion de la PR\t{fj}/pulls/24",
        "source\tforgejo\tok"]) + "\n"
    check("forgejo", forgejo_out, block(out, "forgejo"))
    gh = "https://github.test/o/compte"
    github_out = "\n".join([
        f"github\tcommit:aaaaaaaa\t2026-12-08\to/compte\t\tfeat: un\tcommit\t{gh}/commit/{'aaaaaaaa' * 5}",
        f"github\tgithub:o/compte#5@new\t2026-12-09\to/compte\t5\tUn ticket\tcréation du ticket\t{gh}/issues/5",
        f"github\tgithub:o/compte#5@c900\t2026-12-10\to/compte\t5\tUn ticket\tcommentaire : ok\t{gh}/issues/5#issuecomment-900",
        f"github\tgithub:o/compte#7@merged\t2026-12-11\to/compte\t7\tUne PR\tfusion de la PR\t{gh}/pull/7",
        "source\tgithub\tok"]) + "\n"
    check("github", github_out, block(out, "github"))
    secrets = ("bonne-cle", "jeton-f", "jeton-g", "s3cret")
    check("aucun secret en sortie", False, any(secret in out + err for secret in secrets))
    check("aucun secret dans une adresse demandée", False,
          any(secret in path for secret in secrets for path in seen["paths"]))
    check("redmine : depuis la veille du lundi, sans borne de fin", True,
          any("updated_on=%3E%3D2026-12-06" in path for path in seen["paths"]))
    check("redmine : projet demandé une seule fois", 1,
          sum(path.startswith("/projects/1.json") for path in seen["paths"]))
    check("github : dépôt ignoré jamais interrogé", False, any("/repos/o/perso" in path for path in seen["paths"]))
    commits_asked = [path for path in seen["paths"] if path.startswith("/api/v1/repos/equipe/btq/commits")]
    check("forgejo : commits demandés depuis la veille du lundi", True,
          bool(commits_asked) and all("since=2026-12-06" in path for path in commits_asked))
    check("forgejo : commits, arrêt au premier commit antérieur", False, any("page=2" in path for path in commits_asked))
    check("github : PR fusionnées bornées à la semaine", True,
          any("merged%3A2026-12-06..2026-12-14" in path for path in seen["paths"]))

    # Un commit Forgejo sans compte lié est reconnu par une adresse « author » des réglages.
    code, out, err = run(forgejo_conf + "author = moi@test\n")
    check("forgejo : commit reconnu par l'adresse d'auteur", True, "\tcommit:ffffffff\t2026-12-09\t" in out)

    # Jeton sans droit (403 sur le compte) : la source est refusée, les autres sortent.
    code, out, err = run(redmine_conf + f"forgejo_url = {url}\nforgejo_token = jeton-403\n" + github_conf)
    check("403 sur le compte, code", 0, code)
    check("403 sur le compte, état", "source\tforgejo\trefuse\n", block(out, "forgejo"))
    check("403 sur le compte, les autres sources sortent", True,
          "source\tredmine\tok" in out and "source\tgithub\tok" in out)
    # Quota GitHub épuisé : jamais « ok » avec une collecte tronquée.
    code, out, err = run(f"github_api = {url}\ngithub_token = jeton-quota\n")
    check("quota GitHub, état", "source\tgithub\terreur\n", block(out, "github"))
    check("quota GitHub, message", True, "Quota" in err)
    # Clé Redmine refusée : le message nomme la clé, pas l'adresse.
    code, out, err = run(f"redmine_url = {url}\nredmine_key = mauvaise\n")
    check("clé Redmine refusée, réglage nommé", True, "redmine_key" in err)

    # Identifiants dans l'adresse Redmine (authentification HTTP de base), sans clé.
    with_login = url.replace("http://", "http://moi:s3cret@")
    code, out, err = run(f"redmine_url = {with_login}\n")
    check("redmine par identifiants", redmine_out, block(out, "redmine"))
    check("sources sans jeton", "source\tforgejo\tsans-acces\nsource\tgithub\tsans-acces\n",
          block(out, "forgejo") + block(out, "github"))
    check("identifiants : rien n'en sort", False, "s3cret" in out + err)
    check("base : sans les identifiants de l'adresse", True, has_base(out, url))

    # La ligne « base » ne dépend pas de la clé : elle sert aussi quand Redmine est lu par son MCP.
    code, out, err = run(f"redmine_url = {url}/sous/chemin/\n")
    check("base : sans clé, code", 0, code)
    check("base : sans clé, sous-chemin gardé", True, has_base(out, f"{url}/sous/chemin"))
    check("base : sans clé, état", "source\tredmine\tsans-acces\n", block(out, "redmine"))
    code, out, err = run(forgejo_conf)
    check("base : sans redmine_url, code", 0, code)
    check("base : absente sans redmine_url", False, has_base(out))
    code, out, err = run(f"redmine_url = {url}/sous/chemin/?onglet=1#haut\n")
    check("base : requête, fragment et barre finale retirés", True, has_base(out, f"{url}/sous/chemin"))
    code, out, err = run(f"forgejo_url = {url}/?onglet=1\nforgejo_token = jeton-f\n")
    check("forgejo : adresse suivie d'une requête", forgejo_out, block(out, "forgejo"))

    # Un jeton sans adresse : le message nomme l'adresse qui manque, l'état reste « sans-acces ».
    code, out, err = run("redmine_key = bonne-cle\nforgejo_token = jeton-f\n")
    check("jeton sans adresse, états", "source\tredmine\tsans-acces\nsource\tforgejo\tsans-acces\n",
          block(out, "redmine") + block(out, "forgejo"))
    check("clé Redmine sans adresse, réglage nommé", True, "redmine_url" in err)
    check("jeton Forgejo sans adresse, réglage nommé", True, "forgejo_url" in err)
    check("jeton sans adresse, rien n'en sort", False, "bonne-cle" in out + err or "jeton-f" in out + err)

    # Sans jeton dans les réglages : ceux des serveurs MCP de Claude Code (~/.claude.json).
    # L'adresse Forgejo y porte des identifiants, qui ne doivent pas remplacer le jeton.
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump({"mcpServers": {
            "forgejo": {"command": "forgejo-mcp",
                        "args": ["--transport", "stdio", "--url", url.replace("http://", "http://x:s3cret@") + "/"],
                        "env": {"FORGEJO_ACCESS_TOKEN": "jeton-f"}},
            "github": {"type": "http", "url": "https://api.githubcopilot.com/mcp",
                       "headers": {"Authorization": "Bearer jeton-g"}}}}, handle)
    os.environ["ACTIVITY_REPORT_CLAUDE_JSON"] = handle.name
    code, out, err = run(f"github_api = {url}\nignore = perso\n")
    check("jeton Forgejo lu dans la configuration MCP", forgejo_out, block(out, "forgejo"))
    check("jeton GitHub lu dans la configuration MCP", github_out, block(out, "github"))
    check("configuration MCP : rien n'en sort", False, any(secret in out + err for secret in secrets))
    code, out, err = run(f"github_api = {url}\nforgejo_url = {url}\nforgejo_token = mauvais\ngithub_token = mauvais\n")
    check("les réglages priment sur la configuration MCP",
          "source\tforgejo\trefuse\nsource\tgithub\trefuse\n", block(out, "forgejo") + block(out, "github"))
    os.unlink(handle.name)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump({"mcpServers": {"forgejo": {"type": "http", "url": "https://x.test/forgejo-mcp",
                                              "headers": {"Authorization": "token jeton-f"}}}}, handle)
    os.environ["ACTIVITY_REPORT_CLAUDE_JSON"] = handle.name
    code, out, err = run(f"forgejo_url = {url}\n")
    check("jeton MCP précédé de « token »", forgejo_out, block(out, "forgejo"))
    os.unlink(handle.name)
    os.environ["ACTIVITY_REPORT_CLAUDE_JSON"] = "/nonexistent"

    # Une source en panne n'empêche pas les autres, et le code reste 0.
    code, out, err = run(redmine_conf + f"forgejo_url = {url}\nforgejo_token = mauvais\n" + github_conf)
    check("jeton refusé, code", 0, code)
    check("jeton refusé, état", "source\tforgejo\trefuse\n", block(out, "forgejo"))
    check("jeton refusé, les autres sources sortent", True, "source\tredmine\tok" in out and "source\tgithub\tok" in out)
    check("jeton refusé, jeton absent du message", False, "mauvais" in err)
    code, out, err = run("redmine_url = http://moi:s3cret@127.0.0.1:9\n")
    check("injoignable, état", "source\tredmine\tinjoignable\n", block(out, "redmine"))
    check("injoignable, rien n'en sort", False, "s3cret" in out + err)
    code, out, err = run("redmine_url = http://moi:s3cret@[adresse invalide\n")
    check("adresse invalide, état", "source\tredmine\terreur\n", block(out, "redmine"))
    check("adresse invalide, rien n'en sort", False, "s3cret" in out + err)
    check("base : absente si l'adresse est invalide", False, has_base(out))

    check("argument manquant, code", 2, run(redmine_conf, "2026-12-07")[0])
    check("date invalide, code", 2, run(redmine_conf, "07/12/2026", "2026-12-13")[0])
    os.environ["ACTIVITY_REPORT_SETTINGS"] = "/nonexistent"
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            main(["2026-12-07", "2026-12-13"])
            check("réglages absents, code", 2, 0)
        except SystemExit as stop:
            check("réglages absents, code", 2, stop.code)

    server.shutdown()
    if fails:
        print("\n".join(fails))
        print(f"self-test : {len(fails)} échec(s)")
        sys.exit(1)
    print("self-test OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    else:
        try:
            main(sys.argv[1:])
        except Exception as error:  # pas de trace : elle pourrait afficher un identifiant
            trace = error.__traceback__
            while trace.tb_next:
                trace = trace.tb_next
            line = trace.tb_lineno
            die(4, f"Erreur inattendue ({type(error).__name__}, ligne {line} de collect-remote.py).")
