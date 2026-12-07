# Traduction locale russe–français

Branche `feat/local-translation`, issue de `main` après la release `v0.1.0`.

L’objectif est de produire une première traduction littéraire du russe vers le français entièrement hors ligne après installation du moteur et téléchargement des poids. Le premier essai associe Hy‑MT3‑1.8B en GGUF `Q4_K_M` à llama.cpp avec CUDA, sur la RTX 500 Ada. Le plafond visé est de **2 500 Mo de VRAM**.

## Jalons

### 1. Mettre à jour les dépendances et préparer la configuration

Le mode de traduction locale dépendra de **llama.cpp avec CUDA** pour l’inférence et du **fichier GGUF Hy‑MT3‑1.8B `Q4_K_M`** pour la traduction. Le guide d’installation du projet couvrira ces deux dépendances d’exécution. PDM continuera de gérer l’environnement Python.

- [x] Vérifier les versions de Python, PDM et des dépendances du projet. Python 3.12.3 et PDM 2.29.4 ont réinstallé le projet depuis le lockfile existant.
- [x] Fixer llama.cpp `b12977` et les bibliothèques d’exécution CUDA 12.8. Vérifier la détection de la RTX 500 Ada avec le pilote NVIDIA 615.71.09.
- [x] Épingler la révision, le fichier GGUF et son SHA‑256 dans le [guide d’installation](../../docs/user_guide.md#installer-le-moteur-de-traduction-locale). Conserver les poids vérifiés dans `.ruslit-work/`.
- [x] Ajouter la [configuration d’exemple](llama-server.env.example) pour le chemin du modèle, l’adresse locale et les réglages du serveur.
- [x] Vérifier `pdm lock --check`, `pdm sync -G dev`, Ruff, mypy et pytest. La CI utilise un fournisseur simulé et s’exécute sans GPU ni téléchargement de poids.

**Jalon atteint** quand l’environnement Python est reproductible depuis le lockfile et que la version documentée de `llama-server` charge les poids vérifiés et traduit une phrase fictive sans accès Internet.

Vérifié le 7 décembre 2026 avec `llama-server --offline`. Hy‑MT3 a traduit la phrase fictive avec un arrêt normal. Pytest a terminé avec 30 tests réussis et le test OCR ignoré faute de Tesseract.

### 2. Mesurer la faisabilité sur la RTX 500 Ada

- [x] Exécuter Hy‑MT3 dans `llama-server` sur `127.0.0.1`, avec le GGUF local, une requête à la fois, un contexte de 2 048 tokens et des réponses limitées à 512 tokens.
- [x] Mesurer le débit et les troncatures sur cinq passages fictifs, avec trois répétitions, sur le moteur et le pilote du premier jalon.
- [x] Rapporter les pics VRAM du processus et du GPU entier ainsi que la mesure au repos. Appliquer le plafond à la VRAM du processus d’inférence.

**Jalon atteint** quand un essai est reproductible sans accès Internet et permet de déterminer si la configuration respecte le plafond. En cas de dépassement, mesurer l’effet d’un contexte plus court ou d’un transfert d’une partie des couches vers le CPU.

Le 7 décembre 2026, les 33 couches ont été chargées sur la RTX 500 Ada. Le pic observé de `llama-server` était de **1 520 Mio**, soit **1 594 Mo**. La carte entière a atteint **2 984 Mio**, contre **1 448 Mio** avant le démarrage. `nvidia-smi` a échantillonné toutes les 100 ms. Avec la version du banc d’essai du commit `d6eb65b`, le débit médian était de **66 tokens générés par seconde** et les quinze réponses se sont terminées normalement. Le passage le plus long comptait 529 tokens en entrée et 457 en sortie.

Pour reproduire le test, démarrer les deux mesures avant de lancer le serveur selon le [guide](../../docs/user_guide.md#installer-le-moteur-de-traduction-locale). Utiliser le PID du serveur pour lire le pic dans la mesure par processus.

```bash
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv -lms 100
nvidia-smi --query-compute-apps=pid,used_gpu_memory --format=csv -lms 100
```

Avec le serveur en fonctionnement, exécuter trois fois la commande en changeant le nom du rapport.

```bash
pdm run python benchmarks/local_translation.py benchmarks/fixtures/ru-fr.json \
  .ruslit-work/local-translation/mesure-1.jsonl
```

### 3. Évaluer la première passe sur un extrait littéraire

- [x] Sélectionner trente passages déjà traduits des chapitres VI à VIII de *L’Heure du Taureau*. Inclure dialogues, narration, deux strophes, un appel de note et une unité de 220 mots.
- [x] Comparer les sorties à la source russe et à la traduction existante. Rejouer douze passages pour tester le format de glossaire conseillé par Tencent et une limite de sortie plus haute.
- [x] Retenir Hy‑MT3 pour la première passe avec relecture éditoriale. Conserver les extraits et résultats dans `.ruslit-work/`.

**Jalon atteint** quand un bilan permet de retenir une configuration de départ ou d’identifier la limite qui empêche son adoption.

Le premier essai a donné 29 arrêts normaux sur 30. Huit réponses recopiaient le glossaire et une réponse pourtant terminée omettait presque tout le paragraphe. Une unité longue a atteint la limite de 512 tokens. Le nouvel essai a placé le glossaire avant la consigne de traduction et relevé la limite à 768 tokens. Les douze réponses se sont terminées normalement, dont la réponse longue à 590 tokens, et la liste de termes et l’omission massive observées au premier essai ne sont pas réapparues. Le pic observé du serveur était de 1 522 Mio dans ce second essai.

Le modèle a conservé plusieurs termes imposés, dont « Grand Anneau », ainsi que les quatre vers de chaque strophe au premier essai. La relecture a relevé des calques, des confusions de sujet et des contresens, notamment la confusion entre films en relief et films stéréophoniques. La première passe doit rester identifiable comme traduction assistée à relire. Le format du glossaire suit la [documentation de Tencent](https://github.com/Tencent-Hunyuan/Hy-MT3#hy-mt3-translation-task-instruction-examples-chinese-english-comparison).

Le [banc d’essai](../../benchmarks/local_translation.py) accepte un corpus JSON local. Chaque entrée comprend un `id`, le texte `russian` et, si nécessaire, un objet `glossary` associant des termes russes à leur traduction française. Utiliser `--max-tokens 768` pour reproduire le réglage retenu.

### 4. Intégrer le fournisseur local

- [x] Brancher llama.cpp sur l’[interface de traduction existante](../../src/ruslit/translation/jobs.py). Reconstituer `Results` et `ProviderMetadata` côté Python.
- [x] Ajouter `translate-local` et `run --local-config`, avec la [configuration de référence](llama-provider.yaml) et le glossaire de l’ouvrage.
- [x] Détecter les sorties vides et tronquées. Éprouver la reprise après une interruption simulée et vérifier le redémarrage en mode CPU sur un texte fictif.
- [x] Tester les correspondances par identifiant, la réutilisation des réponses et la protection des révisions approuvées avec un serveur simulé.

**Jalon atteint** quand la CLI traduit et reprend un lot localement, sans clé API, et que les tests passent.

Le 7 décembre 2026, `translate-local` a traité le prologue d’un texte fictif avec CUDA. Après redémarrage du serveur en mode CPU, `run --local-config` a traité le chapitre restant et généré l’EPUB. Chaque unité a conservé une seule révision. La reprise sur panne est testée avec un fournisseur simulé.

### 5. Valider la chaîne et documenter la recette

- [x] Traduire un extrait continu du chapitre VIII avec `run --local-config`. Vérifier l’intégralité, l’alternance russe–français et la conformité EPUBCheck.
- [x] Mesurer le débit et la VRAM sur cet extrait. Documenter dans le [guide utilisateur](../../docs/user_guide.md) l’installation, le préchargement des poids et l’exécution hors ligne.
- [x] Reporter les exigences vérifiées dans la [matrice de traçabilité](../../docs/requirements_traceability.md) et lancer Ruff, mypy et pytest.

**Jalon atteint** quand la recette permet de reproduire un export local et indique les réglages et limites observés.

La recette du 7 décembre 2026 a traduit **34 unités**, soit 1 170 mots russes, sur une configuration à 2 048 tokens de contexte et 768 tokens au maximum par réponse. Le pic observé de `llama-server` était de **1 520 Mio** et le débit médian de **65,8 tokens générés par seconde**. Les 34 générations se sont terminées normalement.

L’EPUB alterne les deux langues pour les 34 unités. EPUBCheck 5.3.0 a terminé sans erreur ni avertissement. Une nouvelle exécution de `translate-local` a trouvé zéro unité à traiter. L’extrait, les traductions, les mesures et l’EPUB sont conservés dans `.ruslit-work/local-translation/`.

Les contrôles Python ont donné 36 tests réussis et un test OCR ignoré faute de Tesseract. Les exigences `FR-LOC-001` à `FR-LOC-012` et leurs vérifications figurent dans la [matrice de traçabilité](../../docs/requirements_traceability.md).

### 6. Versionner le corpus bilingue et préparer l’évaluation

L’édition locale du prologue au chapitre VIII, exportée dans `.ruslit-work/efremov/lot-010/`, contient **1 808 paires russe–français** et **67 216 mots russes**, sur les pages 11 à 261 du PDF source. Les paires ont été vérifiées par identifiant et par contenu contre `.ruslit-work/efremov/book.json`. Les traductions de référence sont toutes au stade de première passe. Utiliser les unités canoniques de `book.json` pour les mesures et l’EPUB pour la relecture dans le contexte du roman.

- [ ] Figer une première version du corpus dans `.ruslit-work/dataset/efremov/v1/`. Conserver les paires russe–français, leurs identifiants canoniques, leur ordre et la provenance des révisions. Rattacher l’instantané à l’EPUB de `lot-010` par son empreinte.
- [ ] Versionner dans `dataset/efremov/v1/manifest.json` le périmètre, la provenance, les effectifs, le statut de la traduction de référence et les empreintes SHA‑256 des fichiers. Les textes littéraires et l’EPUB restent dans l’espace local ignoré par Git. Une modification des textes, de la segmentation ou de la sélection d’évaluation donnera lieu à une nouvelle version.
- [ ] Fixer un jeu de mise au point et un jeu d’évaluation réservé de 200 à 300 unités. Répartir les extraits par chapitre, type et longueur. Inclure dialogues, narration, notes, strophes et passages riches en termes du glossaire. Placer les passages déjà utilisés pour régler le moteur et leurs voisins dans le jeu de mise au point.
- [ ] Définir la grille de relecture et les critères de choix avant les essais. Relever en priorité les contresens, omissions et ajouts majeurs, puis la terminologie, le français et le style. Fixer la version et la signature de SacreBLEU pour les mesures chrF. [Typologie MQM](https://www.themqm.org/mqm-pillars/typology/) · [Documentation de SacreBLEU](https://github.com/mjpost/sacrebleu#using-sacrebleu-from-python)

**Jalon atteint** quand le manifeste permet de vérifier les empreintes de l’instantané local et de retrouver les deux jeux à l’identique, avec des critères de comparaison documentés.

### 7. Ajuster Hy‑MT3 et comparer les résultats à la référence

- [ ] Mesurer la configuration actuelle de Hy‑MT3 sur le jeu de mise au point. Garder le même corpus et changer un réglage à la fois pour identifier l’origine des gains et des régressions.
- [ ] Tester d’abord l’ajout d’un paragraphe voisin comme contexte pour les locuteurs et les pronoms. Tester ensuite la consigne littéraire, le format du glossaire et la prise en compte des formes fléchies. Observer aussi le maintien des dialogues, des vers et des appels de note.
- [ ] Comparer la température actuelle de `0.7` à une valeur plus basse avec les autres paramètres de décodage fixés. Ajuster le contexte ou la limite de sortie si les passages longs se tronquent. Comparer ensuite `Q4_K_M` à `Q8_0` si la précision reste insuffisante et mesurer le pic de VRAM dans l’enveloppe de 2 500 Mo pour le processus.
- [ ] Comparer la meilleure configuration issue de la mise au point à la configuration de départ sur le jeu réservé. Mesurer le taux d’unités avec une erreur majeure sur le sous-ensemble relu, les erreurs par catégorie et par 1 000 mots russes, chrF, la couverture et les troncatures. Rapporter les effectifs, le débit et le pic de VRAM, puis étendre les contrôles automatiques à toutes les paires du corpus.

**Jalon atteint** quand un rapport reproductible associe chaque mesure à la version du corpus et aux réglages de Hy‑MT3, et permet de décider quelle configuration utiliser pour la suite du roman ou quels écarts de qualité restent à résoudre.
