# Modèle de données

Les instantanés sont des objets JSON en UTF-8 avec du texte en NFC. Les espaces russe–français utilisent le format v1. Les autres couples utilisent le format v2 pour l’extraction, la normalisation, le livre, les tâches et les segments de lecture. Les schémas sont générables à partir des modèles Pydantic dans `src/babel_quill/models/document.py`, `src/babel_quill/translation/jobs.py` et `src/babel_quill/translation/budget.py`.

| Fichier | Contenu |
| --- | --- |
| `extracted.json` | SHA-256 du fichier, nom local, pages ordonnées, blocs, coordonnées et diagnostics |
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
