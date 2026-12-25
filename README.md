# babel-quill

Créez un EPUB bilingue depuis un PDF, un TXT ou un EPUB 3 à mise en page adaptable et sans DRM. Sur votre liseuse, chaque passage original est suivi de sa traduction. Traduisez hors ligne entre les langues du catalogue Hy‑MT3. [Langues et écritures disponibles](docs/user_guide.md#première-passe-avec-hymt3)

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

## Essayer l’interface de bureau

La bibliothèque permet d’ajouter un ouvrage, de choisir les langues, de suivre la traduction locale et de la reprendre après fermeture. Elle ouvre l’EPUB validé dans le lecteur associé. Les paquets de validation Ubuntu 24.04 x86-64, Fedora 45 x86-64, Windows x64 et macOS ARM64 ont passé une traduction réelle sur CPU et la validation EPUBCheck. L’ouverture dans le lecteur associé a été vérifiée sur Windows et reste à vérifier sur macOS. [Lancer l’interface ou essayer un paquet](docs/user_guide.md#essayer-linterface-de-bureau) · [Résultats et points restants](roadmap/graphical-interface/README.md#points-restants)

## Traduire votre propre texte en ligne de commande

1. Préparez un PDF, un TXT UTF-8 ou un EPUB 3 et renseignez les langues, les titres et l’auteur de votre ouvrage. [Métadonnées](docs/user_guide.md#choisir-les-langues) · [Sources EPUB prises en charge](docs/user_guide.md#importer-un-epub)
2. Sous Ubuntu 24.04 x86-64, lancez `./scripts/install.sh` pour installer l’OCR, EPUBCheck, llama.cpp et les poids Hy‑MT3. L’installateur prépare le profil automatique, qui choisit le 7B ou le 1.8B d’après les ressources disponibles. Pour un téléchargement plus léger, utilisez `./scripts/install.sh --model 1.8b`. [Options d’installation](docs/user_guide.md#installer-et-préparer-un-ouvrage)
3. Créez l’aperçu en remplaçant les chemins vers le texte et les métadonnées. Ajoutez `--ocr` pour un PDF scanné.

   ```bash
   .babel-quill-work/tools/bin/pdm run babel-quill --workspace .babel-quill-work/mon-livre \
     run mon-livre.txt metadata.yaml --preview \
     --local-config .babel-quill-work/local-translation/installed-auto.yaml
   ```

Relancez la même commande dans le même espace de travail pour reprendre les unités en attente. Hy‑MT3 utilise le glossaire de l’ouvrage s’il est fourni. En russe–français, le rapport `local-alerts.json` signale aussi des écarts sur les nombres et les termes du glossaire. Le profil de relecture d’exemple permet d’appliquer des retouches déterministes en option sur ce couple. [Glossaire et relecture](docs/user_guide.md#glossaire-et-relectures-locales)

Vous pouvez aussi importer une traduction existante sous forme de réponses JSON aux tâches exportées, ou utiliser l’adaptateur OpenAI avec un plafond de dépenses par ouvrage. L’export complet exige toutes les traductions et un contrôle EPUBCheck. Pour vos propres textes, les segments courts et les couleurs grammaticales s’ajoutent à l’export via des annotations fournies à part. [Traduire et réviser](docs/user_guide.md#traduire-et-réviser) · [Options EPUB](docs/user_guide.md#générer-lepub)

## Langues et exemples

La traduction locale **russe–français** a été éprouvée sur *L’Heure du Taureau* d’Ivan Efremov. Le PDF, les traductions de travail et les EPUB générés sont conservés dans les dossiers locaux. [Comparaison des modèles sur 1 808 passages](roadmap/local-translation-model-selection/measurements.md)

L’**allemand–anglais**, le **japonais–anglais**, l’**espagnol–chinois traditionnel** et l’**arabe–français** ont été vérifiés avec Hy‑MT3 sur des extraits fictifs jusqu’à l’export EPUB. Le tableau illustre plusieurs langues du catalogue. [Recette de traduction locale multilingue](roadmap/multilingual-local-translation/README.md)

| Langue source | Texte original | English translation |
| --- | --- | --- |
| Allemand | Als der Regen nachließ, ging Anna zum Hafen. Am Kai roch es nach nassem Holz. | When the rain eased, Anna walked to the harbor. The quay smelled of wet wood. |
| Chinois simplifié | 安娜在老灯塔旁打开了笔记本。她画了一艘正驶回港口的小船。 | By the old lighthouse, Anna opened her notebook. She drew a small boat heading back to the harbor. |
| Japonais | 霧が晴れると、沖に小さな島が見えた。波の音だけが聞こえた。 | When the fog lifted, a small island came into view offshore. The only sound was the waves. |
| Hindi | अन्ना ने अपने भाई को चित्र दिखाया। फिर दोनों देर तक समुद्र के बारे में बातें करते रहे। | Anna showed her brother the drawing. Then the two of them talked about the sea for a long time. |
| Français | Au crépuscule, le phare s’est allumé. Une barque a traversé son faisceau. | At dusk, the lighthouse lit up. A small boat passed through its beam. |

## Documentation

- [Guide utilisateur](docs/user_guide.md) pour l’installation, l’OCR, la traduction et l’export.
- [Architecture](docs/architecture.md) et [contrôles qualité](docs/quality_assurance.md) pour contribuer.
- [Changelog](CHANGELOG.md) et [feuille de route](docs/roadmap.md) pour suivre le projet.
