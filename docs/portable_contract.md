# M03 — Contrat portable texte v1

Ce contrat interne fixe un sous-ensemble commun au desktop et au module Kotlin/JVM
`:core`. Il ne crée ni import Android, ni commande utilisateur, ni stockage de
reprise. Le [profil JSON M03 v1](../src/babel_quill/contracts/data/m03-v1.json) est
la source commune des versions, du catalogue Hy‑MT3, des profils linguistiques,
des gabarits de prompt et des paramètres d’échantillonnage. Python le charge
comme ressource du package ; Gradle charge le même fichier, sans copie dans Git.
Les [vecteurs de référence](../tests/fixtures/portable-v1/vectors.json) sont lus
par les deux suites, mais ne sont pas livrés dans l’application.

## Enveloppe et invariants

Un objet JSON UTF-8 porte `format: "babel-quill-portable"`, `version: 1`,
`metadata`, `source_id` et `units`. Les versions inconnues, les champs en trop
et les incompatibilités sont des erreurs, pas des déclencheurs de conversion.
Les versions du profil, de l’enveloppe et du prompt sont indépendantes ; changer
un comportement publié exige une décision de versionnage et de nouveaux vecteurs,
pas la réécriture silencieuse des attentes ni des points de reprise desktop.

- `metadata` contient `book_id`, `source_title`, `target_title`, `author`,
  `source_language`, `target_language`. Les titres et l’auteur sont non vides.
  Les deux balises sont explicites, mises en forme comme côté desktop (script
  titré, région en majuscules). Les langues reconnues par Hy‑MT3 relèvent du
  catalogue du profil, pas de la seule validité syntaxique de la balise.
- `source_id` est le SHA‑256 des octets originaux de la source, BOM et fins de
  ligne compris. `source_hash` est le SHA‑256 du `source_text` NFC encodé en
  UTF-8, sans sérialisation JSON ni échappement XML. Le texte d’une unité TXT
  est non vide, sans espaces périphériques, et sans caractères interdits en XML.
  La projection préserve le texte normalisé existant ; aucun import ou découpage
  de fichier brut n’est implémenté côté JVM en M03.
- Les unités apparaissent dans l’ordre narratif, `sequence_index` de 0 à n−1.
  `paragraph_type` reprend les types textuels du desktop. Chaque unité conserve
  une liste non vide de provenances `{method: "txt", page: 1, order}`, dans
  l’ordre fourni (`order` est l’indice de bloc source, à partir de 1). Le SHA‑256 de
  l’ouvrage est porté une seule fois par `source_id` ; coordonnées et OCR sont
  hors contrat. Les nombres d’index/provenance sont des entiers signés sur 32 bits.
- Les `paragraph_id` reprennent exactement le calcul desktop : `p-` + les 24
  premiers chiffres hexadécimaux de `SHA256(UTF8(book_id + NUL + type + NUL + texte))`
  + `-` + l’occurrence à partir de 1 pour cette empreinte complète, parcourue dans
  l’ordre. Le hash est en minuscules. Deux unités identiques peuvent avoir le
  même `source_hash`, mais pas le même identifiant dans les vecteurs. Cela ne
  promet pas de retrouver la même occurrence après réordonnancement de répétitions.
- `translation_revision` conserve `{stage, status, text}` dans l’ordre ; les
  diagnostics et métadonnées fournisseurs ne sont pas projetés. Une révision
  `failed` ne porte pas de texte ; une autre révision exige un texte non vide.
  `approved` exige `manual` et ne peut pas être écrasé par une révision non
  approuvée. Le texte courant est le dernier texte non nul ; `translation_status`
  dérive de la dernière révision, ou vaut `pending`. `validation_status` est un
  champ séparé (`pending`, `valid`, `warning`, `invalid`).
- L’UTF-8 et l’échappement JSON préservent les caractères Unicode (dont RTL et
  caractères supplémentaires) et les guillemets. L’échappement XML vérifié par
  les vecteurs vise le contenu textuel (`&`, `<`, `>`), pas les attributs ou le
  rendu EPUB, qui restent hors M03.

## Compatibilité desktop

- **v1 PDF/TXT RU→FR** : toujours lu et écrit par le desktop. Titres `title_ru` /
  `title_fr`, texte `source_text_ru` ; cible française implicite. La projection
  Python exploite le `Book` desktop validé, uniquement avec une provenance TXT.
  Elle produit les titres et les deux balises explicites du contrat portable.
- **v2 PDF/TXT autres couples** : titres, texte et couple explicites. Même
  projection Python pour la provenance TXT ; les sources PDF/OCR restent hors
  périmètre, y compris en v1.
- **v3 EPUB** : non projeté. L’extraction, la normalisation et le livre desktop
  conservent les éléments EPUB en v3 ; leurs tâches de traduction restent v2.
  Un éventuel convertisseur limité devra préciser les pertes de structure et
  de provenance. Aucune conversion automatique ni promesse de roundtrip.
- Le JVM lit l’enveloppe portable v1 uniquement, **pas** `book.json`, `tasks.json`
  ni de workspace v1/v2/v3. La projection ne conserve ni la hiérarchie des
  chapitres et sections, ni les notes, ni l’historique des fournisseurs. Ce
  n’est pas un format d’archivage ou de reprise des tâches desktop.

## Génération Hy‑MT3

Le [profil versionné](../src/babel_quill/contracts/data/m03-v1.json) conserve
`hy-mt3-faithful-1` pour RU→FR et `hy-mt3-faithful-2` pour les autres couples,
les valeurs desktop (`temperature=0.7`, `top_p=0.6`, `top_k=20`,
`repeat_penalty=1.05`, `seed=42`, `cache_prompt=false`) et l’ordre de sérialisation
utilisé pour les clés de reprise existantes. L’alias modèle et `max_tokens` sont
fournis par l’appelant ; le contexte mobile de départ de 2 048 tokens reste à
qualifier (ADR 003). Le profil matériel, l’import du modèle et l’inférence sont
hors M03. Les vecteurs ne téléchargent ni n’exécutent de modèle.

Le gabarit et les noms de langue viennent des ressources de confiance. La source
et les termes fournis sont insérés une fois comme texte, sans évaluation. La
requête contient un seul message `user`, aucun outil ni message système issu de
la source. Ce contrat empêche la création de rôles ou d’outils par le contenu ;
il ne garantit pas qu’un modèle ne suivra jamais une instruction hostile.

## Vérification

```sh
pdm run pytest tests/unit/test_portable_parity.py tests/integration/test_v1_workspace.py
cd mobile/android
./gradlew :core:test :app:lintDebug :app:assembleDebug
```

Les quatre cas TXT fictifs RU→FR, DE→EN, JA→EN et AR→FR exercent la projection
réelle du pipeline desktop. Les empreintes de non-régression des instantanés
et requêtes desktop de ces cas ont été prises sur la base v0.11.0 (`c714b40`),
avant l’extraction du profil. Le test historique vérifie aussi la reprise
sans nouvelle requête d’un workspace v1 antérieur. Les deux suites contrôlent
les vecteurs de langue, texte, ordre, révision, empreinte, prompt et refus.
