---
name: activity-report
description: Met à jour le journal d'activité hebdomadaire à partir des git log locaux et des MCP Redmine, Forgejo et GitHub. À utiliser pour /activity-report ou pour « mets à jour mon rapport d'activité ».
argument-hint: "[2026-W50 | une date de la semaine]"
---

# Rapport d'activité hebdomadaire

Tu ajoutes au journal de l'utilisateur le bloc de la semaine visée, ou tu complètes ce bloc s'il existe déjà.
Le journal est cumulatif et l'utilisateur le retouche à la main.

**Règle qui prime sur toutes les autres : tu n'écris que des ajouts. Aucune ligne existante du journal n'est modifiée, déplacée ou supprimée.**

Réponds à l'utilisateur en français.

## Fichiers

- `collect-commits.sh`, dans le dossier de ce skill : la collecte git. Il n'écrit rien.
- `collect-remote.py`, dans le dossier de ce skill : la collecte Redmine, Forgejo et GitHub, par leurs API et les jetons de l'utilisateur. Il ne fait que lire.
- `settings.example.conf`, dans le dossier de ce skill : le modèle de réglages.
- `~/.config/activity-report/settings.conf` : les réglages de l'utilisateur. Une ligne par réglage, `clé = valeur`, clés répétables : `repos_dir`, `journal`, `author`, `ignore`, `count`, `section`, `order`, plus `redmine_url`, `redmine_key`, `forgejo_url`, `forgejo_token` et `github_token`.

**Aucun jeton ne doit entrer dans la conversation** : ni `redmine_key`, ni `forgejo_token`, ni `github_token`, ni le contenu de `~/.claude.json`, ni les identifiants que `redmine_url` peut contenir (`https://compte:secret@hôte`). Ne lis jamais `settings.conf` en entier, et ne filtre pas en retirant les lignes secrètes : une ligne indentée, commentée, ou une adresse porteuse d'identifiants y échapperait. Ne lis que les clés sans secret : `grep -E '^[[:space:]]*(repos_dir|journal|author|ignore|count|section|order)[[:space:]]*=' <fichier>`. Pour ajouter une réponse, écris la ligne à la fin du fichier (`>>`) sans le relire. Ne demande pas à l'utilisateur de te donner un jeton, et n'en écris jamais un toi-même.

## Argument

Optionnel : une semaine ISO (`2026-W50`) ou une date quelconque de la semaine. Sans argument, la semaine ISO précédente. Passe-le tel quel au script.

## Première exécution

Si `settings.conf` n'existe pas (le script s'arrête avec « Réglages absents ») :

1. Demande le ou les dossiers où se trouvent les dépôts git, et le chemin du journal.
2. Propose les adresses d'auteur : lis `git config user.email` dans les dépôts trouvés et les adresses les plus fréquentes de leurs commits récents (`git log --format=%ae`). Fais confirmer la liste.
3. Demande : « Votre équipe a-t-elle un fichier de réglages à reprendre ? (son chemin, ou rien) ». Ce fichier ne doit contenir que les adresses et les lignes `section` et `order` de l'équipe, jamais les réglages personnels de quelqu'un. Sans lui, le modèle `settings.example.conf` sert de départ et les sections seront demandées dépôt par dépôt.
4. Crée le fichier sans jamais lire la source, qui peut contenir des jetons. `<source>` est le fichier d'équipe s'il a été donné, sinon le modèle. `<réglages>` est le chemin que le script a donné dans son message « Réglages absents ». Dans les commandes, garde les guillemets (un chemin peut contenir des espaces) et remplace un `~` en tête de chemin par `$HOME`. Lance-les une par une, dans cet ordre :
   - `[ -f "<source>" ]`. Échec : le chemin donné n'est pas un fichier ; dis-le et redemande.
   - `[ ! -e "<réglages>" ]`. Échec : les réglages existent déjà ; arrête-toi et dis-le, sans rien écraser.
   - `mkdir -p "$(dirname "<réglages>")" && install -m 600 "<source>" "<réglages>"`.
   - `grep -cE '^[[:space:]]*(redmine_key|forgejo_token|github_token|author|journal|repos_dir)[[:space:]]*=' "<réglages>"`, qui n'affiche qu'un nombre. Autre chose que `0` : le fichier d'équipe porte les réglages personnels de quelqu'un, qui primeraient sur ceux de l'utilisateur. Dis-le, demande à l'utilisateur de retirer lui-même ces lignes de `<réglages>`, et ne continue qu'ensuite.
   - Ajoute à la fin de `<réglages>` (`>>`) une ligne vide, puis les lignes `repos_dir`, `journal` et `author`.
5. Dis à l'utilisateur de vérifier lui-même que `redmine_url` et `forgejo_url` figurent dans le fichier, déjà protégé (mode 600), de les y ajouter sinon, puis d'y ajouter ses jetons : `redmine_key` (Redmine, « Mon compte », « Clé d'accès API »), `forgejo_token` et `github_token` (un jeton en lecture seule suffit). Ne vérifie pas ces adresses toi-même : elles peuvent contenir des identifiants. Les deux derniers jetons sont inutiles si les serveurs MCP `forgejo` et `github` sont configurés dans Claude Code : le script prend alors leur jeton dans `~/.claude.json`. Sans aucun jeton, une source est collectée par son MCP : cela fonctionne, mais coûte bien plus cher.

N'écris jamais de réglage personnel dans le dossier du skill.

## Déroulé

1. **Réglages.** Lis `settings.conf` ; s'il manque, déroule la première exécution.
2. **Collecte git.** Lance `bash <dossier du skill>/collect-commits.sh [argument]`. Tout code de sortie autre que 0 : transmets le message du script et arrête-toi, sans rien écrire (semaine invalide, réglages incomplets, dossier de dépôts introuvable). « Réglages absents » mène à la première exécution. La sortie est faite de lignes à champs séparés par une tabulation :
   - `week`, semaine ISO, lundi, dimanche ;
   - `heading`, le titre exact du bloc de la semaine ;
   - `repo`, chemin distant, section (ou `?`), dossier local : une ligne par dépôt local, avec ou sans commit ;
   - `commit`, chemin distant, hash (8 caractères), date, branche, sujet : les commits de l'utilisateur dans la semaine, déjà privés de ceux que le journal a notés.
3. **Bloc existant.** Cherche dans le journal une ligne qui commence comme le titre `heading`, jusqu'à la date du lundi comprise (`## Semaine 50 (7/12/2026`). L'utilisateur a pu retoucher la fin de la ligne : si une telle ligne existe, le bloc existe, n'en crée jamais un second. Le bloc va de ce titre au titre `## Semaine` suivant. Relève tous les identifiants de ses marqueurs : un marqueur va de `<!-- activity-report vu:` à `-->`, et un éditeur a pu le replier sur plusieurs lignes.
4. **Redmine, Forgejo, GitHub.** Lance `python3 <dossier du skill>/collect-remote.py <lundi> <dimanche>`, avec les deux dates de la ligne `week`. Pour chaque source, il écrit une ligne par événement de l'utilisateur dans la semaine, puis une ligne d'état. Avant les événements Redmine, quand `redmine_url` est réglée et valide, il écrit une seule ligne à trois champs, `base`, `redmine` et l'adresse de base de Redmine sans identifiants : elle sert aux liens des tickets. Champs d'une ligne d'événement, séparés par une tabulation : la source (`redmine`, `forgejo`, `github`), l'identifiant de marqueur, la date, le projet Redmine ou le dépôt, le numéro du ticket (vide pour un commit), le titre, ce qui a été fait, l'adresse à mettre en lien.
   - Un projet Redmine noté `?<numéro>` est un projet que la clé ne peut pas lire : demande à l'utilisateur dans quelle section ranger le ticket.
   - Redmine ne nomme que l'assigné actuel du ticket ; un autre compte apparaît sous la forme `#<numéro>`.
   - `[clos le …]` à la fin d'un événement signale que le ticket a été clos dans la semaine, sans dire par qui.
   - Les dépôts GitHub des lignes `ignore` sont déjà écartés par le script.
   - Une ligne `forgejo` ou `github` dont l'identifiant est `commit:…` est un commit de la branche par défaut du dépôt. Le même commit sorti par `collect-commits.sh` porte le même identifiant : ne le compte qu'une fois. Un commit resté sur une autre branche d'un dépôt sans copie locale n'est pas vu.
5. **Lignes d'état**, `source <source> <état>` :
   - `ok` : la source est collectée, n'interroge pas son MCP.
   - `sans-acces` : pas de jeton, ni dans les réglages ni dans `~/.claude.json`. Collecte cette source par son MCP (voir « Requêtes MCP »), en déléguant à un sous-agent qui ne rend que la liste des événements : ces réponses sont volumineuses. Si le MCP manque aussi, dis-le. Si le message du script dit qu'une adresse manque (`redmine_url`, `forgejo_url`), transmets-le : un jeton est réglé mais ne sert pas.
   - `refuse`, `injoignable`, `erreur` : transmets le message du script, et n'écris aucun identifiant pour cette source. Une relance complétera.
6. **Questions.** Avant toute écriture dans le journal, pose les questions en attente et écris les réponses dans `settings.conf` : dépôt GitHub nouveau, dépôt sans section.
7. **Déjà vu.** Écarte tout événement dont l'identifiant figure dans un marqueur du bloc.
8. **Rédaction.** Range par section, regroupe les commits par sujet, rédige (voir « Mise en forme »).
9. **Écriture.** Si le journal ne se termine pas par un saut de ligne, ajoute-le d'abord. Copie ensuite le journal dans un fichier temporaire, puis écris : crée le bloc juste sous le titre du fichier, ou ajoute dans le bloc existant. Termine le bloc par la ligne de marqueur de cette passe.
10. **Contrôle.** `diff <copie> <journal>` ne doit sortir aucune ligne commençant par `<`.
   - Contrôle réussi : supprime la copie.
   - Contrôle en échec : remets le journal dans l'état de la copie, supprime la copie, montre les lignes en cause et arrête-toi.
   - Journal créé par cette exécution : ni copie ni contrôle.
11. **Compte rendu.** Dis ce qui a été ajouté, ce qui a été ignoré et pourquoi, et ce qui n'a pas pu être collecté.

S'il n'y a rien de nouveau, n'écris rien, pas même un marqueur, et dis-le.

## Requêtes MCP

Cette section ne sert que pour une source dont la ligne d'état est `sans-acces`.

Filtre au plus serré : dates, auteur, pagination, sortie minimale. Si une grosse réponse est déversée dans un fichier, résume-la par un petit script au lieu de la lire en entier. Relis les paramètres de chaque outil dans son schéma avant de l'appeler.

**Compte connecté.** Demande-le à chaque exécution : Forgejo `get_my_user_info`, GitHub `get_me` (et Redmine `/users/current.json` si tu passes par son MCP). Ne déduis jamais le compte des liens du journal : ils peuvent pointer vers une organisation.

**Pas de borne de fin sur la date de mise à jour.** Cette date est celle de la dernière modification, par n'importe qui. Un ticket où l'utilisateur a écrit dans la semaine, puis qu'un collègue a commenté le lundi suivant, sortirait d'une recherche bornée au dimanche. Cherche « mis à jour depuis le lundi », puis ne garde que les événements de l'utilisateur datés du lundi au dimanche.

**Redmine.** Deux requêtes sur `/issues.json`, page par page, avec `status_id=*` :

- `updated_by=me`, `updated_on=>=<veille du lundi>` : les tickets où l'utilisateur a écrit. La veille, parce que Redmine donne ses dates en UTC ; le tri exact se fait ensuite, sur l'heure locale de chaque entrée. Ce filtre ramène aussi des tickets modifiés par d'autres : relis chaque ticket avec `include=journals` et ne garde que les entrées de journal du compte connecté datées dans la semaine.
- `author_id=me`, `created_on=><lundi|dimanche>` : les tickets qu'il a créés, que la première requête ne voit pas tant qu'ils n'ont pas d'entrée de journal.

Un changement fait par un autre compte n'est pas une action de l'utilisateur, même sur un ticket qu'il suit : les passages « En production » en lot sont faits par un compte de service.

**Forgejo** :

- Pour chaque dépôt de `list_my_repos` : `list_repo_issues` avec `state=all` (le défaut, `open`, cache les tickets clos et les PR fusionnées) et `sort=recentupdate`, une fois avec `type=issues`, une fois avec `type=pulls`. L'outil n'a pas de filtre de date : arrête de paginer au premier ticket mis à jour avant le lundi.
- Puis `list_issue_comments` et, pour une PR, `list_pull_reviews`. `since` attend une date RFC3339 : le lundi à minuit, heure locale, converti en UTC (`2026-12-06T23:00:00Z` pour le lundi 7 décembre à Paris). Ne garde que ce qui vient du compte connecté et date de la semaine.
- Une fusion n'est rapportée que si le champ `merged_by` de la PR est le compte connecté. Ce champ n'est donné que par `get_pull_request_by_index` : un appel par PR fusionnée dans la semaine.
- La réponse d'un ticket ne dit pas qui l'a fermé. Une clôture n'est donc jamais un événement ni une action de l'utilisateur : mentionne-la seulement, sans auteur (« clos le 09/12 »), sur un ticket où il a déjà un événement dans la semaine.
- Ne demande les commits (`list_repo_commits`) que pour un dépôt sans copie locale.

**GitHub** :

- `search_commits` avec `author:<compte> merge:false author-date:<lundi>..<dimanche>`, paginé jusqu'au bout. Les bornes sont lues en UTC : contrôle les commits proches du lundi et du dimanche à minuit, heure locale. Cette recherche ne couvre que la branche par défaut : pour un dépôt sans copie locale, un commit resté sur une autre branche n'est pas vu. Dis-le dans le compte rendu si un tel dépôt est concerné.
- `search_issues` et `search_pull_requests` avec `involves:<compte> updated:>=<lundi>`, en ne demandant que les champs utiles et par pages de dix. Filtre ensuite les événements du compte sur la semaine.
- `involves:` ne voit pas une PR que le compte a fusionnée sans y écrire. Cherche donc aussi les PR fusionnées dans la semaine chez chaque propriétaire vu dans les commits : `is:pr is:merged merged:<veille du lundi>..<lendemain du dimanche> org:<propriétaire>` (ou `user:<propriétaire>`). La date de fusion ne change plus après coup : cette recherche-là garde sa borne de fin.
- Une fusion n'est rapportée que si `merged_by` est le compte connecté. Ce champ n'est donné que par `pull_request_read` : un appel par PR fusionnée dans la semaine.
- Une clôture suit la même règle que pour Forgejo. Une PR ouverte par un robot (dependabot) n'est pas un événement du compte.

## Choix de la section

Un titre de section est `### 🖧 project:<identifiant>`, où l'identifiant est celui du projet Redmine (`intra_net` dans `…/projects/intra_net`), ou `### 🖧 Divers`.

- **Ticket Redmine** : l'identifiant du projet est le quatrième champ de sa ligne `redmine`. Pour une ligne `forgejo` ou `github`, ce champ est le dépôt, `propriétaire/dépôt`. Par le MCP : le ticket donne le numéro de son projet, et `/projects/<numéro>.json` donne l'identifiant.
- **Commit**, trois règles dans cet ordre :
  1. Il désigne un ticket Redmine à un endroit convenu : il va dans la section de ce ticket. Les endroits convenus :
     - la portée du sujet, `fix(1000001): …` ;
     - le début du sujet, `Fix #1000001 : …` ou `ref #1000001 : …` ;
     - le début du dernier segment du nom de branche, `1000001@Doc@intra`, `1000002-ajout-export`, `lot/branches/1000003`.

     Un numéro cité ailleurs dans le message ne compte pas. Un numéro de six chiffres ou plus est un ticket Redmine ; plus court (`ref #12`), c'est un ticket de la forge du dépôt et la règle 2 s'applique.
  2. Sinon, la section de la ligne `repo` de son dépôt.
  3. Si cette section est `?` : demande une fois « Dans quelle section ranger le dépôt `<chemin distant>` ? » (un identifiant de projet Redmine, ou « Divers »). Ajoute à `settings.conf` la ligne `section = <fin du chemin distant> <section>`, avec assez de segments pour ne désigner que ce dépôt. Ne pose la question que pour un dépôt qui a quelque chose à rapporter.
- **Commit d'une ligne `forgejo` ou `github`** : la règle 1 des commits d'abord ; sinon, la section de son dépôt, trouvée comme pour un ticket (trois lignes ci-dessous).
- **Ticket ou PR, Forgejo ou GitHub, d'un dépôt qui a une ligne `repo`** : la section de cette ligne. Un dépôt GitHub a une ligne `repo` quand son `propriétaire/dépôt` termine un chemin distant qui contient `github.com`.
- **Ticket ou PR d'un dépôt Forgejo sans ligne `repo`** : applique toi-même la règle des lignes `section` à son `propriétaire/dépôt` (le motif est comparé à la fin du chemin, sur une frontière de segment ; le plus long gagne).
- **Dépôt GitHub sans ligne `repo`** : « Divers », sous « **Outils open source sur GitHub** ».

## Dépôts GitHub : comptés ou ignorés

- Ligne `ignore` : dépôt personnel, non facturé. Son activité n'entre jamais dans le journal.
- Ligne `count` : dépôt à rapporter.
- Une valeur sans propriétaire (`mon-depot`) vaut pour tous les propriétaires.
- Un dépôt GitHub qui a une ligne `repo` est compté sans question.
- Tout autre dépôt GitHub où l'utilisateur a eu de l'activité dans la semaine est nouveau. Demande, dépôt par dépôt : « Compter `<propriétaire/dépôt>` dans le rapport ? ». Ajoute la réponse à `settings.conf`, en `count` ou en `ignore`. La question n'est ainsi posée qu'une fois.
- Les événements d'un dépôt ignoré ne sont ni écrits ni notés dans le marqueur.

## Marqueur

Chaque passe qui ajoute quelque chose termine le bloc par sa propre ligne, écrite d'un seul tenant :

```md
<!-- activity-report vu: commit:0a1b2c3d redmine:1000004@100001 forgejo:equipe/btq#23@c304 -->
```

- Elle liste tout ce que la passe a traité, retenu dans le texte ou non. Un item que l'utilisateur supprime ensuite ne reviendra donc pas.
- Les lignes de marqueur précédentes ne sont pas touchées.
- Un identifiant désigne un événement, pas un ticket ni un dépôt :

| Événement | Identifiant |
|---|---|
| Commit, local ou vu par Forgejo ou GitHub | `commit:<8 premiers caractères du hash>` |
| Entrée de journal Redmine | `redmine:<ticket>@<champ id de l'entrée>` (pas le rang `#note-N` affiché sur le ticket) |
| Création d'un ticket Redmine | `redmine:<ticket>@new` |
| Ticket ou PR Forgejo créé | `forgejo:<propriétaire/dépôt>#<n>@new` |
| Commentaire, revue | `…#<n>@c<numéro>`, `…#<n>@r<numéro>` |
| Fusion d'une PR | `…#<n>@merged` |
| Ticket ou PR GitHub | `github:<propriétaire/dépôt>#<n>@…`, mêmes suffixes |

Un commit vu par Forgejo ou GitHub et déjà sorti par `collect-commits.sh` porte le même identifiant : ne le compte qu'une fois.

## Structure d'un bloc

Le fichier commence par son titre, que tu ne touches pas. La semaine la plus récente vient juste après ce titre. Si le journal n'existe pas, crée-le avec le titre `# Rapport d'activité`, puis le bloc.

```md
## Semaine 50 (7/12/2026 - 11/12/2026)

> [!NOTE]
> Activité du lundi 7 au vendredi 11 décembre 2026 inclus (5 jours travaillés).

### 🖧 project:btq

…

### 🖧 Divers

…

<!-- activity-report vu: … -->
```

- Le titre est la ligne `heading` du script, sans y changer un caractère.
- La collecte couvre du lundi au dimanche, mais le titre et la ligne `[!NOTE]` affichent du lundi au vendredi : le week-end est du bonus, non facturé d'office.
- Ligne `[!NOTE]` : `> Activité du lundi <j> au vendredi <j> <mois> <année> inclus (5 jours travaillés).` Ajoute le mois, et l'année s'il le faut, après le jour du lundi quand ils diffèrent de ceux du vendredi. Écris toujours « 5 jours travaillés » : l'utilisateur ajuste à la main. Ne cite ni les sources ni l'outil.
- N'écris que les sections qui ont de l'activité, dans l'ordre de la ligne `order` des réglages. Une section absente de cette liste va après les autres. « Divers » est la dernière.

## Mise en forme

- **Ticket Redmine** : `[Sujet du ticket](<base>/issues/<id>)`, où `<base>` est le troisième champ de la ligne `base` de `collect-remote.py`. Sans ligne `base`, pas de lien : `#<id>`, puis le sujet. Ne lis jamais `redmine_url` pour construire un lien. Nettoie le sujet : sans préfixe du type `[production]`, sans nom du demandeur en fin de titre.
- **Pas de macro `{{issue(id)}}`** : son affichage est trop long.
- **Tickets identiques cités en lot** : leurs numéros seuls, `#1000005, #1000006`.
- **Ticket ou PR Forgejo, dépôt GitHub** : lien Markdown sur le titre.
- **Amorce en gras** : chaque sous-item commence par quelques mots en gras qui nomment l'action ou le sujet (« **Création du ticket** [lien] », « **Configuration des bases de données** de staging »).
- **Items longs** : l'amorce, en gras ou en lien, reste seule sur sa ligne ; le détail passe à la ligne suivante, indenté, sans deux-points.
- **Items courts de tri** : ils gardent le deux-points (« [lien] : affecté à Camille. »).
- **Tri de tickets Redmine** (affectations, rejets, réponses courtes) : regroupé sous l'item « **Gestion des tickets Redmine** ».
- **Commits** : regroupe-les par sujet, un sous-item par sujet, écrit comme un résultat et non comme une liste de messages de commit. Cite les hash entre accents graves quand le sujet regroupe trois commits ou moins ; au-delà, donne le nombre de commits.
- **Dates** : `09/12`, ou `10 et 11/12`.
- **Rôles** : n'attribue à l'utilisateur que ce que la source prouve. Pas de « dont j'étais l'auteur » sans l'avoir lu dans le ticket.
- Le journal est écrit à la première personne quand un sujet l'exige (« dont j'étais le réviseur »), en français.

## Règle de fusion

- Ajouts permis : nouvelle section, nouvel item, nouvelle ligne sous un item existant, nouvelle ligne de marqueur.
- Un commit lié à un ticket déjà présent dans le bloc s'ajoute en sous-point de ce ticket.
- Une nouvelle section se place à son rang selon `order`, sans déplacer les sections existantes.
- Ce qui est dans un marqueur n'est jamais reproposé, même si l'utilisateur a supprimé la ligne correspondante.
- Les blocs des autres semaines ne sont jamais touchés.

## Ce que la commande ne fait pas

- Envoyer un mail ou mettre à jour un autre fichier que le journal et `settings.conf`.
- Écrire dans Redmine, Forgejo ou GitHub.
- Lire, afficher ou écrire une clé ou un jeton.
- `git fetch`, ou toute écriture dans un dépôt.
- Committer le journal : l'utilisateur relit, retouche et valide lui-même.
- Rapporter ce qui n'est dans aucune des quatre sources (réunions, accueil) : l'utilisateur l'ajoute à la main.
