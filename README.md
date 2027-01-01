# SecoursIA

SecoursIA est une application web de simulation de premiers secours développée par l’équipe 18. Vous décrivez une situation fictive en français, en arabe standard ou en darija marocaine et suivez un parcours pour adulte (hémorragie, suspicion d’arrêt cardiaque ou étouffement).

> **Exercice fictif uniquement.** Les consignes ne sont pas validées médicalement. N’utilisez pas de données personnelles. Le bouton **SAMU 141** ouvre le composeur avec un numéro réel. Ne lancez aucun appel pour un exercice.

## Appel et reprise au Maroc

Le bouton **SAMU 141** utilise le numéro d’aide médicale urgente indiqué par [Sehati](https://sehati.gov.ma/numeros_utiles) et le [ministère de la Santé](https://www.sante.gov.ma/Pages/actualites.aspx?idactu=749). La destination est fixe. Le bouton suspend le guidage et demande au téléphone d’ouvrir le composeur. Vous décidez de lancer l’appel. Un rappel de simulation précède les messages de contact et les consignes à l’écran.

Au retour dans le même onglet, même après rechargement, l’application vérifie la session. Elle ne connaît pas l’issue de l’appel. Si un professionnel vous guide, indiquez le relais et suivez ses consignes. Sinon, **Reprendre sans guidage professionnel** démarre une nouvelle évaluation. En cas de coupure, **Réessayer** synchronise la pause sans rouvrir le composeur. La restauration nécessite le stockage de session du navigateur et une session serveur encore valide.

Le raccourci **Relais** dans la barre supérieure donne accès aux choix de prise en charge. Si un tiers a déjà appelé, utilisez directement **Un opérateur me guide** ou **Les secours sont sur place**, même pendant le traitement d’une réponse. Ces choix suspendent le guidage sans ouvrir le composeur. **Terminer** permet de clôturer le parcours et de conserver l’accès au bilan tant que la session est valide.

## Lieu et bilan

- **Lieu de l’incident** accepte une adresse, un repère ou les deux. Sur un navigateur compatible en contexte sécurisé, **Obtenir ma position GPS** demande votre autorisation pour une mesure ponctuelle. Vérifiez le lieu avant de le confirmer. La confirmation remplace le lieu enregistré pour la session. Le refus du GPS et l’absence de lieu laissent le guidage disponible.
- **Déclarer ce geste dans le bilan** permet de confirmer séparément le geste de la fiche affichée. **Suite** ne déclare aucun geste. La déclaration conserve la référence de la fiche. Si celle-ci n’est plus disponible dans la bonne version, le serveur refuse la déclaration.
- **Bilan pour les secours** affiche la synthèse du serveur pendant le parcours, en pause et après clôture. Après une coupure pendant l’enregistrement du lieu, l’application vérifie le lieu et recharge le bilan ouvert. Utilisez **Actualiser le bilan** après une déclaration faite directement via l’API.
- **Copier le bilan** inclut le lieu confirmé et la mention de simulation. Si le navigateur refuse la copie, le texte peut être sélectionné manuellement. Aucun envoi automatique aux secours n’est effectué.

Le lieu confirmé est conservé par le serveur avec la session. **Nouvelle session** démarre immédiatement si la session est vierge. En présence d’un brouillon, d’un lieu ou d’un bilan, une fenêtre indique ce qui sera supprimé. Son ouverture arrête la lecture, le micro et la transcription en cours. **Annuler** conserve la session et le texte déjà affiché. Relancez la voix manuellement si nécessaire. **Nouvelle simulation** confirme la suppression et démarre dans la langue sélectionnée si elle est disponible. Les brouillons disparaissent au rechargement. Pour les essais, utilisez des données fictives et simulez le GPS et le composeur comme dans les scripts de test du navigateur.

## Interface, langues et dictée

Le sélecteur propose le français (`fr`), l’arabe standard (`ar`) et la darija marocaine (`ary`), avec passage automatique en lecture de droite à gauche (RTL) pour l’arabe et la darija. L’interface et les libellés du bilan changent de langue immédiatement et le choix est conservé dans l’onglet. Les fiches, les questions d’origine, les gestes déclarés et les saisies du témoin conservent leur texte exact. Les traductions de l’interface et des protocoles sont des brouillons de simulation, non relus ni validés médicalement ; elles doivent être revues par des personnes compétentes avant tout usage.

**Langues disponibles et session.** Le backend fournit les catalogues français (`fr`), arabe standard (`ar`) et darija marocaine (`ary`). Le champ `languages` de `GET /api/health` indique les langues effectivement activées : une langue n’est activée qu’avec les trois protocoles et son classificateur dédié. Les fiches conservent les identifiants, versions, sources et transitions du français.

À l’accueil, choisissez la langue avant de commencer. Si elle est disponible, la session vierge redémarre automatiquement dans cette langue. Après une interaction, pendant une opération ou en présence d’un lieu ou d’un brouillon, le parcours en cours garde sa langue. Si elle diffère de celle de l’interface, un rappel indique dans quelle langue répondre. À la création d’une session, le client envoie à `POST /api/sessions` la langue sélectionnée si elle figure dans `languages` de `GET /api/health`, sinon le français. L’API accepte par exemple `{"language":"ar"}`. En l’absence de langue, les nouvelles sessions et les anciennes sessions SQLite utilisent le français. Une demande explicite pour une langue indisponible reçoit le statut HTTP 422. La langue est conservée avec la session et les références des fiches du bilan.

Pour essayer une situation fictive, ouvrez **3 exemples de simulation** sous les commandes vocales de l’accueil. Choisissez **Hémorragie**, **Suspicion d’arrêt cardiaque** ou **Étouffement**. Le texte apparaît dans la langue du parcours. Vous pouvez le corriger avant de sélectionner **Envoyer**. Les exemples disparaissent dès que le champ contient du texte.

Pour les questions sur un objet fiché dans la plaie, la réaction de la personne ou l’absence de respiration normale dans le parcours cardiaque, les boutons décrivent l’observation. Le choix **Je ne sais pas** reste disponible. Si vous répondez par texte ou dictée, vérifiez l’interprétation proposée avant de la confirmer ou de la corriger. L’historique et le bilan reprennent le libellé de l’observation confirmée pour les fiches de la version actuelle.

Avec `CLASSIFIER=fixture`, des formulations fictives limitées en français, arabe et darija permettent un essai local sans transmettre de texte à un fournisseur. Ce classificateur de démonstration ne comprend pas librement ces langues. Avec `CLASSIFIER=groq`, le texte fictif est envoyé à Groq uniquement si l’autorisation explicite correspondante (`ALLOW_SYNTHETIC_CLOUD=1`) est activée ; ses résultats ne constituent pas une validation linguistique ou médicale.

Pour ces trois questions, `fixture` reconnaît aussi les deux observations affichées si vous les reprenez dans la langue du parcours, sur la fiche correspondante. La confirmation reste obligatoire pour toute interprétation de ces réponses saisies ou dictées.

**Dictée.** Lorsque le service de transcription est disponible (`GET /api/health` annonce `transcription: true`), choisissez **Dicter** à côté du champ vide, autorisez le micro puis utilisez **Arrêter et transcrire**. Dès que le champ contient du texte, **Envoyer** remplace **Dicter**. Relisez et corrigez le brouillon avant l’envoi. La dictée ne valide aucune réponse. Écrire, annuler, changer de langue, quitter la page ou interrompre le parcours annule la capture ou la transcription en cours. La saisie manuelle reste disponible.

Le navigateur demande l’arrêt de l’enregistrement après 19,5 secondes pour garder une marge avant la limite de 20 secondes du serveur. Il envoie uniquement le son et la langue du parcours à `POST /api/transcriptions` et ne conserve aucun fichier sonore. Les essais automatisés simulent le micro et le service.

## Lecture et interruptions · S3-02

Activez **Mode vocal automatique** pour dicter la description initiale et écouter les questions et les consignes disponibles. Le micro peut s’ouvrir après la fin d’une question. Une consigne, une confirmation en attente ou un échec de lecture ne déclenchent aucune écoute automatique. **Répéter la fiche** interrompt le micro avant la lecture. Si la transcription est indisponible, **Lecture automatique** permet d’écouter les fiches après l’envoi de la description, sans activer le micro.

La détection de fin de parole analyse le niveau sonore dans le navigateur. Après environ 1,1 seconde de silence suivant la parole, le brouillon est demandé au service de transcription. Une absence de parole détectée pendant 6 secondes annule la capture. Si l’analyse audio est indisponible, utilisez **Arrêter et transcrire**. Ces seuils restent à éprouver sur téléphone et en milieu bruyant.

Un changement d’étape annule les opérations précédentes. L’appel, le relais, la clôture, le changement de langue et le passage en arrière-plan coupent le son et désactivent le mode vocal. La reprise est volontaire. Aucun enregistrement de l’utilisateur n’est mis en cache.

### Enregistrements locaux · S3-08

Les 72 fichiers MP3 couvrent les questions et les consignes des trois parcours en français, en arabe standard et en darija. Les écrans de fin restent en texte. Pour tester la lecture, choisissez la langue sur un accueil vierge, envoyez un exemple et utilisez **Répéter la fiche**. La lecture fonctionne même quand la transcription est désactivée.

Le lecteur cherche une seule correspondance pour le protocole, sa version, la langue de session et le nœud. Si le fichier manque ou si la lecture échoue, la fiche reste à l’écran et le micro ne démarre pas automatiquement. Le rappel de simulation affiché avant les consignes est distinct du texte enregistré.

Pour mettre à jour le catalogue, exécutez `python scripts/audio_manifest.py` depuis la racine. Le fichier local `audio_lines.csv` indique les textes et les chemins attendus. Pour les fiches d’entrée, incluez le rappel de contact avant la question. Après vérification des enregistrements, lancez `python scripts/audio_manifest.py --write`, puis `npm test` depuis `frontend/`. Livrez les MP3 avec le manifeste généré. Si le texte d’une fiche change, synchronisez la version du protocole dans les trois langues, les dossiers audio et les données Qdrant.

## Démarrer avec Docker Compose (Nginx + HTTPS)

Installez **Docker avec Compose v2.17 ou ultérieur** et démarrez Docker. Compose construit l’interface React et lance **Nginx (HTTPS)**, **FastAPI + LangGraph** et **Qdrant** (sur un réseau privé interne sans exposition sur l’hôte). Vous pouvez essayer le parcours sans installer Python ou Node.js et sans compte Groq.

### 1. Récupérer le projet

```bash
git clone https://github.com/akram-projects/secours-ia.git
cd secours-ia
```

### 2. Configurer les secrets (`.env`) et le certificat TLS

Pour une nouvelle installation, créez un fichier local `.env` à partir de [`.env.example`](.env.example). Gardez vos paramètres existants si vous avez déjà configuré le projet. Ne publiez jamais ce fichier.

- Choisissez deux secrets aléatoires distincts pour `QDRANT_WRITE_KEY` et `QDRANT_READ_KEY`.
- Le mode de démonstration par défaut utilise `CLASSIFIER=fixture` et `ALLOW_SYNTHETIC_CLOUD=0`. Laissez `GROQ_API_KEY` vide.
- Pour un essai Groq volontaire avec des textes fictifs, choisissez `CLASSIFIER=groq`, `ALLOW_SYNTHETIC_CLOUD=1` et renseignez `GROQ_API_KEY`. Le modèle par défaut est `openai/gpt-oss-20b`. Ce mode transmet les textes à Groq et consomme du quota.

Par défaut, seul l’ordinateur hôte peut joindre la démo (`BIND_ADDRESS=127.0.0.1`). Pour tester depuis un téléphone sur un Wi-Fi privé, indiquez l’adresse LAN de l’ordinateur dans `BIND_ADDRESS`, par exemple `192.168.1.50`. Limitez l’accès au réseau de test dans le pare-feu. Les ports par défaut sont 80 et 443. Si les ports bas sont indisponibles, choisissez par exemple `HTTP_PORT=8080` et `HTTPS_PORT=8443`.

Pour un certificat reconnu, installez `mkcert` et initialisez votre autorité locale avec `mkcert -install`. Le script suivant génère le certificat et la clé dans `nginx/certs/`. Il remplace la paire existante. Omettez l’adresse pour un test limité à l’ordinateur.

```bash
./scripts/generate_tls_cert.sh 192.168.1.50
```

Sur le téléphone de test, transférez uniquement le certificat public `rootCA.pem` de votre propre autorité (dossier indiqué par `mkcert -CAROOT`) et activez sa confiance pour TLS. Ne partagez jamais `rootCA-key.pem` ni `server.key`. Retirez l’autorité du téléphone après les essais. Si l’adresse LAN change, adaptez la configuration et régénérez le certificat.

Sans `mkcert`, le script utilise OpenSSL. Sans paire fournie, Nginx crée un certificat temporaire auto-signé au démarrage. Ces deux solutions demandent une configuration de confiance distincte. Pour le micro et le GPS, vérifiez que le navigateur reconnaît le certificat sans avertissement.

### 3. Lancer les services et charger les fiches

Depuis la racine du dépôt, exécutez les deux commandes suivantes.

```bash
docker compose up -d --build qdrant api nginx
docker compose --profile tools run --build --rm seed
```

La deuxième commande charge et vérifie les neuf catalogues. Si Qdrant démarre encore, attendez quelques secondes et relancez cette commande. Après un renouvellement de certificat, recréez le proxy avec `docker compose up -d --force-recreate nginx`.

**Mise à jour depuis une installation antérieure à S3-08.** Exécutez les deux commandes ci-dessus même si le volume Qdrant existe déjà. La version `0.2.1-demo` couvre l’hémorragie et l’arrêt cardiaque, la version `0.3.1-demo` couvre l’étouffement. La commande `seed` ajoute les nouvelles références sans supprimer les anciennes. Elle peut être relancée. Vérifiez le message « 87 fiches de simulation vérifiées par ID » et le statut HTTP 200 de `/api/health/ready`. Les sessions ouvertes sur une fiche d’une ancienne version ne sont plus compatibles. Terminez les exercices en cours avant la mise à jour et démarrez une nouvelle session après celle-ci.

### 4. Vérifier la démo sur ordinateur ou téléphone

Ouvrez `https://localhost` avec le réglage local ou `https://192.168.1.50` avec l’adresse LAN donnée en exemple. Ajoutez `:8443` si vous avez choisi ce port. Sur le téléphone, utilisez le même Wi-Fi. La publication sur Internet et l’installation de la PWA sont facultatives.

- Vérifiez `/api/health/ready` sur cette même adresse. En français, ouvrez **3 exemples de simulation**, choisissez **Hémorragie**, puis **Envoyer**. La première question attendue est « La scène est-elle sûre pour vous ? ».
- Vérifiez le refus du GPS et du micro, la saisie manuelle et la correction du brouillon de dictée avec une situation fictive. Ne confirmez aucune position réelle.
- Le test automatisé du bouton d’appel intercepte le composeur. Ne lancez aucun appel réel pour la recette.

Pour arrêter la démo en conservant les volumes, exécutez `docker compose down`.

### Protections et limites

Nginx est le seul service publié. L’API et Qdrant ne publient aucun port hôte. Nginx limite les requêtes par adresse IP, y compris sur les deux routes audio. Un dépassement renvoie une erreur JSON 429 avec `Retry-After`. Les réponses API portent `Cache-Control: no-store`. Le jeton de session donne accès au bilan et figure dans les chemins de l’API. Gardez les URL de session et les traces réseau privées. Les détails et la recette figurent dans [S3-04](s3-04.md).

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

La [recette S3-06](s3-06.md) présente les 18 scénarios, les mesures locales et les contrôles sur téléphone qui restent à effectuer. Dans la copie isolée, `python scripts/evaluate_s306.py` mesure cinq passages avec les services simulés. Le test `browser_live.py` enregistre aussi les captures et le délai de démarrage du lecteur Chromium. Ne partagez que les fichiers de simulation prévus par la CI.
