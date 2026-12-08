# Guide utilisateur

## Installer et préparer un ouvrage

Exécuter `pdm sync -G dev` dans le dépôt. Sur Ubuntu, installer `tesseract-ocr` et `tesseract-ocr-rus` pour l’OCR. Le test d’OCR utilise aussi la police DejaVu Sans du paquet `fonts-dejavu-core`.

Pour l’export complet, utiliser Java et EPUBCheck 5.3.0, la version de référence de la CI. Placer un lanceur `epubcheck` dans le PATH. Avec la distribution JAR, le lanceur peut exécuter `exec java -jar /chemin/epubcheck.jar "$@"`. Vérifier les deux dépendances avec `pdm run epubcheck --version` et `pdm run tesseract --list-langs`. La liste de Tesseract doit contenir `rus`. [Distribution EPUBCheck de référence](https://github.com/w3c/epubcheck/releases/tag/v5.3.0)

Configurer les métadonnées à partir de `books/efremov/hour-of-the-bull/metadata.yaml`. Utiliser un espace de travail par ouvrage. `--workspace` et `--rules` sont des options globales placées avant la sous-commande. `RUSLIT_WORKSPACE` permet aussi de définir le dossier. Dans le dépôt, placer l’espace sous `.ruslit-work/`. On peut également choisir un répertoire personnel hors dépôt.

```bash
export RUSLIT_WORKSPACE=.ruslit-work/mon-livre
pdm run ruslit extract mon-livre.pdf --ocr
pdm run ruslit normalize
pdm run ruslit segment metadata.yaml
pdm run ruslit chapters
pdm run ruslit export --preview --check-preview
```

Avec une source TXT, déposer un fichier UTF-8 et séparer les paragraphes par des lignes vides. Dans `extracted.json`, la numérotation commence à 1. Consulter `normalized.json` pour voir les corrections et leurs localisations, puis `validation.json` pour les points à revoir.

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

Le champ facultatif `forms` associe des formes fléchies ou des sigles russes à la traduction `preferred`. La traduction locale et le banc d’essai utilisent les mêmes règles pour sélectionner ces formes dans le passage.

## Installer le moteur de traduction locale

La configuration de référence utilise Ubuntu x86-64, un pilote NVIDIA fonctionnel, llama.cpp `b12977` avec les bibliothèques d’exécution CUDA 12.8 et Hy‑MT3‑1.8B en GGUF `Q4_K_M`. Les binaires précompilés permettent de lancer le serveur avec le pilote NVIDIA. L’installation Python se fait avec `pdm sync -G dev`. [Binaires officiels llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b12977) · [Poids Tencent et empreinte](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/blob/02969629feae5b30a9c084179517a5de188f8862/Hy-MT3-1.8B-Q4_K_M.gguf)

Depuis la racine du dépôt, télécharger et vérifier les fichiers. Le répertoire `.ruslit-work/` est ignoré par Git.

```bash
nvidia-smi

ruslit_local=.ruslit-work/local-translation
ruslit_llama_url=https://github.com/ggml-org/llama.cpp/releases/download/b12977
ruslit_llama_archive=llama-b12977-bin-ubuntu-cuda-12.8-x64.tar.gz
ruslit_model=Hy-MT3-1.8B-Q4_K_M.gguf
ruslit_model_url=https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/02969629feae5b30a9c084179517a5de188f8862

mkdir -p "$ruslit_local"/{downloads,models,runtime}
(
  set -e
  cd "$ruslit_local/downloads"
  curl -fLO "$ruslit_llama_url/$ruslit_llama_archive"
  curl -fLO "$ruslit_llama_url/cudart-$ruslit_llama_archive"
  curl -fLO "$ruslit_model_url/$ruslit_model"

  sha256sum --check <<'EOF'
894a5a682bf6dd95782b2f3225da8eb042ec99dc1d934b0d6d8ac1088a2b9ef9  llama-b12977-bin-ubuntu-cuda-12.8-x64.tar.gz
55bdcd57443b431f9397a7256dc9d292ceb9b001e452405be0d72662bc948964  cudart-llama-b12977-bin-ubuntu-cuda-12.8-x64.tar.gz
bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942  Hy-MT3-1.8B-Q4_K_M.gguf
EOF
  tar -xzf "$ruslit_llama_archive" -C ../runtime
  tar -xzf "cudart-$ruslit_llama_archive" -C ../runtime
  mv "$ruslit_model" ../models/
)
```

Charger la [configuration d’exemple](../roadmap/local-translation/llama-server.env.example) depuis la racine du dépôt. Pour changer le port, le chemin du modèle ou les réglages GPU, adapter une copie dans `.ruslit-work/local-translation/`.

```bash
source roadmap/local-translation/llama-server.env.example
ruslit_runtime=.ruslit-work/local-translation/runtime
ruslit_server=$(find "$ruslit_runtime" -name llama-server -type f -print -quit)
ruslit_libraries=$(find "$ruslit_runtime" -name 'libcudart.so*' -type f -printf '%h\n' -quit)
LD_LIBRARY_PATH="${ruslit_libraries}${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}" "$ruslit_server" --offline
```

Une fois le serveur prêt, envoyer une phrase fictive depuis un second terminal. La requête reste sur la machine. [API de llama-server](https://github.com/ggml-org/llama.cpp/blob/b12977/tools/server/README.md)

```bash
curl --noproxy '*' --fail-with-body --silent --show-error \
  http://127.0.0.1:8080/v1/chat/completions \
  --json '{
    "model": "hy-mt3-1.8b-q4-k-m",
    "messages": [{"role":"user","content":"Translate into French. Return only the translation.\n\nУтром Лена открыла окно и услышала дождь."}],
    "max_tokens": 64,
    "temperature": 0
  }'
```

## Traduire et réviser

```bash
pdm run ruslit tasks --stage faithful
pdm run ruslit import-results .ruslit-work/mon-livre/results.json 'Révision éditoriale'
```

Le fichier `tasks.json` liste les lots et sépare le contexte des unités à traduire. La réponse attend un seul objet pour chaque `items[].id` de tous les lots. Exemple de forme avec un identifiant fictif.

```json
{"results":[{"id":"p-exemple-1","text":"La mer était calme.","issues":[]}]}
```

Ajouter `--ai-assisted` à l’import si un modèle a produit ou révisé le texte. Les autres passes sont `literary`, `verify` et `harmonize`. `--chapter` est répétable et limite les tâches aux chapitres choisis. `--force` relance une passe déjà enregistrée. Conserver toute révision manuelle approuvée avec `approve IDENTIFIANT correction.txt`.

### Première passe avec Hy‑MT3

Avec le serveur local en marche, utiliser la [configuration de référence](../roadmap/local-translation/llama-provider.yaml). Ses chemins relatifs partent du répertoire courant. Le port, l’alias du modèle et la taille de contexte doivent correspondre à la configuration du serveur.

```bash
pdm run ruslit --workspace .ruslit-work/mon-livre --rules regles.yaml \
  translate-local roadmap/local-translation/llama-provider.yaml --chapter CHAPITRE

pdm run ruslit --workspace .ruslit-work/mon-livre --rules regles.yaml \
  run mon-livre.txt metadata.yaml --local-config roadmap/local-translation/llama-provider.yaml
```

`translate-local` reprend les unités en attente. Omettre `--chapter` pour traiter tout l’ouvrage. Le fournisseur envoie chaque unité au serveur sur `127.0.0.1`, avec les termes du glossaire qui figurent dans son texte. Les révisions gardent la version du moteur, l’empreinte des poids et les tokens déclarés par le serveur. Relire le résultat en regard du russe avant validation éditoriale.

Si une génération atteint la limite ou renvoie un texte vide, la commande s’arrête à l’unité concernée. Ajuster `output_tokens` ou diminuer `--limit` pour fractionner une unité longue. `--limit` règle la taille estimée des tâches en octets, tandis que `context_tokens` et `output_tokens` s’expriment en tokens du modèle. Après une erreur GPU, relancer le serveur avec moins de couches sur le GPU ou avec `--device none --n-gpu-layers 0`, puis répéter la commande. Les unités terminées sont déjà dans le livre et les réponses validées restent disponibles dans le point de reprise local.

### Choix automatique du modèle local

Sur Linux, utiliser le fichier `llama-auto.yaml` avec le moteur déjà installé. Placer les deux fichiers GGUF de Tencent dans le répertoire `model_directory`. Pour le GPU NVIDIA, préparer `LD_LIBRARY_PATH` comme dans la section d’installation si le moteur utilise les bibliothèques CUDA fournies séparément. [Configuration d’exemple](../roadmap/local-translation-model-selection/llama-auto.yaml) · [Installation et empreintes des modèles](../roadmap/local-translation-model-selection/measurements.md#profils-de-référence)

```bash
pdm run ruslit --workspace .ruslit-work/mon-livre translate-local \
  roadmap/local-translation-model-selection/llama-auto.yaml --dry-run
pdm run ruslit --workspace .ruslit-work/mon-livre translate-local \
  roadmap/local-translation-model-selection/llama-auto.yaml --chapter CHAPITRE
```

Le même fichier fonctionne avec `run SOURCE METADATA --local-config CHEMIN`. L’aperçu indique les ressources et le profil prévu sans démarrer le serveur ni calculer les empreintes des poids. En exécution normale, le 7B en `Q4_K_M` est essayé en premier quand ses poids et au moins un profil tiennent dans l’enveloppe disponible. Le 1.8B prend le relais quand le 7B est absent, trop gourmand ou échoue au chargement. Sans GPU NVIDIA mesurable, la décision s’appuie sur la RAM et les profils CPU.

Le budget GPU par défaut est de 2 500 Mo (2 384 Mio). Le sélecteur tient compte de la VRAM libre et conserve une marge pour le reste du système. La répartition s’appuie sur des estimations mesurées avec un créneau de 3 072 tokens, 1 200 tokens en sortie et des lots de calcul de 128 tokens. Le budget filtre les profils avant chargement. L’occupation instantanée peut évoluer pendant l’exécution.

Le mode automatique ouvre un serveur sur la boucle locale et l’arrête en fin de commande. Les révisions et points de reprise conservent les poids, la version du moteur, le backend et le nombre de couches GPU chargées. Si une interruption survient pendant une génération, relancer la commande pour reprendre les unités en attente avec les ressources disponibles à ce moment-là. Avec un serveur lancé manuellement et des réglages GPU ou de contexte personnalisés, utiliser le fichier de configuration explicite décrit ci-dessus.

### Glossaire et relectures locales

Installer les poids GGUF officiels de Qwen3‑4B dans le répertoire des modèles locaux pour utiliser le profil de relecture d’exemple. La configuration épingle le fichier, le SHA‑256 et la version de llama.cpp. Régler `gpu_layers` et le budget de VRAM pour la machine utilisée. Le profil de relecture se charge après la fermeture du traducteur. [Poids officiels](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b) · [Configuration de relecture](../roadmap/local-translation-review/llama-review.yaml)

```bash
pdm run ruslit --workspace .ruslit-work/mon-livre run source.txt metadata.yaml --preview \
  --local-config roadmap/local-translation-model-selection/llama-auto.yaml \
  --local-review roadmap/local-translation-review/llama-review.yaml
```

Donner une valeur positive à `glossary_limit` pour construire automatiquement le glossaire à partir d’occurrences répétées. Le fichier `generated-glossary.json` conserve les formes observées, les équivalents proposés et les cas incertains. Les règles éditoriales fournies gardent la priorité. La commande `glossary-local CONFIG` peut aussi construire ce fichier à partir de l’ouvrage déjà segmenté.

La première traduction écrit `local-alerts.json`. La commande `review-local CONFIG` peut ensuite relire un ouvrage traduit, en limitant ses appels aux passages signalés et aux retouches à vérifier. Le rapport `local-review.json` contient les alertes, les décisions et les modifications. Les relectures validées sont enregistrées dans les révisions du livre. Les réponses déjà enregistrées sont réutilisées si le texte, les alertes et le profil de relecture sont identiques.

### Première passe avec un budget OpenAI

Travailler dans l’espace local de l’ouvrage. Choisir un modèle compatible avec le mode JSON de [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), et renseigner ses tarifs standard en USD par million de tokens. Commencer par une estimation ciblée. Les variables de l’exemple représentent le modèle, le plafond **total** de l’ouvrage et les deux tarifs.

```bash
pdm run ruslit translate --stage faithful --chapter CHAPITRE --dry-run \
  --model "$RUSLIT_OPENAI_MODEL" --budget "$PLAFOND_USD" \
  --input-per-million "$TARIF_ENTREE_USD" --output-per-million "$TARIF_SORTIE_USD"
```

Le mode `--dry-run` affiche le volume en attente, l’estimation au tarif saisi et le solde de l’ouvrage. Il fonctionne sans clé et ne modifie ni le budget ni la traduction. Pour engager un petit essai, configurer `OPENAI_API_KEY` dans le shell, remplacer `--dry-run` par `--allow-network --max-requests 1` et conserver les autres options. Cette commande envoie le texte et son contexte à l’API.

Une fois le budget enregistré, relancer `ruslit translate --stage faithful --chapter CHAPITRE --allow-network` dans le même espace. Le modèle, les tarifs et le solde enregistrés sont réutilisés. `--budget` peut remplacer le plafond total sans effacer l’historique. Pour changer de modèle, indiquer explicitement ses deux tarifs. `--max-requests` et `--total-tokens` limitent toujours chaque invocation, tentatives comprises.

Le journal `openai-budget.json` réserve le coût de chaque tentative avant l’envoi. Le coût est ensuite recalculé à partir de la consommation rapportée, même si une réponse inutilisable doit être retentée. Sans données de consommation, la réserve est conservée. Si une nouvelle tentative dépasse le solde, la commande s’arrête avec un diagnostic. Les lots déjà reçus et enregistrés sont réutilisés à paramètres identiques, y compris les sous-segments d’un paragraphe long.

Ce plafond s’applique aux appels faits depuis cet espace de travail. Utiliser un seul espace par ouvrage. L’estimation d’entrée repose sur la taille UTF-8 du message, avec la sortie maximale configurée. Le journal reste distinct de la facture du fournisseur. Vérifier les tarifs du modèle avant un essai réel.

## Générer l’EPUB

```bash
pdm run ruslit validate
pdm run ruslit export
pdm run ruslit export --preview --chapter CHAPITRE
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
