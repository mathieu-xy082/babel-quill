# Assurance qualité

Lancer les contrôles depuis la racine du dépôt. La suite utilise des textes fictifs, des PDF créés par les tests et un EPUB de test. L’environnement CI Ubuntu installe Tesseract avec le modèle russe, EPUBCheck et les bibliothèques de Qt hors écran.

```bash
pdm lock --check
pdm sync -G dev -G gui
pdm run ruff check .
pdm run ruff format --check .
pdm run mypy src
pdm run pytest -ra --cov=babel_quill --cov-report=term-missing
```

Ajouter `-G benchmark` à `pdm sync` pour activer les tests qui utilisent SacreBLEU. Le job de qualité standard les traite comme facultatifs.

Le [workflow CI](../.github/workflows/ci.yml) lance la suite complète sous Ubuntu et la recette de bureau sur Ubuntu et Fedora dans Docker, ainsi que sur les runners Windows x64 et macOS ARM64. Le [workflow d’empaquetage](../.github/workflows/package-desktop.yml) exerce cette recette avec le worker empaqueté. Les deux utilisent un serveur simulé sur la boucle locale et le contrôle EPUBCheck. Les validations CPU réelles et les essais de lecteur suivent la [roadmap de l’interface](../roadmap/graphical-interface/README.md#points-restants).

Appliquer la [matrice de traçabilité](requirements_traceability.md) aux changements fonctionnels. Pour les données d’un ouvrage, vérifier d’abord `normalized.json`, puis `validation.json` et le journal EPUBCheck. Conserver et examiner les avertissements. La conformité contrôlée par EPUBCheck reste distincte d’une approbation éditoriale.

Recette manuelle à réaliser sur les appareils disponibles. Ouvrir le fichier sur Kobo, PocketBook et Calibre. Vérifier le sommaire, les deux dictionnaires, le redimensionnement, l’italique et les transitions de page. Comparer plusieurs pages au PDF original, dont les dialogues, les premières et dernières pages des chapitres, les notes et les césures. Pour Kindle, tester séparément une conversion ou l’import d’un EPUB via le mécanisme de l’appareil.
