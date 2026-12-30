# Guide utilisateur

## Essayer l’interface de bureau

Depuis un clone avec Python 3.12 à 3.14, lancez ces commandes depuis la racine du dépôt. Vous pouvez préparer les outils de traduction directement dans la fenêtre. [Installer sous Ubuntu](#installer-et-préparer-un-ouvrage) · [Préparer macOS ou Windows](#préparer-le-moteur-sur-macos-apple-silicon-et-windows-x64)

```bash
pdm sync -G gui
pdm run babel-quill-gui
```

Si des outils manquent, la fenêtre affiche **Préparer les outils** et les prérequis à corriger. Si seul EPUBCheck manque, la préparation conserve le profil de traduction actif, y compris celui fourni par `--local-config`. Sinon, la confirmation annonce la préparation du profil automatique (Hy‑MT3 1.8B Q4_K_M, environ 1,35 Go de poids, et llama.cpp) et indique qu’il deviendra le profil actif. Aucun téléchargement ni changement de profil ne commence sans confirmation.

L’installation s’exécute dans un processus distinct et affiche ses étapes et la progression de curl. **Annuler l’installation** ou fermer la fenêtre demande un arrêt propre : le transfert est interrompu, les fichiers partiels sont conservés et les fichiers déjà vérifiés sont réutilisés. Un transfert qui reste sous 1 octet/s pendant 30 s est interrompu par curl ; des tentatives de reprise peuvent suivre. Les fichiers de l’installateur restent dans `.babel-quill-work/`.

Pour les profils automatiques, la taille du fichier GGUF est vérifiée à l’ouverture, sans recalculer son empreinte. Si la vérification SHA‑256 échoue au lancement d’une traduction, la fenêtre propose **Réparer les outils**. Pour un profil personnalisé, vous pouvez aussi réparer les poids et la configuration en dehors de l’application avant de la relancer.

Cliquez sur **+**, choisissez un EPUB, un PDF ou un TXT, puis confirmez ses langues. Vous pouvez importer avant l’installation : après réussite, **Traduire** devient disponible pour le même ouvrage, sans nouvel import. La traduction utilise le profil local produit par l’installateur. Une configuration déjà prête n’est pas remplacée. **Arrêter** attend la fin de l’opération en cours. **Reprendre** réutilise le travail déjà enregistré. Une fois l’EPUB validé, ouvrez-le dans le lecteur associé depuis la fiche de l’ouvrage.

Depuis un clone, la bibliothèque se trouve par défaut dans `.babel-quill-work/desktop/`. Les ouvrages restent accessibles après fermeture. Gardez les fichiers source à leur emplacement pour pouvoir reprendre ensuite. `--library` change le dossier de bibliothèque et `--local-config` sélectionne un autre fichier de profil pour le lancement de l’application. La fiche de l’ouvrage affiche le profil retenu et ouvre l’EPUB final dans le lecteur associé.

Pour repartir de zéro après un arrêt, choisissez **Supprimer la traduction** et confirmez. L’application efface la progression et les fichiers de travail et conserve la source. Ajoutez de nouveau le fichier avec **+**. Le modèle sera choisi au prochain lancement selon les ressources disponibles.

## Essayer un paquet de validation

Les archives Ubuntu 24.04 et Fedora 45 ont passé une traduction réelle sur CPU. Les paquets Windows x64 et macOS ARM64 sont destinés à la qualification. [État des paquets](../roadmap/graphical-interface/README.md#paquets-de-validation)

Après extraction, lancez `babel-quill` sous Linux, `babel-quill.exe` sous Windows ou `Babel Quill.app` sous macOS. Les paquets de validation embarquent l’interpréteur Python et Qt. La bibliothèque et les modèles sont conservés dans le répertoire de données de l’utilisateur. Vous pouvez définir `BABEL_QUILL_HOME` sur un autre répertoire parent de `.babel-quill-work`, par exemple un clone déjà configuré.

Pour préparer la traduction locale, rendez d’abord `curl` et `java` accessibles dans le `PATH`, puis utilisez **Préparer les outils** dans la fenêtre. L’installateur réutilise celui des paquets et choisit CUDA sous Linux si un GPU NVIDIA est détecté, le CPU sinon. Il installe EPUBCheck, llama.cpp et Hy‑MT3 1.8B dans le répertoire de données. Le premier lancement nécessite une connexion et télécharge environ 1,35 Go de poids. L’alternative en ligne de commande ci-dessous conserve le mode CPU ; son option `--model 7b` permet d’installer le 7B.

| Plateforme | Commande depuis le dossier d’extraction |
| --- | --- |
| Linux | `./babel-quill/babel-quill-worker --setup-tools` |
| Windows | `.\babel-quill\babel-quill-worker.exe --setup-tools` |
| macOS | `"./Babel Quill.app/Contents/MacOS/babel-quill-worker" --setup-tools` |

Pour l’OCR, installez aussi Tesseract et le modèle de langue souhaité. Sous Windows, le moteur demande le runtime Visual C++ x64. [Construction des archives](../roadmap/graphical-interface/README.md#paquets-de-validation)

## Installer et préparer un ouvrage

Depuis la racine du dépôt, sur Ubuntu 24.04 x86-64, lancez l’installateur.

```bash
./scripts/install.sh
export PATH="$PWD/.babel-quill-work/tools/bin:$PATH"
```

Le script installe les paquets Ubuntu manquants via apt, puis configure Python, PDM, Tesseract avec le russe, Java, EPUBCheck et la traduction hors ligne. Il peut demander le mot de passe sudo pour les paquets système. Exécutez la ligne `export` depuis la racine du dépôt dans chaque terminal où vous souhaitez utiliser les commandes du guide.

- `./scripts/install.sh --demo` prépare uniquement l’environnement Python pour la démo.
- `./scripts/install.sh --model 1.8b` télécharge environ 1,35 Go de poids. `--model 7b` télécharge environ 5,15 Go. L’installation complète télécharge les deux modèles pour environ 6,5 Go.
- `./scripts/install.sh --cpu` choisit l’édition CPU de llama.cpp. Par défaut, le script prend l’édition CUDA lorsqu’un GPU NVIDIA est détecté avec un pilote opérationnel.

Vous pouvez relancer l’installation après une interruption. Le script réutilise les dépendances disponibles et vérifie les empreintes des fichiers téléchargés. Le moteur, les modèles, EPUBCheck et le profil de traduction restent dans `.babel-quill-work/`.

Dans un clone existant, relancez l’installateur pour reprendre les données locales. Si seul `.ruslit-work/` existe, le script crée `.babel-quill-work` comme lien symbolique vers ce dossier. Les deux chemins donnent alors accès aux mêmes ouvrages, poids et points de reprise.

Sur une autre distribution Linux, la démo peut aussi se lancer avec Python 3.12 ou plus récent et PDM. Exécutez `pdm sync --prod` puis `pdm run python examples/demo.py`.

### Préparer le moteur sur macOS Apple Silicon et Windows x64

Pour essayer le portage CPU, partez d’un clone de développement. Installez Python 3.12 à 3.14 et PDM, puis rendez `curl` et `java` accessibles dans le `PATH`. Sous Windows, installez aussi le runtime Visual C++ x64 requis par llama.cpp. [Runtime Visual C++](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170)

Depuis la racine du dépôt, ces commandes installent EPUBCheck, le binaire llama.cpp correspondant à la machine et le modèle Hy‑MT3 1.8B.

```bash
pdm sync -G gui
pdm run python -m babel_quill.installation epubcheck
pdm run python -m babel_quill.installation translation cpu 1.8b
pdm run babel-quill-gui
```

Le moteur charge le profil `.babel-quill-work/local-translation/installed-auto.yaml` et lance EPUBCheck avec Java lorsqu’aucune commande `epubcheck` n’est déjà dans le `PATH`. Pour l’OCR des PDF numérisés, installez également Tesseract et le modèle correspondant à la langue source. Vérifiez sa présence avec `tesseract --list-langs`. [Installation de Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html)

### Préparer un ouvrage

Configurer les métadonnées à partir de `books/efremov/hour-of-the-bull/metadata.yaml`. Utiliser un espace de travail par ouvrage. `--workspace` et `--rules` sont des options globales placées avant la sous-commande. `BABEL_QUILL_WORKSPACE` permet aussi de définir le dossier. Dans le dépôt, placer l’espace sous `.babel-quill-work/`. On peut également choisir un répertoire personnel hors dépôt.

```bash
export BABEL_QUILL_WORKSPACE=.babel-quill-work/mon-livre
pdm run babel-quill extract mon-livre.pdf --metadata metadata.yaml --ocr
pdm run babel-quill normalize
pdm run babel-quill segment metadata.yaml
pdm run babel-quill chapters
pdm run babel-quill export --preview --check-preview
```

Avec une source TXT, déposer un fichier UTF-8 et séparer les paragraphes par des lignes vides. Dans `extracted.json`, la numérotation commence à 1. Consulter `normalized.json` pour voir les corrections et leurs localisations, puis `validation.json` pour les points à revoir.

#### Importer un EPUB

Utilisez un EPUB 3 à mise en page adaptable, sans chiffrement, et un fichier de métadonnées avec les titres et les langues de votre édition bilingue. Le premier import dans un espace de travail exige ces métadonnées. Le lecteur suit l’ordre du `spine` et garde le sommaire hiérarchique, les titres, les emphases, les liens internes et les notes balisées dans les documents de lecture. Les illustrations locales PNG et JPEG restent à leur emplacement dans le texte source. [Ordre de lecture EPUB 3](https://www.w3.org/TR/epub-33/#sec-spine-elem)

```bash
pdm run babel-quill --workspace .babel-quill-work/mon-livre \
  run mon-livre.epub metadata.yaml --preview --check-preview
```

Cette commande prépare un aperçu. Pour compléter l’édition, exportez les tâches et importez vos traductions, ou utilisez le fournisseur de traduction de votre choix parmi ceux compatibles avec le couple de langues. [Traduire et réviser](#traduire-et-réviser)

Les ancrages renvoient au bloc bilingue correspondant. Les libellés du sommaire et les textes alternatifs des illustrations restent dans la langue source. Les liens externes conservent leur texte. L’édition générée applique la feuille de style de Babel Quill. Les options `--ocr`, `--segments` et les couleurs grammaticales sont réservées aux parcours compatibles décrits plus loin.

Ce premier import couvre les documents de lecture XHTML et les images PNG/JPEG. Les EPUB à mise en page fixe, les tables, les listes, le SVG et les autres médias intégrés au contenu produisent un diagnostic. Le lecteur refuse les archives dotées d’un manifeste de chiffrement, y compris celles qui l’utilisent pour des polices obfusquées. Les plafonds de lecture sont de 128 Mio pour le fichier, de 16 Mio par ressource lue et de 128 Mio au total après décompression. [Manifeste de chiffrement EPUB](https://www.w3.org/TR/epub-33/#sec-container-metainf)

#### Choisir les langues

Indiquez le couple dès `extract --metadata metadata.yaml` ou `run SOURCE metadata.yaml`. Les balises BCP 47 peuvent préciser l’écriture ou la région, comme `de-DE` ou `ja-Jpan-JP`. Les ouvrages historiques avec `title_ru` et `title_fr` utilisent le couple russe–français. [BCP 47](https://www.rfc-editor.org/rfc/rfc5646#section-2.2.9)

```yaml
book_id: le-port
source_title: Der Hafen
target_title: The Harbour
author: Auteur fictif
source_language: de-DE
target_language: en-GB
```

Le couple est associé à l’espace de travail. Utilisez un autre espace pour un changement de langue cible. Les PDF avec texte et les TXT disposent de profils spécialisés pour le russe, l’allemand et le japonais. Le profil générique utilise les blocs du fichier et les règles éditoriales fournies pour les autres langues. Avec un EPUB, Babel Quill récupère la structure du XHTML. L’option `--ocr` est disponible pour le russe, l’allemand et le japonais. Vérifiez la présence de `rus`, `deu` ou `jpn` avec `tesseract --list-langs`.

La première passe locale accepte deux langues ou écritures distinctes du catalogue Hy‑MT3. La génération automatique du glossaire et la relecture locale sont réservées au russe–français. [Première passe locale](#première-passe-avec-hymt3)

On peut corriger une frontière, conserver des vers ou documenter une césure dans un fichier de règles YAML. Passer `--rules regles.yaml` aux étapes concernées, puis relancer à partir de l’extraction si les seuils ou la disposition PDF changent.

```yaml
min_letters: 12
layout: auto
chapter_pattern: '(?i)^(глава\s+.+|пролог|эпилог)$'
boundaries:
  - {page: 5, order: 2, kind: chapter}
  - {page: 5, order: 8, kind: verse}
  - {page: 6, order: 3, kind: dialogue, split_lines: true}
  - {page: 6, order: 8, split_before: [3]}
  - {page: 6, order: 9, merge_previous: true}
  - {page: 6, order: 10, kind: note}
  - page: 7
    order: 1
    continue_from: {page: 6, order: 12}
    keep_together: true
note_links:
  - reference: {page: 6, order: 9}
    note: {page: 6, order: 10}
dehyphenations:
  'приключе-ние': 'приключение'
glossary:
  - russian: 'Общество'
    preferred: 'Société'
    forms: ['Общества', 'Обществу']
    category: 'concept'
    variants: []
summary: 'Résumé éditorial fourni par le lecteur.'
characters: []
places: []
style: 'Conserver le registre littéraire et le rythme des dialogues.'
```

Utiliser `continue_from` pour indiquer qu’un bloc poursuit un paragraphe d’une page précédente, même si une note s’intercale. La fusion conserve la note et les deux localisations. `keep_together` permet de conserver un tiret incident à l’intérieur du même bloc. Pour une césure de fin de page, fournir la forme corrigée dans `dehyphenations` si le trait d’union est artificiel.

Pour rétablir l’ordre de lecture des blocs d’une page, ajouter par exemple `block_order: {8: [1, 3, 2]}` si la page 8 comporte ces trois blocs. L’ordre doit citer chaque bloc de la page une fois, y compris les blocs de marge. Les numéros utilisés par les corrections et les notes restent ceux de l’extraction. Le changement d’ordre figure dans l’audit.

Le champ facultatif `forms` associe des formes fléchies ou des sigles à la traduction `preferred`. Les nouveaux glossaires peuvent utiliser `source_term` pour le terme source. La clé `russian` du format historique est aussi acceptée.

## Installer le moteur de traduction locale

L’installation prépare llama.cpp `b12977` et les poids GGUF Hy‑MT3 `Q4_K_M`. Sous Ubuntu, l’installateur ajoute les bibliothèques CUDA 12.8 lorsqu’il choisit le moteur CUDA. Le parcours de validation Windows et macOS utilise le CPU. Le profil `.babel-quill-work/local-translation/installed-auto.yaml` démarre et arrête le serveur pour chaque commande de traduction. [Binaires officiels llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b12977) · [Révisions et empreintes des poids](../roadmap/local-translation-model-selection/measurements.md#profils-de-référence)

## Traduire et réviser

```bash
pdm run babel-quill tasks --stage faithful
pdm run babel-quill import-results .babel-quill-work/mon-livre/results.json 'Révision éditoriale'
```

Le fichier `tasks.json` liste les lots et sépare le contexte des unités à traduire. La réponse attend un seul objet pour chaque `items[].id` de tous les lots. Exemple de forme avec un identifiant fictif.

```json
{"results":[{"id":"p-exemple-1","text":"La mer était calme.","issues":[]}]}
```

Ajouter `--ai-assisted` à l’import si un modèle a produit ou révisé le texte. Les autres passes sont `literary`, `verify` et `harmonize`. `--chapter` est répétable et limite les tâches aux chapitres choisis. `--force` relance une passe déjà enregistrée. Conserver toute révision manuelle approuvée avec `approve IDENTIFIANT correction.txt`.

### Première passe avec Hy‑MT3

Les profils Hy‑MT3 7B et 1.8B en `Q4_K_M` utilisent le même catalogue de 102 langues et variantes d’écriture annoncées par Tencent. Le fournisseur construit le prompt à partir des noms de la source et de la cible. La qualité d’une direction se vérifie sur les textes que l’on souhaite traduire. [Catalogue GGUF du 7B](https://huggingface.co/tencent/Hy-MT3-7B-GGUF#supported-languages) · [Catalogue GGUF du 1.8B](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF#supported-languages)

Utilisez `zh-Hans` et `zh-Hant` pour le chinois simplifié et traditionnel, `kk-Arab` et `kk-Cyrl` pour le kazakh, ou `mn-Mong` et `mn-Cyrl` pour le mongol. Pour le chinois, `zh-TW`, `zh-HK` et `zh-MO` indiquent le traditionnel en l’absence de sous-balise d’écriture. Les balises simples `kk` et `mn` correspondent aux écritures arabe et mongole traditionnelle dans le catalogue Tencent. Les variantes régionales comme `en-GB` figurent dans l’EPUB, les révisions et les points de reprise. Le prompt utilise le nom anglais de la langue.

Avec le serveur local en marche, utiliser la [configuration de référence](../roadmap/local-translation/llama-provider.yaml). Ses chemins relatifs partent du répertoire courant. Le port, l’alias du modèle et la taille de contexte doivent correspondre à la configuration du serveur.

```bash
pdm run babel-quill --workspace .babel-quill-work/mon-livre --rules regles.yaml \
  translate-local roadmap/local-translation/llama-provider.yaml --chapter CHAPITRE

pdm run babel-quill --workspace .babel-quill-work/mon-livre --rules regles.yaml \
  run mon-livre.txt metadata.yaml --local-config roadmap/local-translation/llama-provider.yaml
```

`translate-local` reprend les unités en attente. Omettre `--chapter` pour traiter tout l’ouvrage. Le fournisseur envoie chaque unité au serveur sur `127.0.0.1`, avec les termes du glossaire qui figurent dans son texte. Les révisions gardent la version du moteur, l’empreinte des poids et les tokens déclarés par le serveur. Relire la traduction en regard du texte original avant validation éditoriale.

Si une génération atteint la limite ou renvoie un texte vide, la commande s’arrête à l’unité concernée. Ajuster `output_tokens` ou diminuer `--limit` pour fractionner une unité longue. `--limit` règle la taille estimée des tâches en octets, tandis que `context_tokens` et `output_tokens` s’expriment en tokens du modèle. Après une erreur GPU, relancer le serveur avec moins de couches sur le GPU ou avec `--device none --n-gpu-layers 0`, puis répéter la commande. Les unités terminées sont déjà dans le livre et les réponses validées restent disponibles dans le point de reprise local.

### Choix automatique du modèle local

Utiliser le profil produit par `./scripts/install.sh` pour estimer les ressources puis traduire. Pour personnaliser les limites de RAM, de VRAM ou le nombre de fils CPU, modifier une copie du profil généré.

```bash
pdm run babel-quill --workspace .babel-quill-work/mon-livre translate-local \
  .babel-quill-work/local-translation/installed-auto.yaml --dry-run
pdm run babel-quill --workspace .babel-quill-work/mon-livre translate-local \
  .babel-quill-work/local-translation/installed-auto.yaml --chapter CHAPITRE
```

Le même fichier fonctionne avec `run SOURCE METADATA --local-config CHEMIN`. L’aperçu indique les ressources et le profil prévu sans démarrer le serveur ni calculer les empreintes des poids. En exécution normale, le 7B en `Q4_K_M` est essayé en premier quand ses poids et au moins un profil tiennent dans l’enveloppe disponible. Le 1.8B prend le relais quand le 7B est absent, trop gourmand ou échoue au chargement. La répartition CUDA est disponible sous Linux avec un GPU NVIDIA mesurable. La sélection sous Windows et macOS ainsi que le repli Linux s’appuient sur la RAM disponible et les profils CPU.

Le budget GPU par défaut est de 2 500 Mo (2 384 Mio). Le sélecteur tient compte de la VRAM libre et conserve une marge pour le reste du système. La répartition s’appuie sur des estimations mesurées avec un créneau de 3 072 tokens, 1 200 tokens en sortie et des lots de calcul de 128 tokens. Le budget filtre les profils avant chargement. L’occupation instantanée peut évoluer pendant l’exécution.

Le mode automatique ouvre un serveur sur la boucle locale et l’arrête en fin de commande. Les révisions et points de reprise conservent les poids, la version du moteur, le backend et le nombre de couches GPU chargées. Si une interruption survient pendant une génération, relancer la commande pour reprendre les unités en attente avec les ressources disponibles à ce moment-là. Avec un serveur lancé manuellement et des réglages GPU ou de contexte personnalisés, utiliser le fichier de configuration explicite décrit ci-dessus.

### Glossaire et relectures locales

Le glossaire fourni avec `--rules` fonctionne avec les langues du catalogue. Par exemple, pour fixer la lecture d’un prénom japonais, indiquer `source_term: 澪` et `preferred: Mio` dans une entrée. Après modification du glossaire, `translate-local CONFIG --chapter CHAPITRE --force` relance la première passe sur le chapitre et protège les traductions approuvées.

Le profil d’exemple applique les contrôles et les retouches déterministes. Il utilise le glossaire disponible et consigne les alertes à examiner dans le rapport. [Configuration de relecture](../roadmap/local-translation-review/llama-review.yaml)

```bash
pdm run babel-quill --workspace .babel-quill-work/mon-livre run source.txt metadata.yaml --preview \
  --local-config .babel-quill-work/local-translation/installed-auto.yaml \
  --local-review roadmap/local-translation-review/llama-review.yaml
```

Pour essayer un modèle de relecture, renseigner `reviewer` dans une configuration locale avec le fichier GGUF, son SHA‑256 et la version de llama.cpp. En ajoutant `server_path`, la commande lance le relecteur après la fermeture du traducteur. Avec un modèle configuré, donner une valeur positive à `glossary_limit` ou lancer `glossary-local CONFIG` pour proposer des entrées à partir d’occurrences répétées. Le fichier `generated-glossary.json` conserve les formes observées, les équivalents proposés et les cas incertains. Les règles éditoriales fournies gardent la priorité.

La première traduction écrit `local-alerts.json`. La commande `review-local CONFIG` peut ensuite relire un ouvrage traduit, en limitant ses appels aux passages signalés et aux retouches à vérifier. Le rapport `local-review.json` contient les alertes, les décisions et les modifications. Les relectures validées sont enregistrées dans les révisions du livre. Les réponses déjà enregistrées sont réutilisées si le texte, les alertes et le profil de relecture sont identiques.

### Première passe avec un budget OpenAI

Travailler dans l’espace local de l’ouvrage. Choisir un modèle compatible avec le mode JSON de [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), et renseigner ses tarifs standard en USD par million de tokens. Commencer par une estimation ciblée. Les variables de l’exemple représentent le modèle, le plafond **total** de l’ouvrage et les deux tarifs.

```bash
pdm run babel-quill translate --stage faithful --chapter CHAPITRE --dry-run \
  --model "$BABEL_QUILL_OPENAI_MODEL" --budget "$PLAFOND_USD" \
  --input-per-million "$TARIF_ENTREE_USD" --output-per-million "$TARIF_SORTIE_USD"
```

Le mode `--dry-run` affiche le volume en attente, l’estimation au tarif saisi et le solde de l’ouvrage. Il fonctionne sans clé et ne modifie ni le budget ni la traduction. Pour engager un petit essai, configurer `OPENAI_API_KEY` dans le shell, remplacer `--dry-run` par `--allow-network --max-requests 1` et conserver les autres options. Cette commande envoie le texte et son contexte à l’API.

Une fois le budget enregistré, relancer `babel-quill translate --stage faithful --chapter CHAPITRE --allow-network` dans le même espace. Le modèle, les tarifs et le solde enregistrés sont réutilisés. `--budget` peut remplacer le plafond total sans effacer l’historique. Pour changer de modèle, indiquer explicitement ses deux tarifs. `--max-requests` et `--total-tokens` limitent toujours chaque invocation, tentatives comprises.

Le journal `openai-budget.json` réserve le coût de chaque tentative avant l’envoi. Le coût est ensuite recalculé à partir de la consommation rapportée, même si une réponse inutilisable doit être retentée. Sans données de consommation, la réserve est conservée. Si une nouvelle tentative dépasse le solde, la commande s’arrête avec un diagnostic. Les lots déjà reçus et enregistrés sont réutilisés à paramètres identiques, y compris les sous-segments d’un paragraphe long.

Ce plafond s’applique aux appels faits depuis cet espace de travail. Utiliser un seul espace par ouvrage. L’estimation d’entrée repose sur la taille UTF-8 du message, avec la sortie maximale configurée. Le journal reste distinct de la facture du fournisseur. Vérifier les tarifs du modèle avant un essai réel.

## Générer l’EPUB

```bash
pdm run babel-quill validate
pdm run babel-quill export
pdm run babel-quill export --preview --chapter CHAPITRE
```

La commande `run SOURCE METADATA` enchaîne les étapes et réemploie les traductions déjà enregistrées. Avec `--allow-network`, elle peut aussi exécuter la première passe avec le même budget par ouvrage et les mêmes limites par invocation. Le mode strict exige que tous les lots nécessaires soient achevés. `run … --preview --synthetic` fait fonctionner la chaîne hors ligne avec des résultats de test explicitement signalés. L’export accepte une couverture PNG ou JPEG locale via `--cover`. La page de titre reste typographique par défaut.


Pour comparer avec une lecture en segments courts, ajouter `--segments ALIGNEMENT.json` à la commande `export`. L’EPUB obtenu porte le suffixe `-segments`. Le fichier local d’alignement contient les paires dans leur ordre de lecture, pour chaque paragraphe à découper.

```json
{
  "schema_version": 1,
  "paragraphs": {
    "p-exemple-1": [
      {"ru": "Море тихое.", "fr": "La mer est calme."},
      {"ru": "Ветер стих.", "fr": "Le vent est tombé."}
    ]
  }
}
```

L’export vérifie que les segments reconstituent le texte et la traduction en vigueur. Les paragraphes sans paires déclarées s’affichent normalement.


L’option `--case-colors CAS.json` produit une version pédagogique portant le suffixe `-cases`. Les annotations désignent un mot par son indice à partir de zéro dans le paragraphe russe et par son texte exact. Les signes de ponctuation et les nombres ne comptent pas comme des mots. Les cas disponibles sont `gen`, `acc`, `dat`, `ins` et `prep`. Le nominatif conserve la couleur de lecture. Exemple pour « Море было тихим. ».

```json
{
  "schema_version": 1,
  "paragraphs": {
    "p-exemple-1": [{"index": 2, "word": "тихим", "case": "ins"}]
  }
}
```

La commande sans cette option produit la version de lecture. Dans Readest, le CSS de contenu `.ru .case-word { color: inherit !important; font-weight: inherit !important; }` neutralise la couleur et le semi-gras si on l’applique au livre seul. La légende reste sur la page de titre. La présence d’un bouton dans la barre du lecteur dépend de l’application.
