# SecoursIA

SecoursIA est une application web de simulation de premiers secours développée par l’équipe 18. Au sprint 1, vous jouez le rôle d’un témoin face à une hémorragie externe sévère chez un adulte. Vous décrivez la situation en français et suivez un protocole interactif.

> **Exercice fictif uniquement.** Les consignes ne sont pas validées médicalement. L’application ne passe aucun appel. N’utilisez pas de données personnelles.

## Lancer la démo locale

Utilisez **Python 3.12 ou 3.13**. FastAPI sert l’interface React déjà incluse. La configuration par défaut fonctionne sans clé API, Docker ni Node.js.

Si vous avez déjà le dépôt, ouvrez un terminal à sa racine. Sinon, récupérez-le avec Git.

```bash
git clone https://github.com/akram-projects/secours-ia.git
cd secours-ia
```

Créez et activez un environnement Python.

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

Ouvrez **[http://127.0.0.1:8000](http://127.0.0.1:8000)** dans le navigateur. Pour arrêter le serveur, utilisez `Ctrl+C` dans le terminal.

## Essayer le premier scénario

1. Cliquez sur **Essayer un exemple**, puis sur **Envoyer**. Le classificateur local reconnaît un vocabulaire limité.
2. Vérifiez que la première question est « La scène est-elle sûre pour vous ? ».
3. Tapez `oui` puis confirmez l’interprétation. Les boutons permettent aussi de répondre directement.
4. Cliquez sur **Simuler l’appel**. La question disparaît. À la reprise, l’application demande une nouvelle description.

## Pour aller plus loin

- [Bilan du sprint 1](docs/BILAN_SPRINT1.md) — réalisations, architecture, résultats et limites.
- [Guide de recette](docs/RECETTE.md) — tests automatisés, lancement avec Docker Compose et essais facultatifs avec Groq.
- [Documentation interactive de l’API](http://127.0.0.1:8000/docs) — accessible quand le serveur est lancé.
