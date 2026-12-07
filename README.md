# ruslit-bilingual

Cette chaîne Python transforme un PDF russe ou un texte UTF-8 en édition EPUB 3 pour la lecture bilingue. Le texte russe est suivi, paragraphe par paragraphe, de sa traduction française en italique. L’architecture est indépendante de l’ouvrage. Le premier cas d’application est *L’Heure du Taureau* d’Ivan Efremov.

Sous Ubuntu 24.04, avec Python 3.12 et PDM, installez les dépendances puis créez un aperçu local.

```bash
pdm sync -G dev
pdm run ruslit --workspace .ruslit-work/efremov run \
  'books/efremov/hour-of-the-bull/source/ЧАС-БЫКА-Иван-Ефремов.pdf' \
  books/efremov/hour-of-the-bull/metadata.yaml --preview
```

L’aperçu indique les paragraphes en attente. Pour ajouter les traductions, exportez les tâches JSON puis importez les réponses, ou activez explicitement l’adaptateur OpenAI. L’export complet exige une traduction pour chaque unité et une validation EPUBCheck. Tous les résultats restent dans l’espace de travail local par défaut.

Consultez le [guide utilisateur](docs/user_guide.md) pour l’OCR, la traduction et la validation. Le [modèle de données](docs/data_model.md), la [matrice de traçabilité](docs/requirements_traceability.md) et la [feuille de route](docs/roadmap.md) décrivent le format, la couverture et les limites de cette version.
