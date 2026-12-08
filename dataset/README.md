# Corpus de référence pour l’évaluation

La version [`efremov/v1`](efremov/v1/manifest.json) couvre les 1 808 paires du prologue au chapitre VIII de *L’Heure du Taureau*. Les références françaises proviennent de la première passe réalisée dans le projet. Le manifeste enregistre les empreintes des fichiers et les paramètres de sélection. Les textes, le glossaire et les révisions sont dans `.babel-quill-work/dataset/efremov/v1/corpus.json`. Les listes d’identifiants se trouvent dans `splits.json` au même emplacement.

## Vérifier ou reconstruire

Depuis la racine du dépôt, vérifier l’instantané local.

```bash
pdm run python -m babel_quill.translation.reference_dataset verify \
  --workspace .babel-quill-work/dataset/efremov/v1 \
  --manifest dataset/efremov/v1/manifest.json
```

Avec le livre canonique, les règles éditoriales et l’EPUB de l’édition de référence disponibles localement, reconstruire l’instantané. Le manifeste donne la graine, les identifiants déjà vus et la taille du jeu réservé.

```bash
mkdir -p .babel-quill-work/dataset/efremov
jq '.previously_seen' dataset/efremov/v1/manifest.json > .babel-quill-work/dataset/efremov/seen-v1.json
pdm run python -m babel_quill.translation.reference_dataset freeze \
  --book .babel-quill-work/efremov/book.json \
  --epub .babel-quill-work/efremov/lot-010/hour-of-the-bull-prologue-chapitres-I-VIII.epub \
  --rules .babel-quill-work/efremov/editorial-rules.yaml \
  --seen .babel-quill-work/dataset/efremov/seen-v1.json \
  --workspace .babel-quill-work/dataset/efremov/v1 \
  --manifest dataset/efremov/v1/manifest.json \
  --version v1 --size 240 --seed 42
```

Le gel vérifie l’ordre, les identifiants et les deux textes des unités dans l’EPUB. Si un fichier existant diffère du contenu reconstruit, créer une nouvelle version. Conserver les fichiers littéraires et les résultats sous `.babel-quill-work/`.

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

### Comparer deux réglages de Hy‑MT3

Démarrer `llama-server` avec la [configuration de référence](../docs/user_guide.md#installer-le-moteur-de-traduction-locale). Générer les entrées avec le manifeste et conserver les résultats sous `.babel-quill-work/`. Le fichier d’entrée contient le russe, les termes du glossaire et le paragraphe précédent disponible dans le chapitre.

```bash
babel_quill_eval=.babel-quill-work/local-translation/jalon-7
babel_quill_dataset=.babel-quill-work/dataset/efremov/v1
babel_quill_manifest=dataset/efremov/v1/manifest.json
pdm run python -m babel_quill.translation.evaluation prepare \
  --workspace "$babel_quill_dataset" --manifest "$babel_quill_manifest" --split tuning \
  --out "$babel_quill_eval/tuning-v1.json"
pdm run python benchmarks/local_translation.py \
  "$babel_quill_eval/tuning-v1.json" "$babel_quill_eval/baseline.jsonl" --max-tokens 768
pdm run python benchmarks/local_translation.py \
  "$babel_quill_eval/tuning-v1.json" "$babel_quill_eval/previous.jsonl" --max-tokens 768 --profile previous
pdm run python -m babel_quill.translation.evaluation compare \
  --workspace "$babel_quill_dataset" --manifest "$babel_quill_manifest" --split tuning \
  "$babel_quill_eval/baseline.jsonl" "$babel_quill_eval/previous.jsonl"
```

Le profil `previous` ajoute uniquement un paragraphe de contexte délimité. Les profils `literary` et `low-temperature` servent à isoler une consigne de style et une température de 0,2. Pour reprendre un essai interrompu, relancer la même commande avec `--resume` sur le même serveur et avec les mêmes poids. Le banc d’essai vérifie l’empreinte des requêtes déjà enregistrées.

Le rapport signale les sorties qui ressemblent davantage à la référence du paragraphe précédent qu’à celle du passage demandé. Relire le russe et la sortie pour confirmer ces cas.

Pour tester les formes fléchies et les sigles, ajouter `--glossary-aliases chemin.json` à `prepare`. Le fichier local associe chaque forme russe à la traduction française attendue. Une forme est ajoutée si elle figure dans le passage et si sa traduction n’est pas déjà demandée. Utiliser le même fichier avec `compare` pour compter ces formes dans les deux rapports.

Une fois le profil fixé, utiliser `--split evaluation` pour la validation sur le jeu réservé. Quand les deux profils produisent exactement la même requête pour une unité, le rapport comparatif peut réutiliser cette réponse. Conserver les requêtes des deux profils, les rapports bruts et le nombre de réponses réutilisées.

Utiliser `--split all` pour mesurer la couverture sur l’intégralité du corpus. Pour exécuter plusieurs requêtes simultanément, aligner `--concurrency` sur le nombre de créneaux serveur et vérifier la fenêtre par créneau. Des générations ont changé lorsque plusieurs créneaux ont été utilisés. Comparer les variantes avec les mêmes conditions d’exécution.
