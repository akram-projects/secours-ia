# SecoursIA — Guide de recette du sprint 1

[Première installation](../README.md#lancer-la-démo-locale) · [Bilan du sprint](BILAN_SPRINT1.md)

Effectuez les essais avec des situations fictives. Les contrôles locaux fonctionnent sans clé et sans appel à Groq. Exécutez les commandes à la racine du dépôt. Pour les commandes Python, activez l’environnement du README.

## Vérifier le parcours dans le navigateur

Lancez la démo locale et ouvrez [l’application](http://127.0.0.1:8000). Choisissez « Essayer un exemple », puis « Envoyer ». Utilisez « Nouvelle session » pour repartir du début entre les scénarios.

| Essai | Résultat attendu |
| --- | --- |
| Afficher la page à 360 pixels de large | Le champ de saisie et « Simuler l’appel » sont visibles sans défilement horizontal. |
| Taper `oui` à la première question | La question reste visible jusqu’à confirmation ou correction. |
| Sélectionner « Non » à la première question | La fiche d’orientation apparaît. Aucun bouton « Suite » n’est proposé. |
| Sélectionner « Je ne sais pas » deux fois à la première question | Une clarification est proposée, puis le parcours s’arrête. |
| Sélectionner « Oui » aux cinq vérifications du scénario fictif | La première consigne s’affiche. « À propos de SecoursIA » indique la version `0.2-demo` et l’étape `pressure`. |
| Choisir « La situation a changé » pendant le guidage | La fiche disparaît. Une nouvelle description est attendue. |
| Simuler l’appel puis reprendre | La pause masque la fiche. La reprise demande une nouvelle évaluation. |

## Exécuter les tests

Installez les dépendances complètes pour inclure LangGraph. La commande suivante mesure aussi la couverture du serveur.

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-test.txt pytest-cov
python -m pytest -q --cov=app --cov-report=term-missing
```

Pour les contrôles de l’interface, installez Chromium si nécessaire et lancez les deux scripts.

```bash
python -m playwright install chromium
python scripts/browser_smoke.py
python scripts/browser_live.py
```

Le premier script transmet les requêtes du navigateur à FastAPI en mémoire. Le second lance Uvicorn sur le port 8765 et vérifie aussi le cache, la coupure réseau et la reconnexion. Les captures sont écrites dans `playwright-report/`. Sur un téléphone, vérifiez également la lisibilité et l’accès aux boutons avec le clavier ouvert.

Les modules JavaScript et les styles sont servis directement depuis `frontend/public/`. Pour reconstruire les bibliothèques React fournies avec le dépôt, utilisez Node.js 22 et exécutez `npm --prefix frontend ci` puis `npm --prefix frontend run build`.

## Tester LangGraph et Qdrant avec Docker Compose

Utilisez Docker Compose v2 dans une copie isolée du dépôt. Arrêtez le serveur Python local s’il occupe le port 8000. Le nom de projet `secoursia-recette` sépare les conteneurs et le volume de test du déploiement habituel. Créez un fichier de configuration de test **hors du dépôt**, par exemple `../secoursia-test.env`, à partir des noms de variables de [`.env.example`](../.env.example).

- Choisissez `CLASSIFIER=fixture` et `ALLOW_SYNTHETIC_CLOUD=0` pour cette recette sans Groq.
- Définissez deux valeurs temporaires distinctes pour `QDRANT_WRITE_KEY` et `QDRANT_READ_KEY`. L’API utilise la clé de lecture et le service d’ingestion utilise celle d’écriture.
- Gardez les secrets hors de Git. Ne partagez ni la configuration Compose développée ni les URL contenant un jeton de session.

```bash
docker compose -p secoursia-recette --env-file ../secoursia-test.env up -d --build qdrant api
docker compose -p secoursia-recette --env-file ../secoursia-test.env --profile tools run --build --rm seed
docker compose -p secoursia-recette --env-file ../secoursia-test.env exec api python scripts/live_smoke.py --classifier fixture
```

Le service `seed` doit confirmer la vérification de neuf fiches. Si Qdrant démarre encore, attendez quelques secondes et relancez la deuxième commande. **Relancez l’ingestion pour passer à `0.2-demo`** car la version intervient dans chaque identifiant. Le script vérifie les transitions, la pause et la reprise, puis supprime la session de test.

Avec Podman Compose, le programme correspondant est `podman-compose`. Le fichier [compose.yaml](../compose.yaml) réserve Qdrant au réseau privé et publie l’API sur `127.0.0.1:8000`. Pour arrêter les services en conservant le volume Qdrant, exécutez `docker compose -p secoursia-recette --env-file ../secoursia-test.env down`.

### Essais de panne

1. Dans la copie de test, atteignez une consigne puis exécutez `docker compose -p secoursia-recette --env-file ../secoursia-test.env stop qdrant`.
2. Cliquez sur « Suite ». Vérifiez que le guidage est suspendu et que l’ancienne fiche a disparu.
3. Exécutez `docker compose -p secoursia-recette --env-file ../secoursia-test.env start qdrant`. Attendez le retour à `ready` sur [la route de disponibilité](http://127.0.0.1:8000/api/health/ready). La reprise doit demander une nouvelle description.

## Essai facultatif avec Groq

**Cet essai transmet du texte à un service externe et consomme du quota.** Utilisez uniquement des données fictives. Vérifiez les [limites du compte](https://console.groq.com/docs/rate-limits) avant de lancer l’essai.

Dans la configuration de test, choisissez `CLASSIFIER=groq`, `ALLOW_SYNTHETIC_CLOUD=1` et `GROQ_MODEL=openai/gpt-oss-20b`. Fournissez `GROQ_API_KEY` au serveur. Avec Qdrant déjà alimenté, relancez le service API pour appliquer ces paramètres.

```bash
docker compose -p secoursia-recette --env-file ../secoursia-test.env up -d api
docker compose -p secoursia-recette --env-file ../secoursia-test.env exec api python scripts/live_smoke.py
```

Ce parcours utilise une seule classification distante. Pour évaluer le modèle séparément, [`evaluate_groq.py`](../scripts/evaluate_groq.py) propose 12 exemples espacés de sept secondes par défaut. En cas d’erreur 429, attendez le rétablissement du quota avant un autre essai.

<details>
<summary>Isoler Groq sans Docker ni Qdrant</summary>

Définissez les paramètres dans un terminal dédié. Saisissez la clé à l’invite masquée.

**Bash**

```bash
export APP_MODE=demo CLASSIFIER=groq ALLOW_SYNTHETIC_CLOUD=1
export GROQ_MODEL=openai/gpt-oss-20b GRAPH_ENGINE=python PROTOCOL_REPOSITORY=json
read -rs -p 'Clé Groq ' GROQ_API_KEY
export GROQ_API_KEY
```

**PowerShell**

```powershell
$env:APP_MODE='demo'
$env:CLASSIFIER='groq'
$env:ALLOW_SYNTHETIC_CLOUD='1'
$env:GROQ_MODEL='openai/gpt-oss-20b'
$env:GRAPH_ENGINE='python'
$env:PROTOCOL_REPOSITORY='json'
$env:GROQ_API_KEY=[System.Net.NetworkCredential]::new('',(Read-Host 'Clé Groq' -AsSecureString)).Password
```

Dans ce terminal, reprenez la commande Uvicorn du README. Depuis un second terminal avec l’environnement Python activé, exécutez `python scripts/live_smoke.py --graph python --repository json`. Arrêtez le serveur et fermez le terminal dédié à la fin de l’essai.

</details>

## Comprendre les réponses de l’API

La [documentation interactive](http://127.0.0.1:8000/docs) expose les schémas de requête et de réponse du serveur lancé localement.

| Route | Comportement attendu |
| --- | --- |
| `GET /api/health` | Configuration active du processus, sans appel aux dépendances. |
| `GET /api/health/ready` | HTTP 200 si les trois contrôles réussissent, HTTP 503 sinon. Le champ `checks` détaille `classifier`, `graph` et `repository`. |
| `POST /api/sessions` | HTTP 201 avec la vue initiale et `session_id`. À capacité maximale, HTTP 503 avec `session_capacity`. |
| `GET /api/sessions/{token}` | Dernière vue enregistrée. |
| `POST /api/sessions/{token}/turn` | Nouvelle vue après une action autorisée. |
| `DELETE /api/sessions/{token}` | HTTP 204, même si la session a déjà disparu. |

Le contrôle de disponibilité limite chaque vérification à trois secondes. En mode distant, il consulte le catalogue Groq sans inférence, exécute le graphe sur une pause et vérifie les neuf fiches Qdrant. Le champ `clinical_ready` reste à `false`.

Exemple de premier tour fictif

```json
{"revision": 0, "action": "message", "text": "Un adulte saigne abondamment du bras"}
```

Utilisez la dernière `revision` reçue et une action de `options`. Le texte est obligatoire pour `message`, avec une limite de 500 caractères. Omettez-le pour les boutons.

- **HTTP 200 avec `error: true`** indique une vue de repli sans fiche. Lisez `error_code` pour distinguer `classifier_unavailable`, `protocol_unavailable` et `protocol_mismatch`.
- **HTTP 404** avec `session_not_found` indique une session absente ou expirée. **HTTP 409** indique un conflit de révision, une action interdite ou un tour en cours. Relisez l’état sans rejouer le texte sur une nouvelle question.
- **HTTP 422** indique une requête invalide. **HTTP 500** signale une panne imprévue. Le corps d’erreur contient les champs `code` et `detail`.
