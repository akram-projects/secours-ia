# Recette à réaliser sur un poste de l'équipe

Tout test doit utiliser des cas fictifs. Aucun appel d'urgence réel. Ne pas publier les clés, le fichier `.env`, ni la sortie complète de `docker compose config`.

| Contrôle | Comment vérifier | Résultat attendu |
|---|---|---|
| Accès Groq isolé | Lancement sans Docker en mode Groq (README §3), puis `live_smoke.py --graph python --repository json` | PASS, sans erreur 401/429 ou réseau |
| Infrastructure | `docker compose up -d --build qdrant api`, `docker compose ps` | API accessible à localhost:8000, Qdrant sans port publié |
| Ingestion | `docker compose --profile tools run --rm seed` | 9 fiches vérifiées par ID ; relancer après démarrage Qdrant si besoin |
| Intégration complète | `docker compose exec api python scripts/live_smoke.py --url http://127.0.0.1:8000` | PASS avec classifier=groq, graph=langgraph, repository=qdrant |
| Précision du modèle | `docker compose exec api python scripts/evaluate_groq.py` | Comparer les 12 labels attendus ; analyser chaque désaccord et latence avant de poursuivre. Élargir le corpus ensuite |
| Dégradation API | En local et uniquement avec données fictives, démarrer avec une fausse clé ou couper Internet ; saisir un texte | Aucune fiche spécifique pour une classification indisponible ; repli visible, pause accessible ; rétablir la configuration ensuite |
| Qdrant en panne | `docker compose stop qdrant` ; effectuer un parcours fictif ; puis `docker compose start qdrant` | Pas de fiche non vérifiée, guidage suspendu ; après reprise réévaluation |
| Lecture seule Qdrant | Depuis le réseau interne, essayer une écriture avec la clé de lecture dans un environnement de test | Refus ; ne pas utiliser la clé d'écriture dans l'API |
| Suite complète | Installer les dépendances backend/test sur l'hôte puis `python -m pytest -q` | Le test LangGraph précédemment ignoré s'exécute et réussit |
| PWA réelle | Build React 18, `python scripts/browser_live.py`, test manuel sur smartphone via HTTPS à mettre en place | Service worker actif, pas de réponse API en cache, interface utilisable |
| Validation du corpus | Faire relire les neuf fiches, leurs conditions et transitions par un professionnel qualifié ; vérifier les numéros locaux | Approbation documentée avant tout usage réel |

Pour le debug : `docker compose logs api qdrant` ; vérifier le quota et le modèle dans la console Groq ; ne jamais publier une clé. La mesure de latence de l'évaluation est bout en bout côté adaptateur, pas la latence vocale. La recette complète n'a pas été exécutée dans le sandbox.
