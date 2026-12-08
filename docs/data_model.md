# Modèle de données

Les instantanés sont des objets JSON en UTF-8, avec texte en NFC et `schema_version: 1`. Les schémas sont générables à partir des modèles Pydantic dans `src/babel_quill/models/document.py`, `src/babel_quill/translation/jobs.py` et `src/babel_quill/translation/budget.py`.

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

Chaque paragraphe contient les identifiants de ses parents, son identifiant, `sequence_index` à partir de zéro, le type, `source_locations`, `source_text_ru`, `source_hash`, l’historique `translation_revision`, `glossary_references`, `validation_status`, `validation_issues` les éventuelles annotations et les renvois vers les notes déclarées. Le français affiché dérive de la dernière révision contenant un texte. `translation_status` dérive de la dernière révision ou vaut `pending`. Les métadonnées du fournisseur se trouvent dans chaque révision. Une révision manuelle est seule habilitée à produire l’état `approved`.

Les identifiants des paragraphes combinent livre, type, empreinte du texte et numéro d’occurrence. Le rapprochement automatique entre versions d’une source est volontairement conservateur pour les répétitions identiques. Les positions restent des coordonnées par bloc PDF, en points, et une succession de localisations peut décrire un seul paragraphe.

Une version incompatible sera migrée par une transformation explicite d’un fichier d’origine vers un nouvel instantané. Le lecteur actuel rejette les numéros de version inconnus. La source et les instantanés d’origine seront conservés pour une migration réversible.
