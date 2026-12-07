# Corpus de référence pour l’évaluation

La version [`efremov/v1`](efremov/v1/manifest.json) couvre les 1 808 paires du prologue au chapitre VIII de *L’Heure du Taureau*. Les références françaises proviennent de la première passe réalisée dans le projet. Le manifeste enregistre les empreintes des fichiers et les paramètres de sélection. Les textes, le glossaire et les révisions sont dans `.ruslit-work/dataset/efremov/v1/corpus.json`. Les listes d’identifiants se trouvent dans `splits.json` au même emplacement.

## Vérifier ou reconstruire

Depuis la racine du dépôt, vérifier l’instantané local.

```bash
pdm run python -m ruslit.translation.reference_dataset verify \
  --workspace .ruslit-work/dataset/efremov/v1 \
  --manifest dataset/efremov/v1/manifest.json
```

Avec le livre canonique, les règles éditoriales et l’EPUB de l’édition de référence disponibles localement, reconstruire l’instantané. Le manifeste donne la graine, les identifiants déjà vus et la taille du jeu réservé.

```bash
mkdir -p .ruslit-work/dataset/efremov
jq '.previously_seen' dataset/efremov/v1/manifest.json > .ruslit-work/dataset/efremov/seen-v1.json
pdm run python -m ruslit.translation.reference_dataset freeze \
  --book .ruslit-work/efremov/book.json \
  --epub .ruslit-work/efremov/lot-010/hour-of-the-bull-prologue-chapitres-I-VIII.epub \
  --rules .ruslit-work/efremov/editorial-rules.yaml \
  --seen .ruslit-work/dataset/efremov/seen-v1.json \
  --workspace .ruslit-work/dataset/efremov/v1 \
  --manifest dataset/efremov/v1/manifest.json \
  --version v1 --size 240 --seed 42
```

Le gel vérifie l’ordre, les identifiants et les deux textes des unités dans l’EPUB. Si un fichier existant diffère du contenu reconstruit, créer une nouvelle version. Conserver les fichiers littéraires et les résultats sous `.ruslit-work/`.

## Protocole d’évaluation

Le jeu de mise au point contient **120 unités**, dont les 62 unités distinctes déjà utilisées dans le pilote ou la recette EPUB et leurs voisines immédiates. Le jeu réservé contient **240 unités** sur les neuf parties de l’édition. La sélection couvre le type de passage, la longueur et la présence de termes du glossaire. Une unité du jeu de mise au point est séparée des unités du jeu réservé par au moins une unité intermédiaire dans le même chapitre.

Comparer les réglages sur les mêmes identifiants. Pour la relecture, tirer à l’avance un sous-ensemble réparti par chapitre, type et longueur. Présenter les variantes dans un ordre aléatoire et lire le russe avec ses paragraphes voisins. Consulter ensuite la référence française pour repérer les divergences et signaler les corrections qui lui seraient propres. [Typologie MQM](https://www.themqm.org/mqm-pillars/typology/)

| Mesure | Règle de lecture |
| --- | --- |
| **Fidélité** | Compter les unités relues comportant au moins un contresens, un ajout ou une omission majeure. Une erreur est majeure quand elle change le sens du passage, l’attribution d’une action ou d’une réplique, ou la compréhension de la scène. Publier le nombre d’unités relues et les erreurs par catégorie pour 1 000 mots russes. |
| **Terminologie et français** | Relever les écarts aux termes prescrits, les problèmes de registre et de français, ainsi que les changements de structure dans les dialogues, les vers et les appels de note. |
| **Proximité à la référence** | Calculer chrF2 au niveau du corpus sur les sorties complètes communes aux variantes. Rapporter séparément leur couverture sur le jeu entier, les sorties vides et les troncatures. |
| **Exécution** | Rapporter le débit et le pic observé du processus sur la RTX. Conserver la cible de 2 500 Mo. |

Privilégier la configuration qui réduit les erreurs majeures avec une couverture au moins équivalente et respecte le plafond de VRAM. Examiner la terminologie, le français et chrF2 si les résultats de fidélité sont proches.

SacreBLEU 2.6.0 est épinglé dans le groupe PDM `benchmark`. Préparer une ligne par unité dans le même ordre pour les hypothèses et la référence, avec les retours à la ligne internes normalisés en espaces. Vérifier la structure sur les textes originaux avant cette normalisation. La signature attendue est `nrefs:1|case:mixed|eff:yes|nc:6|nw:0|space:no|version:2.6.0`. [Documentation de SacreBLEU](https://github.com/mjpost/sacrebleu#using-sacrebleu-from-python)

```bash
pdm sync -G benchmark
pdm run sacrebleu reference.txt -i hypotheses.txt -m chrf
```
