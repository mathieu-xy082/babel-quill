# Modèle de données

Le [contrat portable TXT v1](portable_contract.md) est une projection distincte des instantanés de bureau, pas un format de reprise de workspace.

Les instantanés sont des objets JSON en UTF-8 avec du texte en NFC. Les sources PDF et TXT utilisent le format v1 pour le russe–français et v2 pour les autres couples. Les sources EPUB utilisent le format v3 pour l’extraction, les unités normalisées et le livre. Les schémas sont générables à partir des modèles Pydantic dans `src/babel_quill/models/document.py`, `src/babel_quill/translation/jobs.py` et `src/babel_quill/translation/budget.py`.

| Fichier | Contenu |
| --- | --- |
| `extracted.json` | SHA-256 du fichier, nom local, pages ou documents de lecture structurés, provenance et diagnostics |
| `normalized.json` | Unités typées dans l’ordre narratif, provenance, modifications et avertissements |
| `book.json` | Métadonnées, chapitres, sections, paragraphes, révisions et état des vérifications |
| `tasks.json` | Identifiant du livre, lots, passe, contexte, unités et empreinte de l’état précédent |
| `book-archive-<empreinte>.json` | Instantané antérieur conservé lorsqu’une resegmentation écarte des révisions |
| `openai-budget.json` | Identifiant de l’ouvrage, plafond et tarifs en USD, tentatives réservées ou terminées, volumes calculés et consommations rapportées |
| `openai-result-<empreinte>.json` | Réponse de traduction du lot et référence à la tentative correspondante, pour reprendre après une interruption |
| `validation.json` | Couverture, problèmes de validation automatique et nombre d’unités en attente |

Chaque paragraphe contient les identifiants de ses parents, son identifiant, `sequence_index` à partir de zéro, le type, `source_locations`, le texte source, `source_hash`, l’historique `translation_revision`, `glossary_references`, `validation_status`, `validation_issues`, les annotations et les renvois vers les notes déclarées. La traduction affichée dérive de la dernière révision contenant un texte. `translation_status` dérive de la dernière révision ou vaut `pending`. Les métadonnées du fournisseur se trouvent dans chaque révision. Une révision manuelle est seule habilitée à produire l’état `approved`.

Les identifiants des paragraphes combinent livre, type, empreinte du texte et numéro d’occurrence. Le rapprochement automatique entre versions d’une source est volontairement conservateur pour les répétitions identiques. Les positions restent des coordonnées par bloc PDF, en points, et une succession de localisations peut décrire un seul paragraphe.

## Langues et compatibilité v1

Le livre v2 porte `source_title`, `target_title`, `source_language` et `target_language` dans `metadata`. L’extraction, la normalisation, les tâches et les segments portent le couple dans `languages`. Chaque lot reprend ce couple, qui entre dans l’empreinte des nouvelles requêtes. Les unités utilisent `source_text`. Les tâches utilisent aussi `previous_translation`, et les segments de lecture `translation_text`.

Le format v1 lit et écrit les champs historiques `title_ru`, `title_fr`, `source_text_ru`, `russian`, `previous_french` et les paires de segments `ru`/`fr`. Ses empreintes d’extraction et de tâches restent compatibles avec les points de reprise existants. L’export du corpus de référence v1 reste associé au russe–français. Le lecteur rejette les numéros de version inconnus et un espace de travail refuse le changement de paire.

## Provenance EPUB v3

Une unité EPUB porte la méthode `epub`, le chemin XHTML dans le conteneur, le rang du bloc dans ce document, son appartenance au flux linéaire et le SHA-256 du conteneur. Le champ `epub` de l’unité contient les ancres originales et des fragments typés pour le texte, les liens, l’emphase et les illustrations. Le sommaire structuré est conservé dans `epub_toc` lors de la normalisation et de la segmentation.

L’extraction conserve les octets PNG et JPEG en Base64, indexés par empreinte. L’export résout les cibles vers les identifiants bilingues et vérifie l’empreinte des illustrations utilisées. Le planificateur émet des tâches v2 avec le couple de langues explicite. Les blocs purement graphiques participent à la vérification de couverture et restent hors des tâches de traduction.


## Bibliothèque de bureau

Chaque entrée de bibliothèque dispose de son propre dossier de travail. `edition.json` associe le chemin de la source, les métadonnées et le choix d’OCR. `desktop-status.json` enregistre l’état, la progression, le profil local et le dernier diagnostic. Le worker reprend dans ce dossier avec les instantanés communs et les réponses locales de `llama-checkpoints/`. [Bibliothèque](../src/babel_quill/gui/library.py) · [Worker](../src/babel_quill/gui/worker.py)
