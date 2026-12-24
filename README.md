# babel-quill

Créez un EPUB bilingue depuis un PDF, un TXT ou un EPUB 3 à mise en page adaptable et sans DRM. Sur votre liseuse, chaque passage original est suivi de sa traduction. Babel Quill prend en charge la traduction locale russe–français et l’édition de textes allemand–anglais et japonais–anglais à partir d’une traduction fournie.

> У старого маяка Анна открыла книгу.\
> *Près du vieux phare, Anna a ouvert un livre.*
>
> Она показала брату рисунок, сделанный карандашом.\
> *Elle a montré à son frère un dessin au crayon.*

## Créer votre premier EPUB

Depuis la racine du dépôt, sur Ubuntu 24.04 x86-64, lancez ces deux commandes.

```bash
./scripts/install.sh --demo
.babel-quill-work/tools/bin/pdm run python examples/demo.py
```

Ouvrez l’un des EPUB indiqués par la commande dans votre application de lecture. Le dossier `.babel-quill-work/demo-…/` contient deux éditions du même court récit fictif.

- `le-vieux-phare-segments-preview.epub` alterne de courts passages russes et français.
- `le-vieux-phare-segments-cases-preview.epub` ajoute cinq couleurs grammaticales sur les mots russes annotés, avec une légende au début. Le nominatif garde la couleur de lecture.

La traduction de la démo est fournie. Après l’installation Python, cet aperçu se génère hors ligne, sans compte, clé API, GPU ni téléchargement de modèle. [Code et texte de la démo](examples/demo.py)

## Traduire votre propre texte

1. Préparez un PDF, un TXT UTF-8 ou un EPUB 3 russe. Renseignez l’identifiant, les titres et l’auteur de votre ouvrage. [Modèle de métadonnées](books/efremov/hour-of-the-bull/metadata.yaml) · [Sources EPUB prises en charge](docs/user_guide.md#importer-un-epub)
2. Lancez `./scripts/install.sh` pour installer l’OCR, EPUBCheck, llama.cpp et les poids Hy‑MT3. L’installateur prépare le profil automatique, qui choisit le 7B ou le 1.8B d’après les ressources disponibles. Pour un téléchargement plus léger, utilisez `./scripts/install.sh --model 1.8b`. [Options d’installation](docs/user_guide.md#installer-et-préparer-un-ouvrage)
3. Créez l’aperçu en remplaçant les chemins vers le texte et les métadonnées. Ajoutez `--ocr` pour un PDF scanné.

   ```bash
   .babel-quill-work/tools/bin/pdm run babel-quill --workspace .babel-quill-work/mon-livre \
     run mon-livre.txt metadata.yaml --preview \
     --local-config .babel-quill-work/local-translation/installed-auto.yaml
   ```

Relancez la même commande dans le même espace de travail pour reprendre les unités en attente. Hy‑MT3 utilise le glossaire de l’ouvrage s’il est fourni. Le rapport `local-alerts.json` signale certains écarts à relire, notamment sur les nombres et les termes du glossaire. Le profil de relecture d’exemple permet d’appliquer des retouches déterministes en option. [Glossaire et relecture](docs/user_guide.md#glossaire-et-relectures-locales)

Vous pouvez aussi importer une traduction existante sous forme de réponses JSON aux tâches exportées, ou utiliser l’adaptateur OpenAI avec un plafond de dépenses par ouvrage. L’export complet exige toutes les traductions et un contrôle EPUBCheck. Pour vos propres textes, les segments courts et les couleurs grammaticales s’ajoutent à l’export via des annotations fournies à part. [Traduire et réviser](docs/user_guide.md#traduire-et-réviser) · [Options EPUB](docs/user_guide.md#générer-lepub)

## Langues et exemples

La traduction locale **russe–français** a été éprouvée sur *L’Heure du Taureau* d’Ivan Efremov. Le PDF, les traductions de travail et les EPUB générés sont conservés dans les dossiers locaux. [Comparaison des modèles sur 1 808 passages](roadmap/local-translation-model-selection/measurements.md)

Pour l’**allemand–anglais** et le **japonais–anglais**, indiquez les deux langues dans les métadonnées et importez une traduction via `tasks` et `import-results`. Le tableau illustre ces deux parcours et d’autres langues envisagées. [Métadonnées des ouvrages multilingues](docs/user_guide.md#choisir-les-langues)

| Langue source | Texte original | English translation |
| --- | --- | --- |
| Allemand | Als der Regen nachließ, ging Anna zum Hafen. Am Kai roch es nach nassem Holz. | When the rain eased, Anna walked to the harbor. The quay smelled of wet wood. |
| Chinois simplifié | 安娜在老灯塔旁打开了笔记本。她画了一艘正驶回港口的小船。 | By the old lighthouse, Anna opened her notebook. She drew a small boat heading back to the harbor. |
| Japonais | 霧が晴れると、沖に小さな島が見えた。波の音だけが聞こえた。 | When the fog lifted, a small island came into view offshore. The only sound was the waves. |
| Hindi | अन्ना ने अपने भाई को चित्र दिखाया। फिर दोनों देर तक समुद्र के बारे में बातें करते रहे। | Anna showed her brother the drawing. Then the two of them talked about the sea for a long time. |
| Français | Au crépuscule, le phare s’est allumé. Une barque a traversé son faisceau. | At dusk, the lighthouse lit up. A small boat passed through its beam. |

L’espagnol reste une piste d’extension. Un futur catalogue pourrait pointer vers des éditions du domaine public vérifiées à mesure que chaque langue est prise en charge.

## Documentation

- [Guide utilisateur](docs/user_guide.md) pour l’installation, l’OCR, la traduction et l’export.
- [Architecture](docs/architecture.md) et [contrôles qualité](docs/quality_assurance.md) pour contribuer.
- [Changelog](CHANGELOG.md) et [plans de travail par branche](roadmap/README.md) pour suivre le projet.
