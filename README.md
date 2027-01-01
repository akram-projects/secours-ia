# SecoursIA

SecoursIA est une application web de simulation de premiers secours développée par l’équipe 18. Vous décrivez une situation fictive en français et suivez un parcours pour adulte (hémorragie, suspicion d’arrêt cardiaque ou étouffement).

> **Exercice fictif uniquement.** Les consignes ne sont pas validées médicalement. N’utilisez pas de données personnelles. Le bouton **SAMU 141** ouvre le composeur avec un numéro réel. Ne lancez aucun appel pour un exercice.

## Appel et reprise au Maroc

Le bouton **SAMU 141** utilise le numéro d’aide médicale urgente indiqué par [Sehati](https://sehati.gov.ma/numeros_utiles) et le [ministère de la Santé](https://www.sante.gov.ma/Pages/actualites.aspx?idactu=749). La destination est fixe. Le bouton suspend le guidage et demande au téléphone d’ouvrir le composeur. Vous décidez de lancer l’appel. La fiche hémorragie `0.2-demo` conserve son rappel de simulation en attendant la validation d’une nouvelle version.

Au retour dans le même onglet, même après rechargement, l’application vérifie la session. Elle ne connaît pas l’issue de l’appel. Si un professionnel vous guide, indiquez le relais et suivez ses consignes. Sinon, **Reprendre sans guidage professionnel** démarre une nouvelle évaluation. En cas de coupure, **Réessayer** synchronise la pause sans rouvrir le composeur. La restauration nécessite le stockage de session du navigateur et une session serveur encore valide.

Si un tiers a déjà appelé, utilisez directement **Un opérateur me guide** ou **Les secours sont sur place**, même pendant le traitement d’une réponse. Ces choix suspendent le guidage sans ouvrir le composeur. **Terminer** permet de clôturer le parcours et de conserver l’accès au bilan tant que la session est valide.

## Lieu et bilan

- **Lieu de l’incident** accepte une adresse, un repère ou les deux. Sur un navigateur compatible en contexte sécurisé, **Obtenir ma position GPS** demande votre autorisation pour une mesure ponctuelle. Vérifiez le lieu avant de le confirmer. La confirmation remplace le lieu enregistré pour la session. Le refus du GPS et l’absence de lieu laissent le guidage disponible.
- **Déclarer ce geste dans le bilan** permet de confirmer séparément le geste de la fiche affichée. **Suite** ne déclare aucun geste. La déclaration conserve la référence de la fiche. Si celle-ci n’est plus disponible dans la bonne version, le serveur refuse la déclaration.
- **Bilan pour les secours** affiche la synthèse du serveur pendant le parcours, en pause et après clôture. Après une coupure pendant l’enregistrement du lieu, l’application vérifie le lieu et recharge le bilan ouvert. Utilisez **Actualiser le bilan** après une déclaration faite directement via l’API.
- **Copier le bilan** inclut le lieu confirmé et la mention de simulation. Si le navigateur refuse la copie, le texte peut être sélectionné manuellement. Aucun envoi automatique aux secours n’est effectué.

Le lieu confirmé est conservé par le serveur avec la session. **Nouvelle session** supprime la précédente, y compris son bilan. Les brouillons disparaissent au rechargement. Pour les essais, utilisez des données fictives et simulez le GPS et le composeur comme dans les scripts de test du navigateur.

## Interface et dictée · S3-01

Le sélecteur propose le français, l’arabe standard et la darija. L’interface et le bilan changent de langue immédiatement. Le choix est conservé dans l’onglet. Les fiches, les questions d’origine, les gestes et les saisies du témoin conservent leur texte exact. Les traductions de l’interface doivent encore être relues.

**Langue du parcours.** La session en cours conserve sa langue. Si elle diffère de celle de l’interface, un rappel indique dans quelle langue répondre. Pour la prochaine session, le client utilise la langue sélectionnée si elle figure dans `GET /api/health` sous `languages`, sinon le français. Il la précise dans `POST /api/sessions` via `{"language":"fr"}`, `ar` ou `ary`. La démo propose actuellement les parcours en français. S3-05 et S3-07 doivent fournir les classificateurs et les fiches correspondantes. Les tests des variantes utilisent des données fictives.

**Dictée.** Lorsque le service est disponible, choisissez **Dicter une réponse**, autorisez le micro puis utilisez **Arrêter et transcrire**. Relisez le brouillon, corrigez-le et appuyez sur **Envoyer**. La dictée ne valide aucune réponse. Écrire, annuler, changer de langue, quitter la page ou interrompre le parcours annule la capture ou la transcription en cours. La saisie manuelle reste disponible.

**Accord à confirmer avec S3-03.** Le bouton est désactivé tant que `GET /api/health` n’annonce pas `transcription: true`. L’adaptateur provisoire de `frontend/public/capture.js` prévoit `POST /api/transcriptions` en multipart avec `audio` (format natif du navigateur) et `language` (langue du parcours). Il attend `{"text":"…"}`. La capture est limitée à 20 secondes et l’envoi à 5 Mio. Le client ne conserve aucun fichier sonore. Les essais automatisés simulent le micro et le service.

## Lecture et interruptions · S3-02

**Activer le mode vocal** permet de dicter la description initiale et de lire les questions et les consignes disponibles. Le micro peut s’ouvrir après la fin d’une question. Une consigne, une confirmation en attente ou un échec de lecture ne déclenchent aucune écoute automatique. **Répéter la fiche** interrompt le micro avant la lecture. La dictée manuelle reste possible lorsque le service de transcription est disponible.

La détection de fin de parole analyse le niveau sonore dans le navigateur. Après environ 1,1 seconde de silence suivant la parole, le brouillon est demandé au service de transcription. Une absence de parole détectée pendant 6 secondes annule la capture. Si l’analyse audio est indisponible, utilisez **Arrêter et transcrire**. Ces seuils restent à éprouver sur téléphone et en milieu bruyant.

Un changement d’étape annule les opérations précédentes. L’appel, le relais, la clôture, le changement de langue et le passage en arrière-plan coupent le son et désactivent le mode vocal. La reprise est volontaire. Aucun enregistrement de l’utilisateur n’est mis en cache.

**Accord à confirmer avec S3-08.** Le manifeste `frontend/public/audio-manifest.js` est vide en attendant les enregistrements relus. Chaque entrée de `recordings` doit associer exactement `protocol_id`, `version`, `language` et `node_id` à un champ `file` relatif au dossier `frontend/public/audio/`. Une fiche sans correspondance unique reste lisible à l’écran. Aucun fichier de remplacement n’est généré. Les tests injectent des références fictives et simulent le lecteur.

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

La deuxième commande charge et vérifie toutes les fiches des protocoles présents dans `backend/data/`. Si Qdrant démarre encore, attendez quelques secondes et relancez cette commande. Répétez-la après chaque changement de version du protocole.

### 4. Essayer le parcours

Ouvrez **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. Cliquez sur **Essayer un exemple**, puis sur **Envoyer**. La première question attendue est « La scène est-elle sûre pour vous ? ». Tapez `oui` pour tester la confirmation ou utilisez les boutons.

En cas de problème, consultez [l’état des services](http://127.0.0.1:8000/api/health/ready). Pour arrêter la démo en conservant les fiches, exécutez `docker compose down`.

## Tests de l’interface

Dans `frontend/`, avec Node.js 22, lancez `npm ci`, `npm test` et `npm run build`. Les tests Node simulent les API du navigateur et du serveur. Pour les parcours React avec FastAPI, utilisez `python scripts/browser_smoke.py` puis `python scripts/browser_live.py` dans une copie de test isolée avec les dépendances Python, Chromium et une base SQLite temporaire. Ces scripts interceptent le composeur, le GPS et le presse-papiers.
