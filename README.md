# SecoursIA

SecoursIA est une application web de simulation de premiers secours développée par l’équipe 18. Vous décrivez une situation fictive en français, en arabe standard ou en darija marocaine et suivez un parcours pour adulte (hémorragie, suspicion d’arrêt cardiaque ou étouffement).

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

## Interface, langues et dictée

Le sélecteur propose le français (`fr`), l’arabe standard (`ar`) et la darija marocaine (`ary`), avec passage automatique en lecture de droite à gauche (RTL) pour l’arabe et la darija. L’interface et les libellés du bilan changent de langue immédiatement et le choix est conservé dans l’onglet. Les fiches, les questions d’origine, les gestes déclarés et les saisies du témoin conservent leur texte exact. Les traductions de l’interface et des protocoles sont des brouillons de simulation, non relus ni validés médicalement ; elles doivent être revues par des personnes compétentes avant tout usage.

**Langues disponibles et session.** Le backend fournit les catalogues français (`fr`), arabe standard (`ar`) et darija marocaine (`ary`). Le champ `languages` de `GET /api/health` indique les langues effectivement activées : une langue n’est activée qu’avec les trois protocoles et son classificateur dédié. Les fiches conservent les identifiants, versions, sources et transitions du français.

La session en cours garde sa langue jusqu’à la création d’une nouvelle session. Si elle diffère de celle de l’interface, un rappel indique dans quelle langue répondre. À la création d’une session, le client envoie à `POST /api/sessions` la langue sélectionnée si elle figure dans `languages` de `GET /api/health`, sinon le français. L’API accepte par exemple `{"language":"ar"}`. En l’absence de langue, les nouvelles sessions et les anciennes sessions SQLite utilisent le français. Une demande explicite pour une langue indisponible reçoit le statut HTTP 422. La langue est conservée avec la session et les références des fiches du bilan.

Avec `CLASSIFIER=fixture`, des formulations fictives limitées en français, arabe et darija permettent un essai local sans transmettre de texte à un fournisseur. Ce classificateur de démonstration ne comprend pas librement ces langues. Avec `CLASSIFIER=groq`, le texte fictif est envoyé à Groq uniquement si l’autorisation explicite correspondante (`ALLOW_SYNTHETIC_CLOUD=1`) est activée ; ses résultats ne constituent pas une validation linguistique ou médicale.

**Dictée.** Lorsque le service de transcription est disponible (`GET /api/health` annonce `transcription: true`), choisissez **Dicter une réponse**, autorisez le micro puis utilisez **Arrêter et transcrire**. Relisez le brouillon, corrigez-le et appuyez sur **Envoyer**. La dictée ne valide aucune réponse. Écrire, annuler, changer de langue, quitter la page ou interrompre le parcours annule la capture ou la transcription en cours. La saisie manuelle reste disponible.

Le navigateur demande l’arrêt de l’enregistrement après 19,5 secondes pour garder une marge avant la limite de 20 secondes du serveur. Il envoie uniquement le son et la langue du parcours à `POST /api/transcriptions` et ne conserve aucun fichier sonore. Les essais automatisés simulent le micro et le service. La lecture audio et les interruptions de lecture sont livrées séparément dans S3-02.

## Démarrer avec Docker Compose (Nginx + HTTPS)

Installez **Docker avec Compose v2** et démarrez Docker. Compose construit l’interface React et lance **Nginx (HTTPS)**, **FastAPI + LangGraph** et **Qdrant** (sur un réseau privé interne sans exposition sur l’hôte). Vous pouvez essayer le parcours sans installer Python ou Node.js et sans compte Groq.

### 1. Récupérer le projet

```bash
git clone https://github.com/akram-projects/secours-ia.git
cd secours-ia
```

### 2. Configurer les secrets (`.env`) et le certificat TLS

1. Dupliquez [`.env.example`](.env.example) sous le nom `.env` à la racine du projet. Ne publiez jamais ce fichier ; toutes les clés restent côté serveur.
   - **Qdrant** — remplacez `QDRANT_WRITE_KEY` et `QDRANT_READ_KEY` par deux secrets aléatoires différents.
   - **Premier essai sans Groq** — choisissez `CLASSIFIER=fixture` et `ALLOW_SYNTHETIC_CLOUD=0`. Laissez `GROQ_API_KEY` vide.
   - **Option avec Groq** — choisissez `CLASSIFIER=groq` et `ALLOW_SYNTHETIC_CLOUD=1`, renseignez `GROQ_API_KEY` et gardez `GROQ_MODEL=openai/gpt-oss-20b`. Ce mode transmet les textes à Groq et consomme du quota.
2. Générez un certificat HTTPS local pour `localhost` et, si vous testez depuis un smartphone sur le réseau local, ajoutez l’adresse IP de votre machine :
   ```bash
   ./scripts/generate_tls_cert.sh 192.168.1.50
   ```
   *(Avec `mkcert`, l’autorité locale `rootCA.pem` peut être installée sur le smartphone pour éviter les blocages de permissions liés aux certificats auto-signés. À défaut, le conteneur Nginx génère un certificat auto-signé de secours au démarrage si `nginx/certs/server.crt` est absent.)*

### 3. Lancer les services et charger le protocole

Exécutez les commandes depuis la racine du dépôt. Avec Podman Compose, remplacez `docker compose` par `podman-compose` (pensez à ouvrir le port `443/tcp` dans le pare-feu local pour l’accès smartphone).

```bash
docker compose up -d --build qdrant api nginx
docker compose --profile tools run --build --rm seed
```

La deuxième commande charge et vérifie toutes les fiches des protocoles présents dans `backend/data/`. Si Qdrant démarre encore, attendez quelques secondes et relancez cette commande. Répétez-la après chaque changement de version du protocole.

### 4. Essayer le parcours et vérifier sur smartphone

- **Ordinateur** : ouvrez **`https://localhost`** (le port HTTP `80` redirige automatiquement vers HTTPS `443`). Cliquez sur **Essayer un exemple**, puis sur **Envoyer**. La première question attendue est « La scène est-elle sûre pour vous ? ». Consultez l’état des services sur **`https://localhost/api/health/ready`**.
- **Smartphone (même réseau Wi-Fi)** : ouvrez **`https://<IP-LAN>`** (ex. `https://192.168.1.50`), vérifiez le certificat HTTPS (contexte sécurisé requis par les navigateurs mobiles pour la géolocalisation et le microphone), puis contrôlez :
  1. **Permissions GPS** : ouvrez **Lieu de l’incident** → **Obtenir ma position GPS**, vérifiez la demande d’autorisation, puis vérifiez que le refus ou l’absence de GPS laisse le guidage et la saisie manuelle disponibles.
  2. **Permission microphone** (si activée dans votre branche UI) : vérifiez la demande d’autorisation micro et le repli vers la saisie textuelle en cas de refus.
  3. **Bouton d’appel SAMU 141** : une fois l’interface chargée, vérifiez que le bouton **SAMU 141** reste immédiatement cliquable et ouvre le composeur sans attendre de réponse du LLM (et sans appeler réellement ce numéro lors d’un exercice).

Pour arrêter la démo en conservant les volumes Qdrant et SQLite, exécutez `docker compose down`.

### Garanties de sécurité du déploiement

- **Réseau privé** : `qdrant` est isolé sur le réseau Docker `private` (`internal: true`) sans port publié ; `nginx` est uniquement relié à `api` sur `proxy`.
- **Limitation de débit & en-têtes** : Nginx limite le débit par IP (`429` JSON) sur `/api/sessions`, `/api/sessions/*/turn`, `/api/transcribe` et `/api/`, complète les limites applicatives FastAPI, impose `Permissions-Policy: geolocation=(self), microphone=(self)` et `Cache-Control: no-store` sur l’API.
- **Zéro journalisation sensible** : Nginx (`access_log off`) et Uvicorn (`--no-access-log`) ne journalisent ni les jetons de session dans les URL, ni les textes saisis, ni les coordonnées GPS, ni les fichiers audio.

## Transcription locale (S3-03)

Compose active Faster-Whisper avec le modèle multilingue `small` sur CPU en `int8`. Au démarrage, le serveur prépare le modèle en arrière-plan dans le volume `whisper_models`. Le premier téléchargement nécessite une connexion. Le parcours textuel reste disponible pendant ce temps. Si une dictée expire, réessayez après le téléchargement. Pour préparer le modèle à l’avance ou vérifier son chargement, utilisez cette commande après la construction de l’image.

```bash
docker compose run --rm --no-deps api python scripts/evaluate_whisper.py --prepare
```

Hors Compose, installez `backend/requirements.txt` et sélectionnez `TRANSCRIBER=faster_whisper`. Le mode par défaut hors Compose, `fixture`, renvoie des exemples fixes pour les tests et laisse le micro désactivé. Le champ `transcription` de `GET /api/health` indique la configuration. Cette route ne charge pas le modèle.

`POST /api/transcriptions` attend un formulaire multipart avec le fichier `audio` et la langue de la session dans `language` (`fr`, `ar` ou `ary`). Pour la darija, Whisper utilise le modèle arabe et la réponse conserve `ary`. La qualité en darija reste à évaluer. L’ancienne route `/api/transcribe` avec le champ `file` reste compatible.

Envoyez uniquement des enregistrements fictifs. Le serveur limite le son à **5 Mio et 20 secondes**. Il décode localement les formats du navigateur, dont WebM, Ogg et MP4, et ferme le fichier reçu avant la transcription. Le délai par défaut de 18 secondes laisse une marge avant l’expiration côté client à 20 secondes. `MAX_AUDIO_BYTES` permet de réduire la taille autorisée et `TRANSCRIBE_TIMEOUT_SECONDS` règle le délai.

La réponse contient `text`, `language`, `latency_ms`, `audio_duration_ms` et `clinical_ready: false`. Une transcription vide ou supérieure à 500 caractères est refusée. Le texte reste un brouillon à vérifier avant l’envoi. La transcription seule ne modifie aucune session et n’envoie aucun son à Groq.

Pour mesurer les temps de chargement et de transcription, utilisez des fichiers fictifs préfixés par `fr_`, `ar_` ou `ary_`. Le script affiche aussi le texte reconnu.

```bash
python scripts/evaluate_whisper.py --dir ./whisper_samples
```

## Tests de l’interface

Dans `frontend/`, avec Node.js 22, lancez `npm ci`, `npm test` et `npm run build`. Les tests Node simulent les API du navigateur et du serveur. Pour les parcours React avec FastAPI, utilisez `python scripts/browser_smoke.py` puis `python scripts/browser_live.py` dans une copie de test isolée avec les dépendances Python, Chromium et une base SQLite temporaire. Ces scripts interceptent le composeur, le GPS et le presse-papiers.
