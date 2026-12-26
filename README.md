# Secours IA — Équipe 18 — Sprint 1 (révision Groq)

Prototype académique **strictement réservé aux simulations fictives**. Ne pas utiliser pour une urgence réelle. Les neuf fiches et leur arbre français sont des brouillons non validés médicalement. Les numéros du sujet sont provisoires, aucun appel réel n'est lancé. Aucune donnée personnelle ne doit être saisie. L'accès à Groq remplace Ollama : l'inférence est externe et la contrainte initiale de souveraineté intégrale n'est donc plus satisfaite. Faire approuver cette dérogation par l'encadrant avant de présenter l'architecture comme conforme au sujet.

Équipe 18 : Akram Elassri, Mohamed Anas Charkaoui, Atae Ahmadoun, ABOUBAKARI Nour-Islam.

## Changements du protocole de simulation 0.2-demo

**Mise à jour Qdrant.** Après reconstruction de l’application, relancer l’ingestion de la section 1. Les neuf fiches de cette version ont de nouveaux identifiants. Un serveur qui ne contient que les fiches de la version précédente provoque une pause de sécurité. Le mode JSON lit directement le fichier du dépôt.

- La question initiale contient un rappel de l’alerte. Le bouton d’appel reste une simulation.
- « La situation a changé » annule les réponses et confirmations en cours et ramène à une description vierge, même pendant le traitement d’un message. La pause reste prioritaire.
- Lors d’une question, le classificateur peut signaler un changement par `changed`. Les formulations de changement connues sont également interceptées localement. Un changement, un texte non reconnu hors des hésitations prévues ou un désaccord avec une réponse simple entraîne l’orientation terminale. Une panne de classification impose une nouvelle évaluation.
- Une hésitation simple permet au plus une clarification par étape dans cet exercice. Une nouvelle hésitation à la même étape déclenche l’orientation. À la question de surveillance, l’orientation est immédiate. La limite figure dans `safety.max_clarifications`. Il s’agit d’un choix de simulation à faire valider.
- Pendant une consigne ou une confirmation, tout nouveau message interrompt le parcours. Seuls les boutons permettent de continuer. Une confirmation présente de nouveau la question vérifiée.

Les règles linguistiques couvrent un ensemble limité de formulations françaises. Le modèle peut encore mal interpréter un message. Le parcours, ses critères d’arrêt et les coordonnées des secours nécessitent une validation professionnelle avant tout usage réel.

## 1. Lancement recommandé — Docker + Groq

Prérequis : Docker Desktop / Engine et Compose v2, connexion Internet, compte Groq. Aucun modèle LLM local à télécharger. Créer une clé sur https://console.groq.com/keys et vérifier le quota disponible. Activer si possible Zero Data Retention dans les réglages Groq ; cela ne rend pas l'inférence locale.

À la racine du projet décompressé, copier `.env.example` vers `.env` (`cp .env.example .env` sous Linux/macOS, `Copy-Item .env.example .env` sous PowerShell). Modifier `.env` dans un éditeur :

```dotenv
CLASSIFIER=groq
ALLOW_SYNTHETIC_CLOUD=1
GROQ_API_KEY=<votre clé personnelle>
GROQ_MODEL=openai/gpt-oss-20b
QDRANT_WRITE_KEY=<secret aléatoire distinct>
QDRANT_READ_KEY=<autre secret aléatoire>
```

Les valeurs entre chevrons sont à remplacer, pas à copier littéralement. Pour chaque clé Qdrant, on peut générer 32 octets aléatoires via `python -c "import secrets; print(secrets.token_hex(32))"` si Python est installé. Ne jamais committer `.env`, partager une clé, ni afficher `docker compose config` dans des logs publics (il contient les secrets). Le serveur refuse Groq si l'autorisation explicite d'essais fictifs ou la clé manque.

```bash
docker compose up -d --build qdrant api
docker compose ps
docker compose --profile tools run --build --rm seed
```

Si Qdrant démarre encore, attendre quelques secondes et relancer `seed`. Cette opération est idempotente pour une même version. Ouvrir **http://127.0.0.1:8000**. La documentation interactive se trouve sur `/docs`. Le port de l’API est publié uniquement sur la boucle locale.

### Vérification manuelle avec Groq

Pour un premier essai, une seule classification fictive suffit. Après l’ingestion, exécuter depuis le dossier du projet

```bash
docker compose exec api python scripts/live_smoke.py --url http://127.0.0.1:8000
```

Avec Podman Compose, remplacer `docker compose` par `podman-compose`. Le script envoie un seul texte à l’API, puis utilise les boutons pour vérifier les transitions LangGraph, les fiches Qdrant, la pause et la reprise. Il supprime ensuite la session. Le résultat attendu commence par `PASS: live integration path`. Le contrôle `/api/health/ready` peut aider à identifier une dépendance indisponible.

L’évaluation de 12 exemples avec `docker compose exec api python scripts/evaluate_groq.py` est facultative. Elle espace les requêtes de sept secondes par défaut. Vérifier les quotas avant de la lancer. En cas de réponse 429, attendre le rétablissement du quota. Ces essais ne valent pas validation médicale.

La commande `docker compose down` conserve le volume Qdrant.

## 2. Démarrage sans Docker et sans clé (mode de test)

Python 3.12 ou 3.13 suffit pour la démonstration locale. FastAPI sert directement la PWA et les fichiers React 18 fournis. La configuration par défaut utilise le classificateur de test, le moteur Python et le référentiel JSON.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-demo.txt -r backend/requirements-test.txt
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Ouvrir **http://127.0.0.1:8000**. Sélectionner « Essayer un exemple » pour remplir le champ, puis « Envoyer ». Le double de test comprend les formulations définies dans `classifier.py`. « Simuler l’appel » suspend le guidage. La reprise demande une nouvelle description. Un rechargement de page crée une nouvelle session.

Les modules JavaScript et la feuille de style sont servis tels quels. Pour reconstruire les bibliothèques React avec Node 22, exécuter `npm --prefix frontend ci` puis `npm --prefix frontend run build`. Le conteneur utilise le même fichier de verrouillage.

## 3. Groq sans Docker (isoler l'intégration du modèle)

Installer les dépendances démo ci-dessus. En PowerShell, dans le terminal où Uvicorn sera lancé :

```powershell
$env:APP_MODE='demo'
$env:CLASSIFIER='groq'
$env:ALLOW_SYNTHETIC_CLOUD='1'
$env:GROQ_MODEL='openai/gpt-oss-20b'
$env:GRAPH_ENGINE='python'
$env:PROTOCOL_REPOSITORY='json'
$env:GROQ_API_KEY=[System.Net.NetworkCredential]::new('',(Read-Host 'Clé Groq' -AsSecureString)).Password
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Sous bash :

```bash
export APP_MODE=demo CLASSIFIER=groq ALLOW_SYNTHETIC_CLOUD=1
export GROQ_MODEL=openai/gpt-oss-20b GRAPH_ENGINE=python PROTOCOL_REPOSITORY=json
read -rs -p 'Clé Groq : ' GROQ_API_KEY; export GROQ_API_KEY; echo
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Dans un second terminal (même environnement Python) : `python scripts/live_smoke.py --graph python --repository json`. Ce contrôle valide l'API Groq seule, pas LangGraph/Qdrant. Pour tester le vrai moteur LangGraph sans Docker, installer `backend/requirements.txt` et régler `GRAPH_ENGINE=langgraph`, adapter le paramètre du smoke test. Le fichier `.env` est lu par Docker Compose, pas automatiquement par Uvicorn.

## 4. Architecture et limites

La PWA React envoie un tour à FastAPI. Le serveur vérifie la révision et l’action avant de lancer le traitement. Les deux moteurs exécutent les mêmes étapes, dans le même ordre.

1. **Interprétation** — seul le texte libre peut faire appel au classificateur. Les boutons suivent une transition déterministe.
2. **Décision** — les règles lisent les branches du protocole versionné dans `backend/data/protocol.json`.
3. **Restitution** — le serveur compare la fiche reçue au contenu attendu avant de publier le nouvel état.

| Modules de `backend/app/` | Rôle |
| --- | --- |
| `main.py`, `config.py` | Assemblage, configuration, cycle de vie et en-têtes HTTP |
| `api.py`, `models.py` | Routes, schémas Pydantic et erreurs publiques |
| `sessions.py` | Réservations, révisions, expiration et suppression |
| `workflow.py`, `decisions.py` | Exécution Python ou LangGraph et règles de transition |
| `classifier.py`, `http_client.py` | Classification et connexions HTTP réutilisées par fournisseur |
| `protocol.py`, `seed.py` | Validation, lecture exacte et ingestion des fiches |
| `health.py` | Vérifications indépendantes des dépendances |

L'API possède un réseau privé et une interface réseau sortante ; Qdrant et `seed` restent uniquement sur le réseau privé. Ce réseau sortant n'est pas une liste blanche de domaines. La clé Groq est côté serveur uniquement. Le modèle ne reçoit que l'étape, la question et le texte libre fictif ; ni identifiant de session ni coordonnées ne sont ajoutés au corps de requête. Le texte libre peut néanmoins contenir des données personnelles : la consigne de simulation ne constitue pas une anonymisation technique. Aucun usage réel n'est autorisé.

Groq reçoit un schéma JSON strict adapté à l'étape, mais une classe syntaxiquement valide peut être sémantiquement fausse. Les réponses libres Oui/Non demandent confirmation ; les boutons sont déterministes. Une panne du fournisseur ne déclenche ni basculement silencieux vers un autre modèle ni génération médicale. Le délai réseau est borné et les erreurs ne sont pas renvoyées brutes au client. Le référentiel est comparé au manifeste local, sans recherche sémantique pendant une intervention. BGE-M3 et recherche hybride documentaire ne sont pas implémentés dans ce sprint.

Dans `frontend/public/`, `app.js` compose l’écran, `components.js` affiche les contrôles, `useSession.js` gère la session et `api.js` traite les requêtes et les conflits. L’interface montre uniquement la fiche courante. Son identifiant, sa version et son étape figurent dans « À propos de SecoursIA ». Les huit dernières réponses au maximum restent en mémoire dans l’onglet et disparaissent lors d’une interruption manuelle. Le service worker ne met en cache que les fichiers statiques. Une connexion au serveur est nécessaire pour le guidage.

Un seul processus conserve au maximum 500 sessions en mémoire. Une session expire une heure après sa création ou son dernier tour enregistré. Une consultation ne prolonge pas ce délai. Un redémarrage du serveur efface les sessions. Le serveur ne garde que le dernier état et sa vue, sans historique du texte saisi.

Un tour réserve sa révision avant tout appel externe. Un doublon concurrent est refusé immédiatement. Le changement de situation peut interrompre une réponse et la pause est prioritaire sur les deux. Un appel déjà lancé peut se terminer, mais son résultat ne peut plus écraser l’état courant. La suppression et l’expiration invalident aussi les réponses tardives.

La limitation du débit, la persistance SQLite, la reprise durable, le GPS, le vrai appel natif, le bilan, les autres protocoles, la voix et le multilinguisme restent à réaliser. Ne pas exposer cette démo sur Internet.

## 5. Tests et recette

```bash
python -m pytest -q
# Installer Chromium au besoin : python -m playwright install chromium
python scripts/browser_smoke.py
python scripts/browser_live.py
```

Pour exécuter aussi les tests LangGraph, installer `backend/requirements.txt` et `backend/requirements-test.txt`. Le test `tests/test_stack.py` utilise le vrai moteur LangGraph et simule les échanges HTTP de Groq et Qdrant, y compris une panne suivie d’une reprise. Les tests n’exigent aucune clé. Les deux scripts navigateur utilisent le classificateur local. `browser_smoke.py` intercepte les requêtes dans Playwright pour les transmettre à FastAPI en mémoire. `browser_live.py` lance Uvicorn sur le port 8765 et vérifie aussi le service worker, la coupure réseau et la reconnexion. Les captures sont écrites dans `playwright-report/`. Les résultats de recette antérieurs dans `docs/` concernent l’ancienne interface.

## 6. API

La documentation interactive est accessible sur `/docs`. Les réponses API portent `Cache-Control: no-store`. Le jeton de session donne accès à son état. Garder les journaux d’accès désactivés et ne pas partager les URL de session.

| Route | Réponse |
| --- | --- |
| `GET /api/health` | 200, configuration active du processus, sans appel aux dépendances |
| `GET /api/health/ready` | 200 si les trois contrôles réussissent, 503 sinon. Le champ `checks` détaille `classifier`, `graph` et `repository`. |
| `POST /api/sessions` | 201, vue initiale et `session_id`. Capacité atteinte, 503 `session_capacity`. |
| `GET /api/sessions/{token}` | 200, dernière vue enregistrée |
| `POST /api/sessions/{token}/turn` | 200, nouvelle vue après une action autorisée |
| `DELETE /api/sessions/{token}` | 204, même si la session a déjà disparu |

La disponibilité technique reste distincte de la validation médicale (`clinical_ready: false`). Le contrôle de disponibilité exécute une pause sans session persistée, vérifie le référentiel et teste le classificateur. En mode distant il consulte le catalogue Groq sans inférence et vérifie les neuf fiches Qdrant en une requête. Chaque contrôle est limité à trois secondes.

Exemple de premier tour fictif après création de session

```json
{"revision": 0, "action": "message", "text": "Un adulte saigne abondamment du bras"}
```

Reprendre la `revision` reçue et choisir uniquement une action de `options`. Le champ `text` est obligatoire pour `message` (500 caractères au maximum). L’omettre pour les boutons. La vue indique l’étape `node`, la suspension `paused`, la réponse à confirmer `pending`, un éventuel avis `notice` et la fiche vérifiée `record` si elle existe.

- Une panne de classification ou de lecture peut produire une **vue HTTP 200** avec `error: true`, `record: null` et un `error_code` parmi `classifier_unavailable`, `protocol_unavailable` et `protocol_mismatch`. Le client efface la fiche précédente et suit les nouvelles options.
- Les erreurs HTTP utilisent `{code, detail}`. Une session absente ou expirée donne 404 `session_not_found`. Un conflit donne 409 (`stale_revision`, `invalid_action` ou `turn_in_progress`). Relire l’état avant de répondre, sans rejouer automatiquement un texte sur une autre question.
- Les entrées invalides donnent 422 `invalid_request`. Les routes inconnues, méthodes interdites et pannes imprévues donnent respectivement 404 `route_not_found`, 405 `method_not_allowed` et 500 `internal_error`. Ces erreurs ne renvoient ni saisie ni détail interne.

Références : [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs), [Groq données](https://console.groq.com/docs/your-data), [Groq quotas](https://console.groq.com/docs/rate-limits), [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview), [Qdrant](https://qdrant.tech/documentation/), [Croix-Rouge américaine](https://www.redcross.org/take-a-class/resources/learn-first-aid/bleeding-life-threatening-external).
