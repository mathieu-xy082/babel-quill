# Traduction locale russe–français

Bilan de `feat/local-translation`, livrée en v0.2.0. Cette branche documente les essais de première passe russe–français. [Utiliser la traduction locale aujourd’hui](../../docs/user_guide.md#première-passe-avec-hymt3)

L’objectif est de produire une première traduction littéraire du russe vers le français entièrement hors ligne après installation du moteur et téléchargement des poids. Le premier essai associe Hy‑MT3‑1.8B en GGUF `Q4_K_M` à llama.cpp avec CUDA, sur la RTX 500 Ada. Le plafond visé est de **2 500 Mo de VRAM**.

## Jalons

### 1. Mettre à jour les dépendances et préparer la configuration

La recette d’origine utilise **llama.cpp avec CUDA** pour l’inférence et le **fichier GGUF Hy‑MT3‑1.8B `Q4_K_M`** pour la traduction. PDM gère l’environnement Python.

- [x] Vérifier les versions de Python, PDM et des dépendances du projet. Python 3.12.3 et PDM 2.29.4 ont réinstallé le projet depuis le lockfile existant.
- [x] Fixer llama.cpp `b12977` et les bibliothèques d’exécution CUDA 12.8. Vérifier la détection de la RTX 500 Ada avec le pilote NVIDIA 615.71.09.
- [x] Épingler la révision, le fichier GGUF et son SHA‑256 dans le [guide d’installation](../../docs/user_guide.md#installer-le-moteur-de-traduction-locale). Conserver les poids vérifiés dans `.babel-quill-work/`.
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
  .babel-quill-work/local-translation/mesure-1.jsonl
```

### 3. Évaluer la première passe sur un extrait littéraire

- [x] Sélectionner trente passages déjà traduits des chapitres VI à VIII de *L’Heure du Taureau*. Inclure dialogues, narration, deux strophes, un appel de note et une unité de 220 mots.
- [x] Comparer les sorties à la source russe et à la traduction existante. Rejouer douze passages pour tester le format de glossaire conseillé par Tencent et une limite de sortie plus haute.
- [x] Retenir Hy‑MT3 pour la première passe avec relecture éditoriale. Conserver les extraits et résultats dans `.babel-quill-work/`.

**Jalon atteint** quand un bilan permet de retenir une configuration de départ ou d’identifier la limite qui empêche son adoption.

Le premier essai a donné 29 arrêts normaux sur 30. Huit réponses recopiaient le glossaire et une réponse pourtant terminée omettait presque tout le paragraphe. Une unité longue a atteint la limite de 512 tokens. Le nouvel essai a placé le glossaire avant la consigne de traduction et relevé la limite à 768 tokens. Les douze réponses se sont terminées normalement, dont la réponse longue à 590 tokens, et la liste de termes et l’omission massive observées au premier essai ne sont pas réapparues. Le pic observé du serveur était de 1 522 Mio dans ce second essai.

Le modèle a conservé plusieurs termes imposés, dont « Grand Anneau », ainsi que les quatre vers de chaque strophe au premier essai. La relecture a relevé des calques, des confusions de sujet et des contresens, notamment la confusion entre films en relief et films stéréophoniques. La première passe doit rester identifiable comme traduction assistée à relire. Le format du glossaire suit la [documentation de Tencent](https://github.com/Tencent-Hunyuan/Hy-MT3#hy-mt3-translation-task-instruction-examples-chinese-english-comparison).

Le [banc d’essai](../../benchmarks/local_translation.py) accepte un corpus JSON local. Chaque entrée comprend un `id`, le texte `russian` et, si nécessaire, un objet `glossary` associant des termes russes à leur traduction française. Utiliser `--max-tokens 768` pour reproduire le réglage retenu.

### 4. Intégrer le fournisseur local

- [x] Brancher llama.cpp sur l’[interface de traduction existante](../../src/babel_quill/translation/jobs.py). Reconstituer `Results` et `ProviderMetadata` côté Python.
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

L’EPUB alterne les deux langues pour les 34 unités. EPUBCheck 5.3.0 a terminé sans erreur ni avertissement. Une nouvelle exécution de `translate-local` a trouvé zéro unité à traiter. L’extrait, les traductions, les mesures et l’EPUB sont conservés dans `.babel-quill-work/local-translation/`.

Les contrôles Python ont donné 36 tests réussis et un test OCR ignoré faute de Tesseract. Les exigences `FR-LOC-001` à `FR-LOC-012` et leurs vérifications figurent dans la [matrice de traçabilité](../../docs/requirements_traceability.md).

### 6. Versionner le corpus bilingue et préparer l’évaluation

L’édition locale du prologue au chapitre VIII, exportée dans `.babel-quill-work/efremov/lot-010/`, contient **1 808 paires russe–français** et **67 216 mots russes**, sur les pages 11 à 261 du PDF source. Les paires ont été vérifiées par identifiant et par contenu contre `.babel-quill-work/efremov/book.json`. Les traductions de référence sont toutes au stade de première passe. Utiliser les unités canoniques de `book.json` pour les mesures et l’EPUB pour la relecture dans le contexte du roman.

- [x] Figer le corpus dans `.babel-quill-work/dataset/efremov/v1/`. L’instantané conserve les paires, leur identifiant, leur ordre et leur révision de référence. L’empreinte de l’EPUB permet de retrouver l’édition de `lot-010`.
- [x] Versionner le périmètre, les effectifs, la provenance et les empreintes SHA‑256 dans le [manifeste](../../dataset/efremov/v1/manifest.json). Les textes et l’EPUB restent dans l’espace local ignoré par Git. Une modification du corpus ou de la sélection donnera lieu à une nouvelle version.
- [x] Fixer 120 unités de mise au point et 240 unités réservées. Les 62 unités déjà vues et leurs voisines immédiates figurent dans la mise au point.
- [x] Documenter la grille, les critères de choix et la signature de SacreBLEU 2.6.0 dans le [protocole d’évaluation](../../dataset/README.md#protocole-dévaluation).

**Jalon atteint** quand le manifeste permet de vérifier les empreintes de l’instantané local et de retrouver les deux jeux à l’identique, avec des critères de comparaison documentés.

### 7. Ajuster Hy‑MT3 et comparer les résultats à la référence

Les défauts observés et leurs remèdes sont suivis dans le [registre des problèmes de traduction](translation_issues.md).

- [x] Mesurer la configuration actuelle de Hy‑MT3 sur les 120 unités de mise au point de `efremov/v1`. Reproduire les entrées et les mesures avec le [banc d’essai](../../dataset/README.md).
- [x] Comparer l’ajout du paragraphe précédent aux mêmes 120 unités. Vérifier les cas où le modèle semble traduire le contexte à la place du passage demandé.
- [x] Comparer une consigne littéraire et une température de 0,2 sur 30 unités, avec les autres réglages fixés.
- [x] Tester les formes fléchies et les sigles sur les 12 unités dont la requête change et mesurer leur effet sur le jeu de mise au point.
- [x] Rejouer les deux passages tronqués en ajustant la fenêtre de contexte et la limite de sortie. Vérifier leurs dernières phrases.
- [x] Comparer `Q4_K_M` à `Q8_0` et mesurer le pic de VRAM dans l’enveloppe de 2 500 Mo pour le processus.
- [x] Comparer le glossaire enrichi à la configuration de départ sur les 240 unités réservées. Rapporter la relecture bilingue, chrF2, la couverture, les troncatures, le débit et le pic de VRAM.
- [x] Étendre les contrôles automatiques aux 1 808 paires du corpus.

**Jalon atteint** quand un rapport reproductible associe chaque mesure à la version du corpus et aux réglages de Hy‑MT3, et permet de décider quelle configuration utiliser pour la suite du roman ou quels écarts de qualité restent à résoudre.

#### Comparaison du contexte sur le jeu de mise au point

Essais du 7 décembre 2026 sur Hy‑MT3 `Q4_K_M`, llama.cpp `b12977` et la RTX 500 Ada. Les deux profils utilisent un contexte de 2 048 tokens, une sortie maximale de 768 tokens et une température de 0,7.

| Mesure | Réglage initial | Paragraphe précédent |
| --- | ---: | ---: |
| Sorties complètes au sens du serveur | 120/120 | 120/120 |
| chrF2 sur les 120 unités communes | 58,98 | 58,85 |
| Termes demandés retrouvés par correspondance littérale | 91/94 | 91/94 |
| Unités avec une erreur majeure sur la relecture bilingue | 1/18 | 2/18 |
| Erreurs majeures par 1 000 mots russes relus | 2,0 | 4,0 |
| Tokens d’entrée cumulés | 22 625 | 44 130 |
| Débit médian en tokens générés par seconde | 65,2 | 63,8 |
| Pic de VRAM du processus en Mio | 1 522 | 1 522 |

La relecture exploratoire par l’assistant a comparé 18 paires de sorties sans afficher le nom des variantes. Une inversion de sens est commune aux deux profils. Le profil avec contexte a en plus remplacé un passage par la traduction du paragraphe précédent, malgré un arrêt normal du serveur. Le réglage initial reste la référence. Le jeu de mise au point est surtout composé des chapitres VI à VIII et le jeu réservé est réparti sur les neuf parties de l’édition. Les sorties et annotations restent dans `.babel-quill-work/local-translation/jalon-7/`.

#### Consigne de style et température

Sur un sous-ensemble commun de 30 unités de mise au point, tous les profils ont livré 30 sorties complètes. La consigne littéraire et la baisse de température conservent chacune 29 des 31 correspondances de glossaire, comme le réglage initial.

| Profil | chrF2 sur 30 unités |
| --- | ---: |
| Réglage initial | 60,87 |
| Paragraphe précédent | 59,86 |
| Consigne de style littéraire | 60,63 |
| Température de 0,2 | 60,61 |

Un passage narratif gagne en chrF2 avec la consigne littéraire alors que la traduction inverse l’effet du narcotique et l’intention du mouvement de l’animal. La relecture de ce passage confirme que la proximité textuelle peut progresser en présence d’un contresens.

#### Formes fléchies et sigles

L’essai ajoute à la requête les formes russes présentes dans le passage lorsque le glossaire de départ ne demande pas déjà leur équivalent français. Les 12 requêtes modifiées ont toutes livré une sortie complète.

| Mesure | Réglage initial | Glossaire enrichi |
| --- | ---: | ---: |
| Occurrences attendues grâce aux formes ajoutées | 2/13 | 12/13 |
| chrF2 sur les 12 passages concernés | 59,74 | 60,99 |
| chrF2 sur les 120 unités de mise au point | 58,98 | 59,23 |

La mesure sur 120 unités intègre les 12 nouvelles générations et les 108 réponses dont la requête est identique. Ce réglage conserve le décodage initial et a été fixé avant l’essai sur le jeu réservé. Le glossaire local est dans `glossary-aliases.json` et les scores dans `comparison-glossary-120.json`, sous `.babel-quill-work/local-translation/jalon-7/`. L’empreinte SHA‑256 du fichier de formes est `e0a959663d71bd41720d257856d3f3ca2ecd6e4d33300d67aa2b9de03ba90f58`.

#### Validation sur le jeu réservé

L’essai réutilise les 216 réponses dont la requête est identique et rejoue les 24 requêtes modifiées, sur le même serveur avec les mêmes poids et paramètres de décodage. La relecture bilingue par l’assistant couvre ces 24 paires et neuf unités dont la requête est identique, sélectionnées avant de lire les sorties, avec un contrôle par partie de l’édition. Une paire relue est tronquée des deux côtés. Les résultats de fidélité portent sur les 32 unités complètes relues, soit 2 926 mots russes.

| Mesure | Réglage initial | Glossaire enrichi |
| --- | ---: | ---: |
| Sorties complètes sur le jeu réservé | 238/240 | 238/240 |
| Troncatures | 2 | 2 |
| chrF2 sur les 238 sorties complètes communes | 59,31 | 59,21 |
| chrF2 sur les 23 paires complètes dont la requête change | 61,67 | 61,14 |
| Occurrences attendues grâce aux formes ajoutées | 8/26 | 26/26 |
| Unités avec une erreur majeure sur la relecture bilingue | 13/32 | 13/32 |
| Erreurs majeures d’exactitude relevées | 18 | 16 |
| Omissions majeures relevées | 2 | 2 |
| Erreurs majeures par 1 000 mots russes relus | 6,84 | 6,15 |
| Débit médian en tokens générés par seconde sur les 23 paires complètes rejouées | 65,1 | 73,1 |

Le pic de VRAM observé pour les deux profils dans la même exécution est de 1 520 Mio. Chaque profil conserve un signe d’ouverture de réplique sur 107 des 108 dialogues et le nombre de lignes sur les trois unités en vers. Les trois notes ont une traduction complète. Le jeu réservé ne contient aucun appel de note balisé.

Le glossaire enrichi est retenu pour harmoniser les termes. Sur ce sous-ensemble relu, le nombre d’unités avec une erreur majeure reste identique et les contresens sur les quantités, les gestes ou les relations entre personnages exigent une relecture. Le chiffre de 13 sur 32 décrit un échantillon ciblé et ne mesure pas le taux d’erreur sur l’édition. Les deux troncatures atteignent le plafond de 768 tokens sur des sources de 271 et 354 mots russes.

Les rapports et le dépouillement sont dans `evaluation-PxK9sD/comparison.json` et `evaluation-PxK9sD/review-summary.json`, sous `.babel-quill-work/local-translation/jalon-7/`.

#### Reprise des passages tronqués

Avec le même Q4, le glossaire enrichi, une fenêtre de 3 072 tokens et une limite de sortie de 1 200, les deux passages ont terminé normalement. Celui de 354 mots a demandé 914 tokens de sortie et celui de 271 mots en a demandé 794. Le pic observé du serveur était de 1 584 Mio. La relecture confirme la présence des dernières phrases dans les deux sorties. Elle relève aussi un point de sortie devenu point d’entrée et le remplacement d’un sigle de machines par un nom de population. La couverture du jeu réservé dans l’essai d’origine reste celle rapportée ci-dessus. La relance et ses mesures sont dans `recovery-yNOqdo/` sous `.babel-quill-work/local-translation/jalon-7/`.

#### Contrôle automatique des 1 808 paires

Le corpus complet `efremov/v1` a été traité avec Q4, le glossaire enrichi, 1 200 tokens de sortie et trois créneaux de 3 072 tokens. Pour reproduire cette exécution, préparer les entrées avec `--split all --glossary-aliases`, lancer le serveur hors ligne avec `LLAMA_ARG_CTX_SIZE=9216`, `LLAMA_ARG_N_PARALLEL=3` et `--cache-ram 0`, puis utiliser `--max-tokens 1200 --concurrency 3` dans le banc d’essai.

| Mesure | Corpus complet |
| --- | ---: |
| Sorties complètes | 1 808/1 808 |
| Troncatures, sorties vides et erreurs HTTP | 0 |
| chrF2 | 58,25 |
| Correspondances littérales au glossaire | 1 490/1 523 |
| Dialogues avec signe d’ouverture conservé | 1 039/1 039 |
| Unités en vers avec nombre de lignes conservé | 5/5 |
| Notes avec traduction complète | 3/3 |
| Pic de VRAM du processus en Mio | 1 970 |

L’exécution a duré environ 22 minutes. Lors du pilote de 30 passages, seules 11 sorties étaient identiques caractère pour caractère à celles du réglage initial en séquentiel. Le score du corpus complet décrit ce profil et inclut les deux jeux déjà analysés. La comparaison de quantification utilise un seul créneau. Le rapport du corpus complet, ventilé par partie, est dans `full-G14k0t/comparison.json` sous `.babel-quill-work/local-translation/jalon-7/`.

#### Comparaison de Q4 et Q8

L’essai compare les mêmes 120 unités de mise au point avec llama.cpp `b12977`, un créneau de 2 048 tokens, une sortie maximale de 768 tokens et le glossaire initial. Pour reproduire Q8, charger les poids Tencent `Hy-MT3-1.8B-Q8_0.gguf` sous l’alias `hy-mt3-1.8b-q8-0`, puis utiliser cet alias avec `--model` dans le banc d’essai. L’empreinte SHA‑256 vérifiée est `03e246991a57d31fe01ac203331e032eabd327ffd0098e570411b811f6119af8`. [Manifeste Tencent à la révision utilisée](https://huggingface.co/api/models/tencent/Hy-MT3-1.8B-GGUF/tree/02969629feae5b30a9c084179517a5de188f8862)

| Mesure | Q4_K_M | Q8_0 |
| --- | ---: | ---: |
| Sorties complètes | 120/120 | 120/120 |
| chrF2 sur les 120 unités communes | 58,98 | 58,89 |
| Correspondances littérales au glossaire | 91/94 | 92/94 |
| Unités avec une erreur majeure sur la relecture bilingue | 1/18 | 2/18 |
| Débit médian en tokens générés par seconde | 65,2 | 45,6 |
| Pic de VRAM du processus en Mio | 1 522 | 2 056 |

L’écart Q8 moins Q4 vaut −0,09 point de chrF2. L’intervalle exploratoire à 95 %, calculé sur 2 000 rééchantillonnages appariés des unités avec la graine 42, va de −0,65 à +0,46. Sur les 18 passages relus avec les étiquettes des variantes masquées, les deux profils inversent une comparaison. Q8 remplace en plus le nom de l’interlocuteur par celui de la personne qui parle. Les mesures et la relecture sont dans `quantization-Unn0H4/` sous `.babel-quill-work/local-translation/jalon-7/`.

Sur cinq passages du jeu réservé choisis pour leurs erreurs connues, Q8 rétablit notamment la distinction entre la planète filmée et la Terre préhistorique et restitue les champs cultivés. Le point de sortie reste traduit par un point d’entrée et un vingtième de la population reste rendu par 20 %. Ces observations ciblées figurent dans `diagnostic-review.json` et les cinq passages sont exclus des mesures du tableau.

Le profil retenu pour la première passe avec relecture est Q4 avec le glossaire enrichi. La fenêtre de 3 072 tokens et la sortie maximale de 1 200 ont couvert toutes les unités lors du contrôle complet. Les erreurs qui changent le sens restent suivies dans le [registre des problèmes de traduction](translation_issues.md).
