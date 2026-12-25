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

Si l'ingestion échoue parce que Qdrant démarre encore, attendre quelques secondes et relancer `seed`. Cette commande est idempotente pour la même version. Ouvrir **http://127.0.0.1:8000** ; documentation API : `/docs`. Le serveur est lié au loopback, pas exposé au réseau public. Lancer la recette intégrée (aucun Python hôte nécessaire) :

```bash
docker compose exec api python scripts/live_smoke.py --url http://127.0.0.1:8000
docker compose exec api python scripts/evaluate_groq.py
```

Le premier script fait un vrai appel Groq et vérifie les transitions LangGraph, les fiches Qdrant, la pause/reprise et la suppression de session. Le second effectue 12 appels fictifs espacés de 7 s par défaut ; il indique les classifications attendues, obtenues et la latence. Il retourne un code non nul en cas d'écart. Ce petit corpus n'est pas une validation médicale. Vérifier les limites de l'organisation avant exécution ; utiliser les boutons Oui/Non pour éviter des appels inutiles. En cas de 429, attendre le rétablissement du quota, sans boucle de retry automatique. Consulter les journaux avec `docker compose logs api qdrant` (ne pas partager de secrets). `docker compose down` arrête le projet en conservant le volume Qdrant ; `down -v` le supprime.

## 2. Démarrage sans Docker et sans clé (mode de test)

Python 3.12/3.13 ; Node 22 pour la construction cible React 18. L'application de démonstration ne nécessite ni modèle ni Qdrant. Elle utilise un classificateur de test et un référentiel JSON explicites, pas une simulation silencieuse d'un fournisseur réel.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-demo.txt -r backend/requirements-test.txt
cd frontend
npm install
npm run build
cd ..
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

En l'absence de npm, les fichiers React 16 de secours déjà inclus permettent de lancer la démo, mais ne sont pas la version cible. Les versions directes sont fixées dans les fichiers de dépendances ; le lockfile transitif reste à générer après installation sur le poste. Entrer `Un adulte saigne abondamment du bras` (cas fictif) puis répondre aux questions. Le double de test ne comprend que les formulations définies dans `classifier.py`.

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

PWA → FastAPI → LangGraph (interpréter, transition, restitution) → Groq pour la classification, Qdrant pour la lecture exacte. L'API possède un réseau privé et une interface réseau sortante ; Qdrant et `seed` restent uniquement sur le réseau privé. Ce réseau sortant n'est pas une liste blanche de domaines. La clé Groq est côté serveur uniquement. Le modèle ne reçoit que l'étape, la question et le texte libre fictif ; ni identifiant de session ni coordonnées ne sont ajoutés au corps de requête. Le texte libre peut néanmoins contenir des données personnelles : la consigne de simulation ne constitue pas une anonymisation technique. Aucun usage réel n'est autorisé.

Groq reçoit un schéma JSON strict adapté à l'étape, mais une classe syntaxiquement valide peut être sémantiquement fausse. Les réponses libres Oui/Non demandent confirmation ; les boutons sont déterministes. Une panne du fournisseur ne déclenche ni basculement silencieux vers un autre modèle ni génération médicale. Le délai réseau est borné et les erreurs ne sont pas renvoyées brutes au client. Le référentiel est comparé au manifeste local, sans recherche sémantique pendant une intervention. BGE-M3 et recherche hybride documentaire ne sont pas implémentés dans ce sprint.

Les sessions sont temporaires en mémoire (500 maximum, expiration après une heure sur accès, un seul processus). Une transition prend un instantané et ne peut écrire si la révision a changé entre-temps. Une suspension peut donc invalider une réponse en cours ; le navigateur ignore également les réponses tardives. Des requêtes concurrentes peuvent cependant encore consommer des appels Groq avant le rejet de leur résultat. La limitation du débit, la persistance SQLite, la reprise durable, le GPS, le vrai appel natif, le bilan, les autres protocoles, la voix et le multilinguisme restent à réaliser. Ne pas exposer cette démo sur Internet.

## 5. Tests et recette

```bash
python -m pytest -q
node --check frontend/public/app.js
node --check frontend/public/sw.js
# Installer Chromium au besoin : python -m playwright install chromium
python scripts/browser_smoke.py
python scripts/browser_live.py
```

Les deux scripts navigateur lancent leur propre serveur local sur le port 8765 ; `browser_smoke.py` utilise un pont HTTP et ne teste pas le service worker, `browser_live.py` utilise le vrai navigateur HTTP. Les tests unitaires/API n'ont pas besoin d'une clé, même si `.env` existe. Les résultats obtenus dans le sandbox sont dans `docs/`. Voir `docs/BILAN_SPRINT1.md` et `docs/RECETTE.md` pour les contrôles restant à exécuter.

## 6. Routes et structure

- `GET /api/health` : configuration active, pas un test de disponibilité des dépendances.
- `POST /api/sessions` : création ; `GET /api/sessions/{id}` : état ; `DELETE` sur la même route : suppression.
- `POST /api/sessions/{id}/turn` accepte `{revision, action, text}`. La liste `options` inclut désormais `message` pour autoriser la saisie et `change` pour abandonner l’évaluation courante. Le serveur retourne 409 si la révision est obsolète ou la transition interdite.

`backend/app/` : API, modèle, référentiel et workflow ; `backend/data/` : protocole de simulation ; `frontend/public/` : UI et shell PWA ; `tests/`, `scripts/` : tests ; `docs/` : bilan et recette. La clé de session temporaire ne doit pas être partagée.

Références : [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs), [Groq données](https://console.groq.com/docs/your-data), [Groq quotas](https://console.groq.com/docs/rate-limits), [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview), [Qdrant](https://qdrant.tech/documentation/), [Croix-Rouge américaine](https://www.redcross.org/take-a-class/resources/learn-first-aid/bleeding-life-threatening-external).
