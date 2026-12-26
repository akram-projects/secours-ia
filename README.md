# SecoursIA

SecoursIA est une application web de simulation de premiers secours développée par l’équipe 18. Au sprint 1, vous jouez le rôle d’un témoin face à une hémorragie externe sévère chez un adulte. Vous décrivez la situation en français et suivez un protocole interactif.

> **Exercice fictif uniquement.** Les consignes ne sont pas validées médicalement. L’application ne passe aucun appel. N’utilisez pas de données personnelles.

## Démarrer avec Docker Compose

Installez **Docker avec Compose v2** et démarrez Docker. Compose construit l’interface React et lance FastAPI, LangGraph et Qdrant. Vous pouvez essayer le parcours sans installer Python ou Node.js et sans compte Groq.

### 1. Récupérer le projet

```bash
git clone https://github.com/akram-projects/secours-ia.git
cd secours-ia
```

### 2. Configurer la démo

Si vous avez déjà une configuration fonctionnelle, passez à l’étape 3. Sinon, dupliquez [`.env.example`](.env.example) sous le nom `.env` à la racine du projet. Ne publiez jamais ce fichier.

- **Qdrant** — remplacez `QDRANT_WRITE_KEY` et `QDRANT_READ_KEY` par deux secrets aléatoires différents, par exemple deux mots de passe générés localement.
- **Premier essai sans Groq** — choisissez `CLASSIFIER=fixture` et `ALLOW_SYNTHETIC_CLOUD=0`. Laissez `GROQ_API_KEY` vide.
- **Option avec Groq** — choisissez plutôt `CLASSIFIER=groq` et `ALLOW_SYNTHETIC_CLOUD=1`, renseignez `GROQ_API_KEY` et gardez `GROQ_MODEL=openai/gpt-oss-20b`. Ce mode transmet les textes à Groq et consomme du quota.

### 3. Lancer les services et charger le protocole

Exécutez les commandes depuis la racine du dépôt. Avec Podman Compose, remplacez `docker compose` par `podman-compose`.

```bash
docker compose up -d --build qdrant api
docker compose --profile tools run --build --rm seed
```

La deuxième commande charge et vérifie **9 fiches**. Si Qdrant démarre encore, attendez quelques secondes et relancez cette commande. Répétez-la après chaque changement de version du protocole.

### 4. Essayer le parcours

Ouvrez **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. Cliquez sur **Essayer un exemple**, puis sur **Envoyer**. La première question attendue est « La scène est-elle sûre pour vous ? ». Tapez `oui` pour tester la confirmation ou utilisez les boutons.

En cas de problème, consultez [l’état des services](http://127.0.0.1:8000/api/health/ready). Pour arrêter la démo en conservant les fiches, exécutez `docker compose down`.

## Documentation

- [Bilan du sprint 1](docs/BILAN_SPRINT1.md) — réalisations, architecture, résultats et limites.
- [Guide de développement](docs/DEVELOPPEMENT.md) — lancement sans Docker et tests automatisés.
- [API interactive](http://127.0.0.1:8000/docs) — disponible quand le serveur est lancé.
