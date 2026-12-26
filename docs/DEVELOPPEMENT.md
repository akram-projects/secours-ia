# Développement local sans Docker

Pour utiliser SecoursIA avec LangGraph et Qdrant, suivez le [démarrage avec Docker Compose](../README.md#démarrer-avec-docker-compose). Cette variante légère utilise le moteur Python, le classificateur de test et les fiches JSON du dépôt. FastAPI sert directement l’interface React déjà incluse.

## Lancer la démo locale

Utilisez **Python 3.12 ou 3.13**. Depuis la racine du dépôt, créez et activez un environnement virtuel.

**Linux et macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Dans le même terminal, installez les dépendances et démarrez le serveur.

```bash
python -m pip install -r backend/requirements-demo.txt
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Ouvrez [SecoursIA](http://127.0.0.1:8000) et choisissez **Essayer un exemple**. Le classificateur de test reconnaît un nombre limité de formulations françaises. Réservez la démo aux cas fictifs, sans données personnelles. Pour arrêter le serveur, utilisez `Ctrl+C`.

## Exécuter les tests

Les dépendances complètes permettent de tester aussi LangGraph. La suite simule les échanges avec Groq et Qdrant et fonctionne sans clé.

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-test.txt
python -m pytest -q
```

Pour tester l’interface dans Chromium, exécutez les commandes suivantes.

```bash
python -m playwright install chromium
python scripts/browser_smoke.py
python scripts/browser_live.py
```

Le premier script utilise FastAPI en mémoire. Le second démarre son propre serveur sur le port 8765 et vérifie aussi le cache de la PWA et la reconnexion. Les captures se trouvent dans `playwright-report/`.

Les modifications des modules JavaScript et des styles de `frontend/public/` sont servies directement. Pour reconstruire les bibliothèques React fournies avec le dépôt, utilisez Node.js 22 et lancez `npm --prefix frontend ci` puis `npm --prefix frontend run build`.
