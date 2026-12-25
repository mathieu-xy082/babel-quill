# M0 — Audit du pipeline international

L’audit porte sur Babel Quill v0.5.0, au commit `1f3db74` de `main`. Il suit les commandes d’import, de normalisation, de segmentation, de traduction et d’export, ainsi que les fichiers échangés entre elles. Le couple russe–français est le cas de référence pour la non-régression. Cet audit conserve le point de départ. Le [plan produit](README.md#état-du-plan) donne l’état des jalons livrés. [Changelog](../../CHANGELOG.md) · [Décision sur les langues et les profils](../../docs/decisions/002-language-profiles.md)

## Hypothèses relevées

| Étape | Hypothèse dans la v0.5.0 | Travail à prévoir |
| --- | --- | --- |
| CLI et orchestration | `run` lit les métadonnées avant l’import, puis appelle l’extracteur sans lui passer la langue. En mode étape par étape, `segment` reçoit le fichier de métadonnées après `extract` et `normalize`. | Fournir les métadonnées à l’import pour les nouveaux couples et retrouver les langues dans les instantanés suivants. Vérifier la concordance avant de réécrire un livre. [CLI](../../src/babel_quill/cli.py) · [Orchestration](../../src/babel_quill/pipeline/workflow.py) |
| Extraction et OCR | Le TXT UTF-8 et l’extraction PDF native sont les entrées disponibles. Tesseract reçoit `-l rus` et son résultat est assemblé avec des espaces entre les mots. Les adresses de provenance décrivent une page et un ordre de bloc. | Choisir le modèle OCR depuis le profil source et signaler un modèle absent. Vérifier l’assemblage du texte sur les écritures concernées. L’import EPUB aura des adresses propres au conteneur. [Lecteurs](../../src/babel_quill/extraction/readers.py) · [Modèle de provenance](../../src/babel_quill/models/document.py) |
| Normalisation et segmentation | Les règles par défaut reconnaissent notamment « глава » et « часть ». Les continuations automatiques dépendent des signes de ponctuation et de la casse. Les corrections éditoriales et la génération des identifiants sont réutilisables. | Isoler les règles linguistiques. Conserver les frontières d’un document structuré et tester les écritures sans casse ou sans espaces. Préserver les identifiants des unités historiques compatibles. [Règles](../../src/babel_quill/config.py) · [Normalisation](../../src/babel_quill/preprocessing/normalize.py) · [Segmentation](../../src/babel_quill/segmentation/segment.py) |
| Données et reprise | `Bibliography` accepte seulement `ru` comme langue source et déduit la cible des champs `title_ru` et `title_fr`. Les unités utilisent `source_text_ru`. Les tâches incluent `russian` et `previous_french`. L’extraction et les lots ont des empreintes calculées sur leur JSON sérialisé. | Introduire des champs indépendants de la paire, lire les formats v1 et protéger identifiants, approbations et points de reprise. Refuser une autre paire dans un espace déjà associé à un ouvrage avant de modifier ses instantanés. [Modèle](../../src/babel_quill/models/document.py) · [Tâches](../../src/babel_quill/translation/jobs.py) · [Orchestration](../../src/babel_quill/pipeline/workflow.py) |
| Traduction et glossaire | Le prompt Hy‑MT3 demande le français à partir du russe. Les quatre consignes des tâches et les données de glossaire portent aussi ce couple. La sélection des poids et de la répartition CPU/GPU ainsi que le serveur local sont déjà en place. | Transmettre la paire jusqu’à la requête, conserver les réglages matériels et distinguer un couple déclaré par un profil d’un couple éprouvé avec un modèle. Adapter la vérification des sorties courtes aux écritures sans espaces. [Tâches](../../src/babel_quill/translation/jobs.py) · [Fournisseur local](../../src/babel_quill/translation/providers/llama_cpp.py) · [Sélection matérielle](../../src/babel_quill/translation/providers/llama_selection.py) |
| Relecture et enrichissement | Les alertes lexicales et numériques, la correction des pourcentages, la génération du glossaire et les prompts de relecture ont des hypothèses russe–français. La coloration des cas annote le russe. | Garder les contrôles génériques comme l’absence de traduction. Réserver les règles de langue et les retouches aux profils validés. Signaler une demande de relecture ou d’annotation indisponible pour le couple choisi. [Alertes](../../src/babel_quill/translation/review_alerts.py) · [Relecture](../../src/babel_quill/translation/review_model.py) · [Glossaire](../../src/babel_quill/translation/glossary_build.py) · [Cas](../../src/babel_quill/export/cases.py) |
| Export et évaluation | Les titres OPF, le sommaire, les gabarits XHTML et les segments de lecture utilisent `ru` et `fr`. Le corpus v1 lie un EPUB russe–français à des empreintes et à des jeux figés. | Employer les balises des deux langues dans l’EPUB et des noms de styles liés au rôle du texte. Conserver le corpus v1 et ses empreintes comme référence de régression. [Export](../../src/babel_quill/export/epub.py) · [Gabarits](../../src/babel_quill/export/templates/chapter.xhtml.j2) · [Segments](../../src/babel_quill/export/segments.py) · [Corpus v1](../../dataset/README.md) |

## Branches P0

Les trois branches partagent le modèle décrit dans la décision d’architecture. `feat/language-profiles` livre ce socle sur `main`. Les deux autres pourront démarrer depuis ce socle et avancer indépendamment. L’intégration finale testera aussi la traduction locale d’un EPUB importé.

### `feat/language-profiles`

Le périmètre couvre les métadonnées, les formats persistés, les profils d’extraction et de normalisation, les tâches et l’export EPUB. Le parcours local de la v0.5.0 continue de servir la paire historique pendant la transition.

- Un espace v1 russe–français, préparé avec la v0.5.0 sur du texte fictif, se rouvre par les entrées CLI habituelles. Les identifiants, approbations et révisions sont retrouvés, et une reprise sans changement réutilise les réponses compatibles. Un changement de paire est refusé avant la réécriture des instantanés.
- Des fixtures allemand–anglais et japonais–anglais exécutent le pipeline avec des résultats de traduction fournis ou simulés. Le japonais permet de vérifier les frontières, la ponctuation et les caractères sans séparateurs d’espaces. Les deux EPUB passent EPUBCheck et contiennent les bons textes et tags de langue dans le paquet, les chapitres et le sommaire.
- L’OCR utilise le modèle linguistique annoncé, vérifié avec un test de l’appel et un PDF d’essai pour le parcours historique. Un modèle manquant donne un diagnostic. Les règles propres au russe–français s’activent uniquement sur le profil prévu.

Traçabilité à compléter dans la branche à partir de `FR-EXT-003`, `FR-DAT-001` à `FR-DAT-008`, `FR-SEG-002`, `FR-EPB-002` et `FR-EPB-005`.

### `feat/epub-import`

Le périmètre couvre les EPUB 3 reflowables sans DRM. Lire le paquet déclaré par le conteneur, suivre le `spine` pour l’ordre principal et utiliser la navigation et les ancres pour relier les sections et les notes. Les paragraphes, dialogues, emphases et liens pris en charge deviennent des données structurées. Les images prises en charge restent des ressources locales. [Paquet EPUB, manifeste et ordre de lecture](https://www.w3.org/TR/epub-33/#sec-package-doc)

- Un EPUB synthétique dont l’ordre des entrées ZIP diffère de celui du `spine` conserve le bon ordre et les adresses de provenance. Le texte du sommaire et les notes hors flux principal gardent leur rôle, avec les liens correspondants.
- L’export avec une traduction fournie conserve le texte, les emphases de la source, les notes et les images prises en charge. La validation vérifie la couverture, les ancres internes et EPUBCheck. L’import préserve les frontières déclarées dans le document.
- Un conteneur illisible, chiffré ou comportant une référence de ressource invalide produit un diagnostic avant publication d’un nouvel instantané. Le lecteur traite uniquement les ressources EPUB locales, sans exécuter de contenu actif. Pour les structures hors périmètre, le diagnostic indique la ressource et l’incidence sur la couverture.

Traçabilité à compléter à partir de `FR-EXT-004`, `FR-EXT-006` à `FR-EXT-008`, `FR-EPB-006`, `FR-EPB-010` et `FR-EPB-012`.

### `feat/multilingual-local-translation`

Le périmètre couvre la première passe avec Hy‑MT3 et llama.cpp. Il réutilise l’installation, la vérification des poids, le cycle du serveur, la sélection CPU/GPU, les révisions et le stockage des réponses. Le fournisseur reçoit les langues du lot et annonce les couples qu’il sait traiter. Les fiches Tencent listent l’allemand, le japonais et l’anglais. La recette vérifie les directions retenues avec les poids quantifiés utilisés dans Babel Quill. [Hy‑MT3‑1.8B](https://huggingface.co/tencent/Hy-MT3-1.8B#supported-languages) · [Hy‑MT3‑7B](https://huggingface.co/tencent/Hy-MT3-7B#supported-languages)

- Les tests simulés vérifient les consignes et le glossaire transmis sur les deux nouvelles paires, le refus explicite d’un couple indisponible, la séparation des points de reprise par couple, la reprise après interruption et la protection des révisions approuvées.
- Une recette sur des extraits fictifs allemand–anglais et japonais–anglais vérifie les sorties avec une relecture bilingue, l’export et l’absence de trafic hors boucle locale après installation des ressources. La recette russe–français couvre la continuité avec la v0.5.0.
- Les essais consignent le modèle, la quantification, les langues, le placement, le débit et les pics RAM/VRAM. Vérifier le repli CPU, les diagnostics de mémoire insuffisante et la gestion des générations vides ou tronquées. Les résultats servent à documenter les configurations testées et leurs limites.

Traçabilité à compléter à partir de `FR-TRN-001`, `FR-TRN-010`, `FR-LOC-003`, `FR-LOC-008` et `FR-LOC-011` à `FR-LOC-016`.
