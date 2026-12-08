# Assurance qualité

Lancer les contrôles ci-dessous. La CI ajoute Tesseract avec le modèle russe et EPUBCheck. Les tests utilisent des textes fictifs, des PDF créés par les tests et un petit EPUB bilingue. Aucune clé API n’est nécessaire.

```bash
pdm lock --check
pdm run ruff check .
pdm run ruff format --check .
pdm run mypy src
pdm run pytest -ra --cov=babel_quill --cov-report=term-missing
```

Appliquer la [matrice de traçabilité](requirements_traceability.md) aux changements fonctionnels. Pour les données d’un ouvrage, vérifier d’abord `normalized.json`, puis `validation.json` et le journal EPUBCheck. Conserver et examiner les avertissements. La conformité contrôlée par EPUBCheck reste distincte d’une approbation éditoriale.

Recette manuelle à réaliser sur les appareils disponibles. Ouvrir le fichier sur Kobo, PocketBook et Calibre. Vérifier le sommaire, les deux dictionnaires, le redimensionnement, l’italique et les transitions de page. Comparer plusieurs pages au PDF original, dont les dialogues, les premières et dernières pages des chapitres, les notes et les césures. Pour Kindle, tester séparément une conversion ou l’import d’un EPUB via le mécanisme de l’appareil.
