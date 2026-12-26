# SecoursIA — Bilan du sprint 1

**Équipe 18** · Akram Elassri, Mohamed Anas Charkaoui, Atae Ahmadoun et ABOUBAKARI Nour-Islam

**Livrable** · Prototype conversationnel textuel en français pour une hémorragie externe sévère chez l’adulte

Le sprint a livré un parcours complet de simulation, depuis la description d’un incident fictif jusqu’à la surveillance ou à l’interruption du guidage. Le témoin peut répondre par écrit ou avec les boutons, corriger une interprétation, signaler un changement et simuler un appel. La [démo locale](../README.md#lancer-la-démo-locale) permet d’essayer ce parcours sans service externe.

> **Limite d’utilisation.** Les neuf fiches portent le statut `draft_simulation_only`. Le parcours et les numéros affichés restent à valider par des professionnels pour le territoire visé. Aucun appel réel n’est lancé.

## 1. Ce que le témoin peut faire

### Exemple de parcours

Le témoin sélectionne « Essayer un exemple » et envoie « Un adulte saigne abondamment du bras ». L’application présente un rappel de l’alerte et demande « La scène est-elle sûre pour vous ? ». Le tableau montre comment l’application traite les réponses à cette question.

| Réponse du témoin | Comportement de l’application |
| --- | --- |
| Un clic sur « Oui » | Le serveur passe directement à la question suivante. |
| Le texte `oui` | La question reste visible. Le témoin peut sélectionner **Confirmer « Oui »** ou **Corriger** avant de poursuivre. |
| Un clic sur « Non » | Le parcours s’arrête sur une fiche d’orientation commune aux situations non couvertes ou incertaines. |
| Un clic sur « Je ne sais pas » | La question est présentée une deuxième fois. Une nouvelle hésitation à cette étape mène à l’orientation. |

Dans le scénario fictif où les cinq vérifications initiales sont satisfaites, l’application affiche une première fiche de consigne. Le bouton « Suite » mène à la seconde fiche puis à la question de surveillance. La réponse détermine si le parcours revient à la seconde fiche ou s’arrête. L’utilisateur peut consulter l’identifiant du protocole, sa version et l’étape courante sous « À propos de SecoursIA ».

### Interruptions et reprise

- **Changement de situation.** « La situation a changé » masque la fiche et annule les réponses en attente. L’utilisateur décrit la situation actuelle. Un changement signalé par écrit pendant une question peut aussi entraîner une orientation immédiate.
- **Appel simulé.** « Simuler l’appel » suspend le guidage, y compris pendant le traitement d’un message. « Reprendre sans guidage professionnel » relance l’évaluation. Les réponses antérieures ne permettent plus d’accéder directement à une consigne.
- **Correction.** Une réponse libre interprétée comme oui ou non doit être confirmée. Un nouveau message pendant une confirmation ou une consigne interrompt le guidage.
- **Rechargement.** La page démarre une nouvelle session. La reprise après fermeture du navigateur reste à réaliser.

## 2. Couverture du cahier des charges

| Besoin | Réalisation au sprint 1 | Suite prévue |
| --- | --- | --- |
| BF01 · Interaction | Texte libre, boutons et confirmation des réponses interprétées | Entrée et restitution vocales |
| BF02 · Langues | Interface, classification et fiches en français | Arabe et darija marocaine |
| BF03 · Identification | Reconnaissance d’un cas d’hémorragie externe chez l’adulte, traitement des ambiguïtés et des situations hors périmètre | Arrêt cardiaque et étouffement |
| BF04 · Contact des secours | Rappel contextuel, numéros indicatifs et simulation d’appel | Vérification des coordonnées locales et ouverture du composeur à la demande du témoin |
| BF05 · Guidage | Arbre versionné, consignes exactes, surveillance et interruption | Validation professionnelle et extension des protocoles |
| BF06 · Localisation | Aucune coordonnée collectée | GPS et saisie manuelle |
| BF07 · Sessions | État temporaire en mémoire, gestion des accès concurrents, expiration et suppression | Persistance SQLite et restauration |
| BF08 · Relais professionnel | Pause et reprise avec nouvelle évaluation | Gestion de la prise en charge et clôture |
| BF09 · Bilan secouriste | Aucun rapport produit | Synthèse structurée pour les professionnels |

## 3. Comment une réponse devient une fiche

L’intelligence artificielle intervient uniquement pour classer le texte. Les règles du serveur et le [protocole JSON](../backend/data/protocol.json) déterminent la transition. Le navigateur reçoit la fiche vérifiée et les actions autorisées pour le prochain tour.

```mermaid
flowchart TD
    A["Message ou bouton dans la PWA React"] --> B["FastAPI valide la requête et réserve la révision"]
    B -->|Texte libre| C["Règles linguistiques et classification si nécessaire"]
    B -->|Bouton| D["Décision déterministe"]
    C -->|Classe contrôlée| D
    D -->|Une fiche est attendue| E["Lecture par identifiant et comparaison au JSON"]
    D -->|Accueil ou pause| F["Vue sans fiche"]
    E -->|Fiche conforme| G["Vue avec la fiche exacte"]
    E -->|Lecture impossible ou contenu différent| F
    F --> H["Enregistrement de la nouvelle révision et réponse à la PWA"]
    G --> H
```

### Deux modes d’exécution

| Composant | Démo locale par défaut | Intégration avec Compose |
| --- | --- | --- |
| Interface et API | React 18, FastAPI et Pydantic | Les mêmes composants dans le conteneur API |
| Compréhension du texte | `fixture`, expressions françaises prédéfinies | Adaptateur Groq, modèle `openai/gpt-oss-20b`, ou `fixture` pour les tests |
| Orchestration | Moteur Python | LangGraph |
| Lecture des fiches | Fichier JSON du dépôt | Qdrant alimenté par le service `seed` |
| État | Mémoire du processus | Mémoire d’un seul processus API |

Les deux moteurs partagent les étapes `interpret`, `transition` et `retrieve` de [workflow.py](../backend/app/workflow.py). Les boutons contournent le classificateur. Pour un message libre, [classifier.py](../backend/app/classifier.py) limite les classes possibles selon l’étape. Une classe autorisée peut cependant résulter d’une mauvaise compréhension du texte. La précision du modèle en conditions réelles reste à mesurer.

### Protocole et traçabilité

Le protocole `bleeding_adult_simple`, version `0.2-demo`, décrit un scénario limité à un adulte conscient, avec respiration normale, dans une scène sûre. Le saignement externe doit être visible et accessible, sans objet fiché. Le fichier JSON indique la source documentaire et le statut de chaque fiche.

| Fiches | Fonction |
| --- | --- |
| `scene`, `adult`, `breathing`, `wound`, `object` | Cinq vérifications obligatoires avant la première consigne |
| `pressure`, `maintain` | Deux consignes prédéfinies présentées successivement |
| `monitor` | Question de surveillance. Une réponse incertaine mène immédiatement à l’orientation. |
| `refer` | Fin du guidage spécifique pour les branches hors périmètre ou incertaines |

Au chargement, [protocol.py](../backend/app/protocol.py) vérifie les métadonnées, les destinations, l’ordre des contrôles et l’accessibilité des fiches. Il refuse les boucles de consignes sans réévaluation. Chaque identifiant Qdrant dépend du protocole, de sa version, de la langue et de l’étape. [L’ingestion](../backend/app/seed.py) relit les neuf points après écriture. En cours de session, le serveur vérifie l’identifiant et l’intégralité de la fiche avant affichage. Toute modification de version impose de relancer l’ingestion.

## 4. Exigences non fonctionnelles

| Exigence | Réalisation et limite |
| --- | --- |
| BNF01 · Sécurité médicale | Les consignes proviennent des fiches prédéfinies. Si la classification échoue, le serveur demande une nouvelle description. Si la fiche manque ou diffère, il suspend le guidage. |
| BNF02 · Déterminisme | [Les règles de décision](../backend/app/decisions.py) limitent les actions à celles de l’étape courante. Une réponse incertaine ouvre au plus une clarification par étape. |
| BNF03 · Performance | Les clients HTTP réutilisent leurs connexions. [Le service de sessions](../backend/app/sessions.py) bloque les doublons avant un second appel externe. La latence de Groq reste à mesurer. |
| BNF04 · Confidentialité | Les erreurs publiques masquent les saisies. Les réponses API portent `Cache-Control: no-store` et les commandes de lancement désactivent les journaux d’accès. |
| BNF05 · Fiabilité | La pause est prioritaire sur le changement de situation, lui-même prioritaire sur une réponse ordinaire. Le serveur et [le client React](../frontend/public/useSession.js) écartent les résultats tardifs. |
| BNF06 · Ergonomie | La PWA affiche une question à la fois et garde les actions d’interruption accessibles pendant le traitement. Les détails techniques sont repliés. Les essais sur téléphone restent à effectuer. |
| BNF07 · Maintenabilité | L’API, les modèles Pydantic, les règles, les sessions et les adaptateurs sont séparés. Dans [le client](../frontend/public/), les composants, la gestion de session et les appels HTTP ont chacun leur module. |
| BNF08 · Traçabilité | Chaque fiche associe le texte à un protocole, une version, une étape, une langue, une source et un statut de validation. |
| BNF09 · Portabilité | Le [Dockerfile](../Dockerfile) prépare React avec Node.js puis sert la PWA depuis FastAPI. [Compose](../compose.yaml) définit les services API, Qdrant et ingestion. |

### Conservation des données et dépendances

Le serveur conserve au maximum **500 sessions**. Une session expire une heure après sa création ou son dernier tour enregistré. Une simple consultation ne prolonge pas le délai. Le serveur conserve le dernier état et sa vue. L’onglet garde en mémoire jusqu’à huit réponses récentes et les efface lors d’une interruption manuelle.

Le [service worker](../frontend/public/sw.js) conserve uniquement les ressources statiques. La page peut se rouvrir hors ligne, mais le guidage nécessite une connexion au serveur.

**Point à valider avec l’encadrant.** Le choix de Groq déroge à l’objectif initial d’inférence entièrement locale. En mode Groq, le service externe reçoit l’étape, la question et le texte fictif. Le serveur n’ajoute ni jeton de session ni coordonnées. Le texte lui-même peut contenir des données personnelles. L’interface avertit l’utilisateur avant l’envoi.

## 5. Résultats de vérification

Les contrôles portent sur le code de la révision `a602d5d`. Les essais ont utilisé uniquement des cas fictifs.

| Contrôle | Résultat et portée |
| --- | --- |
| Suite Python avec LangGraph installé | **172 tests réussis, aucun ignoré, 97 % de couverture** des instructions de `backend/app`. Un avertissement de dépréciation Starlette/AnyIO. |
| Parcours de l’arbre | 36 cas par configuration, soit six questions × trois réponses × deux modes de saisie. Les 108 cas ont suivi les branches attendues avec Python/JSON, LangGraph/JSON et LangGraph avec transports Groq et Qdrant simulés. |
| Application et interruptions | Essais en mémoire avec React 18, FastAPI et LangGraph. Confirmation, changement de situation, pause, expiration et retour après indisponibilité vérifiés. |
| Construction de l’interface | Une installation npm à partir du fichier de verrouillage a reproduit les fichiers fournis. Les 13 ressources du cache ont été vérifiées dans l’arborescence de déploiement. |
| Qualité du code | Vérification stricte des types avec mypy sur les 13 modules de l’application. Ruff a vérifié ces modules, les nouveaux tests et les scripts navigateur. |

Les **172 tests** correspondent à la [suite versionnée](../tests/). Les 108 cas et les essais de l’interface en mémoire sont des vérifications complémentaires. Les anciennes captures et sorties de tests conservées dans `docs/` concernent une version antérieure.

La recette sur le poste de l’équipe doit encore confirmer le rendu de la dernière interface dans un navigateur et sur téléphone, le déploiement Compose avec Qdrant réel et la qualité de la classification Groq. L’environnement de la dernière vérification bloquait le lancement de Chromium, l’ouverture du port local et le démarrage de Podman. Les essais avec les fournisseurs distants utilisaient des réponses HTTP simulées. La [recette](RECETTE.md) détaille les contrôles à reproduire.

## 6. Suite du projet

Le sprint 2 prévoit la persistance SQLite, la localisation, l’appel à l’initiative du témoin, les deux autres protocoles adultes, le relais professionnel et le bilan. Le sprint 3 prévoit la reconnaissance vocale, les audios prévalidés, l’arabe, la darija et les essais approfondis de sécurité et d’usage.

Le diagnostic, les prescriptions, les appels autonomes par l’IA et les conversations généralistes restent exclus. La validation clinique de chaque parcours demeure indispensable avant tout usage réel.
