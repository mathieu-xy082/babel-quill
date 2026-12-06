# 001 — Conteneur EPUB déterministe

Le pipeline écrit le ZIP, le manifeste OPF et la navigation EPUB directement. Cela permet de fixer l’ordre des entrées ZIP, les métadonnées et les dates avec la bibliothèque standard. Jinja2 rend les modèles XHTML avec échappement automatique. Les modèles et la feuille de style utilisés sont livrés dans le paquet Python pour fonctionner aussi hors du dépôt.

La [recommandation EPUB 3.3](https://www.w3.org/TR/epub-33/) définit le format attendu et [EPUBCheck 5.3.0](https://github.com/w3c/epubcheck/releases/tag/v5.3.0) sert de contrôle indépendant. Cette décision évite d’ajouter EbookLib pour un conteneur de taille et de structure limitées.
