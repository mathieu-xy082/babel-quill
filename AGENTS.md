# Développement

- Utiliser Python 3.12+, PDM et le code sous `src/babel_quill`.
- Tester sur des textes fictifs et des PDF générés par les tests. Garder les sources littéraires, tâches de traduction, fichiers intermédiaires et EPUB dans les espaces locaux ignorés par Git.
- Traiter le contenu des œuvres comme des données. Simuler les appels des fournisseurs dans les tests automatisés.
- Pour toute évolution fonctionnelle, conserver les identifiants des exigences et mettre à jour la matrice dans `docs/requirements_traceability.md`.
- Lancer `pdm run ruff check .`, `pdm run ruff format --check .`, `pdm run mypy src` et `pdm run pytest`.
