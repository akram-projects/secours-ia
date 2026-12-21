# Bilan du Sprint 1 — Équipe 18 — Révision Groq

## Résultat et périmètre

Premier parcours textuel français pour un sous-cas fictif d'hémorragie externe adulte. L'architecture Ollama/Gemini antérieure est remplacée par Groq (GPT-OSS 20B), sans installation de modèle. La configuration de démo sans clé est conservée. Le sujet impose initialement l'inférence locale : la dérogation cloud doit être approuvée, et le prototype est exclusivement réservé à des données fictives. Aucun usage clinique n'est validé.

| Composant | Résultat vérifié | Restant à vérifier |
|---|---|---|
| FastAPI, transitions et isolation | Tests API réels ; rejet des révisions périmées, pause concurrente | Capacité sous charge, durabilité sprint 2 |
| React PWA | Chromium réel, pont HTTP, scénario complet et réponse tardive ignorée | Build React 18, navigation HTTP, service worker et smartphone |
| Groq | Contrat HTTP simulé, schémas stricts par étape, erreurs 401/403/429/5xx, timeout, refus, troncature et sorties invalides | Vrai appel, disponibilité, qualité et latence |
| LangGraph | Graphe écrit, moteur Python exécuté ; test optionnel ignoré | Installation et exécution réelle |
| Qdrant | Contrat HTTP simulé, contrôle ID/payload et refus incohérences | Serveur, ingestion, authentification lecture seule |
| Docker Compose | YAML parsé, cohérence de réseau et variables vérifiée statiquement | Construction des images et réseau réel |
| Premier protocole | Neuf fiches de démonstration versionnées, branches testées | Validation médicale et traduction |
| Accès aux secours | Affichage des numéros du sujet, suspension simulée | Vérification des numéros et appel natif au sprint 2 |

## Résultats de tests

69 tests automatisés réussis, 1 ignoré (LangGraph non installé), 0 échec. Test Chromium offline réussi avec le serveur FastAPI réel, React 16 de secours, et pont HTTP ; inclut la suspension pendant une réponse tardive. Les scripts et sorties se trouvent dans ce dépôt. Le mode Groq a été testé via un transport HTTP simulé, **aucune requête authentifiée n'a été envoyée à Groq**. La résolution DNS du domaine API a expiré dans le sandbox ; Docker n'est pas disponible. Le test d'installation LangGraph n'a pas pu aboutir. Les tests ne prouvent pas l'exactitude sémantique du modèle ni la sécurité clinique.

## Analyse de conception

- Groq est appelé avec un schéma fermé dépendant de l'étape ; le serveur revalide le label et ne renvoie jamais les contenus bruts de l'API. Pas de retry automatique. Un refus, un résultat tronqué ou une panne ne déclenche pas de nouvelle consigne médicale. Les réponses libres Oui/Non sont confirmées avant transition.
- Le workflow sélectionne un ID de fiche ; Qdrant restitue le payload exact, comparé au manifeste JSON. Ce n'est pas un RAG génératif. La recherche hybride et BGE-M3 restent hors de l'exécution Sprint 1. Les fiches sont des brouillons (`draft_simulation_only`), non des consignes certifiées.
- Le verrou global était conservé pendant les appels externes : correction par comparaison de révision avant écriture. Le client ignore une réponse tardive après pause. Les requêtes peuvent toutefois se chevaucher et consommer du quota ; limitation de débit et idempotence durable restent nécessaires.
- Le réseau privé isole Qdrant ; l'API seule dispose d'un second réseau sortant. Aucun port Qdrant n'est publié. L'API est liée à localhost. Pas de garantie de liste blanche de destinations ; pas de proxy TLS ni de persistance dans ce sprint. La clé reste hors du navigateur et des fichiers versionnés. Le texte libre fictif est envoyé à Groq ; l'absence d'identifiant et de GPS dans le payload ne suffit pas à anonymiser ce texte.

## Décision de fin de sprint

Prototype textuel démontrable en mode de test. La recette d'intégration réelle est **en attente**. Exécuter la procédure de `RECETTE.md` avec une clé locale et vérifier l'accord de l'encadrant sur le passage à Groq. La validation médicale du corpus et des procédures locales reste obligatoire avant tout usage réel.
