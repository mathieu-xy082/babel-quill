# Guide utilisateur

## Installer et préparer un ouvrage

Exécuter `pdm sync -G dev` dans le dépôt. Pour l’OCR, installer les paquets Ubuntu `tesseract-ocr` et `tesseract-ocr-rus`. Pour l’export complet, installer Java et [EPUBCheck](https://github.com/w3c/epubcheck/releases/tag/v5.3.0). La commande `epubcheck` doit être dans le PATH et accepter un chemin EPUB comme argument. Une distribution JAR peut être appelée par un script exécutable avec `exec java -jar /chemin/epubcheck.jar "$@"`.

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
    category: 'concept'
    variants: []
summary: 'Résumé éditorial fourni par le lecteur.'
characters: []
places: []
style: 'Conserver le registre littéraire et le rythme des dialogues.'
```

Utiliser `continue_from` pour indiquer qu’un bloc poursuit un paragraphe d’une page précédente, même si une note s’intercale. La fusion conserve la note et les deux localisations. `keep_together` permet de conserver un tiret incident à l’intérieur du même bloc. Pour une césure de fin de page, fournir la forme corrigée dans `dehyphenations` si le trait d’union est artificiel.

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

Pour préparer un appel OpenAI, estimer d’abord le volume sur un chapitre. Utiliser un modèle compatible avec le mode JSON de [Chat Completions](https://developers.openai.com/api/reference/python/resources/chat/subresources/completions/methods/create). La commande ne demande jamais de clé en mode estimation.

```bash
pdm run ruslit translate --stage faithful --chapter CHAPITRE --dry-run
pdm run ruslit translate --stage faithful --chapter CHAPITRE \
  --model "$RUSLIT_OPENAI_MODEL" --allow-network --max-requests 4 --total-tokens 25000
```

Exporter `OPENAI_API_KEY` dans le shell avant la deuxième commande. Les données des lots et leur contexte seront envoyés à l’API. Les bornes de requêtes et de tokens s’appliquent à chaque invocation, tentatives comprises. Ajouter `--input-per-million` et `--output-per-million` avec les tarifs en USD, puis `--budget` pour appliquer un plafond estimatif en USD. Le calcul utilise un majorant pratique fondé sur la taille UTF-8 du message et réserve toute la sortie configurée. Il ne représente ni le comptage exact du fournisseur ni une garantie de facturation.

## Générer l’EPUB

```bash
pdm run ruslit validate
pdm run ruslit export
pdm run ruslit export --preview --chapter CHAPITRE
```

La commande `run SOURCE METADATA` enchaîne les étapes et réemploie les traductions déjà enregistrées. Avec `--model MODELE --allow-network`, elle exécute aussi la première passe avec des limites par invocation. Le mode strict exige que tous les lots nécessaires soient achevés. `run … --preview --synthetic` fait fonctionner la chaîne hors ligne avec des résultats de test explicitement signalés. L’export accepte une couverture PNG ou JPEG locale via `--cover`. La page de titre reste typographique par défaut.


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
