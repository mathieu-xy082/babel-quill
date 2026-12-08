# ruslit-bilingual

Transformez un PDF ou un texte russe en EPUB bilingue russe–français. Sur votre liseuse, chaque passage russe est suivi de sa traduction française sur fond bleu pâle. Vous pouvez lire le texte original, vérifier un mot ou une tournure en français, puis reprendre la lecture au même endroit.

> У старого маяка Анна открыла книгу.\
> *Près du vieux phare, Anna a ouvert un livre.*
>
> Она показала брату рисунок, сделанный карандашом.\
> *Elle a montré à son frère un dessin au crayon.*

## Créer votre premier EPUB

Depuis la racine du dépôt, sur Linux avec Python 3.12 ou plus récent et PDM, lancez ces deux commandes.

```bash
pdm sync --prod
pdm run python examples/demo.py
```

Ouvrez l’un des EPUB indiqués par la commande dans votre application de lecture. Le dossier `.ruslit-work/demo-…/` contient deux éditions du même court récit fictif.

- `le-vieux-phare-segments-preview.epub` alterne de courts passages russes et français.
- `le-vieux-phare-segments-cases-preview.epub` ajoute cinq couleurs grammaticales sur les mots russes annotés, avec une légende au début. Le nominatif garde la couleur de lecture.

La traduction de la démo est fournie. Après l’installation Python, cet aperçu se génère hors ligne, sans compte, clé API, GPU ni téléchargement de modèle. [Code et texte de la démo](examples/demo.py)

## Traduire votre propre texte

1. Préparez un PDF ou un TXT russe en UTF-8. Reprenez le [modèle de métadonnées](books/efremov/hour-of-the-bull/metadata.yaml) et renseignez l’identifiant, les titres et l’auteur de votre ouvrage. Pour un PDF scanné, ajoutez `--ocr` après avoir installé Tesseract et les données de langue russe. [Préparation d’un ouvrage](docs/user_guide.md#installer-et-préparer-un-ouvrage)
2. Installez `llama-server` et les poids GGUF de Hy‑MT3. Le profil automatique privilégie le 7B quand la mémoire disponible le permet et peut utiliser le 1.8B en repli. Il peut répartir le modèle entre le CPU et un GPU NVIDIA ou travailler sur CPU. [Installation du moteur](docs/user_guide.md#installer-le-moteur-de-traduction-locale) · [Sélection automatique](docs/user_guide.md#choix-automatique-du-modèle-local)
3. Lancez la traduction et la création de l’aperçu en remplaçant les chemins vers le texte et les métadonnées.

   ```bash
   pdm run ruslit --workspace .ruslit-work/mon-livre run mon-livre.txt metadata.yaml --preview \
     --local-config roadmap/local-translation-model-selection/llama-auto.yaml
   ```

Relancez la même commande dans le même espace de travail pour reprendre les unités en attente. Hy‑MT3 utilise le glossaire de l’ouvrage s’il est fourni. Le rapport `local-alerts.json` signale certains écarts à relire, notamment sur les nombres et les termes du glossaire. Le profil de relecture d’exemple permet d’appliquer des retouches déterministes en option. [Glossaire et relecture](docs/user_guide.md#glossaire-et-relectures-locales)

Vous pouvez aussi importer une traduction existante sous forme de réponses JSON aux tâches exportées, ou utiliser l’adaptateur OpenAI avec un plafond de dépenses par ouvrage. L’export complet exige toutes les traductions et un contrôle EPUBCheck. Pour vos propres textes, les segments courts et les couleurs grammaticales s’ajoutent à l’export via des annotations fournies à part. [Traduire et réviser](docs/user_guide.md#traduire-et-réviser) · [Options EPUB](docs/user_guide.md#générer-lepub)

## Langues et exemples

Le parcours actuel prend en charge le **russe vers le français**. Le projet a été éprouvé sur *L’Heure du Taureau* d’Ivan Efremov. Le PDF, les traductions de travail et les EPUB générés sont conservés dans les dossiers locaux. [Comparaison des modèles sur 1 808 passages](roadmap/local-translation-model-selection/measurements.md)

L’espagnol, l’allemand, le japonais et le chinois sont des pistes d’extension. Un catalogue d’exemples pourrait pointer vers des éditions du domaine public vérifiées à mesure que chaque langue est prise en charge.

## Documentation

- [Guide utilisateur](docs/user_guide.md) pour l’installation, l’OCR, la traduction et l’export.
- [Architecture](docs/architecture.md) et [contrôles qualité](docs/quality_assurance.md) pour contribuer.
- [Changelog](CHANGELOG.md) et [plans de travail par branche](roadmap/README.md) pour suivre le projet.
