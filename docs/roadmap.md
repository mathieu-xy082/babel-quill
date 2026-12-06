# Feuille de route

La première version traite PDF et TXT, conserve la provenance, permet la traduction par échange de lots ou via un adaptateur distant à activation explicite et produit un EPUB bilingue. Les transformations déterministes et les échanges de traduction sont contrôlés par des tests locaux.

Prochains jalons, dans l’ordre éditorial :

1. Corriger la segmentation sur le PDF d’Efremov. Examiner les caractères non reconnus, les césures, la page nécessitant OCR et les images signalées avant de traduire un chapitre pilote.
2. Relire le chapitre pilote dans les quatre passes, compléter le glossaire et faire la recette sur liseuses. La fidélité de la traduction littéraire et la compatibilité des appareils demandent une validation humaine.
3. Étendre l’extraction aux mises en page complexes. Détecter plus finement notes, citations, épigraphes, emphases et illustrations, et inférer les appels de notes. Les corrections manuelles et les renvois déclarés peuvent déjà être ajoutés par adresse de bloc.
4. Ajouter les extracteurs EPUB et FB2, la génération d’annotations B1, les accents et une couverture typographique au format image si utile. Ajouter un suivi de consommation cumulatif entre invocations et des points de reprise au niveau du sous-segment.
