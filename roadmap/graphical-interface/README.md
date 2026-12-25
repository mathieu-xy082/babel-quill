# Interface graphique intuitive

La branche `feat/graphical-interface` fournit un parcours de bureau en validation qui ouvre une source, configure les langues, présente le profil de traduction local, suit la progression, permet l’arrêt et la reprise et ouvre l’EPUB produit. Les cibles de distribution envisagées sont macOS, Windows et Linux, dont Ubuntu et Fedora. [Priorités produit](../international-product/README.md#priorités-fonctionnelles)

L’[analyse des choix techniques](technology-analysis.md) compare les options, recommande un prototype PySide6 et précise les essais nécessaires pour valider l’empaquetage et la portabilité du moteur.

## État du jalon

Le concept B fonctionne sur le parcours de référence sous Ubuntu. Au commit `f46b005`, la construction, les tests avec le serveur simulé et la création des archives ont réussi sur les quatre cibles, dont macOS ARM64 après le correctif DNS `264a0b8`. Les paquets Ubuntu et Fedora ont également produit un EPUB après une traduction réelle sur CPU. [Empaquetage macOS ARM64](https://github.com/mathieu-xy082/babel-quill/actions/runs/51830106311/job/160236712563) · [Matrice d’empaquetage](https://github.com/mathieu-xy082/babel-quill/actions/runs/51830106311)

### Points restants

1. **Confirmer l’ouverture de l’EPUB sur macOS ARM64.** La traduction CPU, l’arrêt, la reprise et la validation EPUBCheck ont réussi. La vérification de l’ouverture dans le lecteur associé est suspendue.
2. **Faire l’essai d’usage.** Observer une personne qui découvre le produit lors de l’import, du choix des langues, de l’arrêt, de la reprise et de l’ouverture de l’EPUB. Évaluer ensuite le choix manuel du profil et l’aperçu intégré.

## Concept B retenu pour le prototype

La fenêtre reste organisée en deux zones. À gauche, la bibliothèque liste les ouvrages avec leur état et une action **Ajouter un ouvrage**. À droite, le panneau de l’ouvrage sélectionné présente le fichier source, les langues, le profil local et les actions disponibles. On peut consulter un autre ouvrage pendant une traduction et revenir au suivi de celle-ci.

- **Ajouter un ouvrage** ouvre le choix de la source et permet de confirmer les langues avant de lancer la traduction.
- **En cours** affiche la progression et permet de demander l’arrêt. **En pause** propose de reprendre dans le même espace de travail.
- **EPUB prêt** affiche le résultat de la validation et permet d’ouvrir le fichier dans le lecteur associé ou d’afficher son dossier.

Le prototype Qt Widgets retrouve les ouvrages après redémarrage et exécute une traduction à la fois. La liste reste consultable pendant le travail.

## Recette du prototype sous Ubuntu

La recette sur Ubuntu 24.04 en session X11 part d’un EPUB fictif en allemand. Le sélecteur Qt ouvre la source et le formulaire configure la traduction vers le français. Hy‑MT3 1.8B sur CPU a repris après 2 passages sur 6 et EPUBCheck a accepté le résultat. Le bouton **Ouvrir l’EPUB** a affiché le livre dans Okular, associé temporairement au format EPUB pour cet essai.

Le scénario automatisé exécute la même reprise avec une paire allemand–japonais, un serveur llama.cpp simulé et un vrai contrôle EPUBCheck. Il vérifie qu’aucun passage déjà traduit n’est renvoyé et que les deux boutons transmettent les bons chemins au système. [Test de bout en bout](../../tests/end_to_end/test_desktop.py)

Le prototype conserve la sélection automatique du profil à l’écran et ouvre le résultat dans le lecteur associé. Le choix du profil depuis l’interface et le besoin d’un aperçu intégré seront évalués lors de l’essai d’usage.

## Portage du moteur CPU

Le portage conserve le fichier de verrou `.lock` et les espaces existants. La détection utilise la RAM disponible avec psutil sous macOS et Windows. Sous Linux, elle tient compte du plafond des cgroups et conserve la sélection CUDA. L’installation Python choisit l’archive llama.cpp épinglée pour macOS ARM64 ou Windows x64 et conserve les bibliothèques à côté de l’exécutable. EPUBCheck peut être lancé directement avec Java. [Archives llama.cpp b12977](https://github.com/ggml-org/llama.cpp/releases/tag/b12977)

La matrice vérifie la concurrence entre processus et le cycle de vie du serveur simulé sur les quatre cibles. Les paquets Windows et macOS ont également produit un EPUB validé avec Hy‑MT3 1.8B sur CPU. [Préparation du moteur](../../docs/user_guide.md#préparer-le-moteur-sur-macos-apple-silicon-et-windows-x64)

## Architecture des tests

| Système cible | Environnement des tests automatisés |
| --- | --- |
| Ubuntu 24.04 x86-64 | Conteneur Docker Ubuntu |
| Fedora 45 x86-64 | Conteneur Docker Fedora |
| Windows x64 | Runner GitHub Actions `windows-2025` |
| macOS Apple Silicon | Runner GitHub Actions `macos-15` (ARM64) |

Sur chaque push et pull request, le job Ubuntu de qualité lance la suite complète avec couverture. La matrice de bureau exécute la même recette sur les quatre cibles. Elle ouvre un EPUB fictif, vérifie la progression et la reprise après réouverture, puis contrôle le fichier produit avec EPUBCheck. Elle exerce aussi le verrou entre processus et le nettoyage du serveur llama.cpp simulé. Qt s’exécute hors écran et les conteneurs exécutent les tests avec la boucle locale seule. [Workflow CI](../../.github/workflows/ci.yml) · [Runners GitHub Actions](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)

On peut rejouer la recette Docker depuis la racine du dépôt avec `DISTRO=ubuntu` ou `DISTRO=fedora`. L’exemple utilise Fedora 45.

```bash
docker build --platform linux/amd64 --file ci/desktop.Dockerfile \
  --build-arg DISTRO=fedora --tag babel-quill-desktop:fedora .
docker run --rm --network none babel-quill-desktop:fedora
```

Sous Windows et macOS, la CI installe les dépendances verrouillées et EPUBCheck, puis lance `pdm run python ci/desktop_tests.py`. Le test de SIGINT s’applique aux systèmes POSIX. Le test d’annulation et les deux tests de délai s’exécutent aussi sous Windows.

L’option manuelle `validate_cpu` du workflow d’empaquetage décompresse l’archive sur les runners Windows et macOS et lance son installateur de moteur. La recette vérifie la reprise, les métadonnées CPU, le résultat EPUBCheck et l’ouverture de l’EPUB par l’association système configurée sur calibre. [Recette CPU](../../ci/desktop_cpu_recipe.py)

Sur Windows x64, la recette au commit `a73d13f` a interrompu Hy‑MT3 1.8B après deux passages sur trois, puis a terminé la traduction sur CPU. EPUBCheck a accepté le résultat et l’historique de calibre a confirmé que le lecteur associé a ouvert le fichier. [Recette Windows x64](https://github.com/mathieu-xy082/babel-quill/actions/runs/51834020439/job/160249189728)

Sur macOS ARM64, la recette au commit `be8dc01` a repris après deux passages sur trois, terminé la traduction CPU et obtenu la validation EPUBCheck. L’étape a dépassé son délai pendant le contrôle de l’ouverture. La recette au commit `a73d13f`, qui utilise la commande système `open`, a été annulée pendant la traduction. [Première recette macOS](https://github.com/mathieu-xy082/babel-quill/actions/runs/51831292775/job/160240507152) · [Relance macOS](https://github.com/mathieu-xy082/babel-quill/actions/runs/51834020439/job/160249189919)

Avant une diffusion, construire le paquet sur chaque système cible et vérifier qu’il produit un EPUB avec une courte traduction réelle sur CPU. Une recette de bureau complète les essais automatisés pour les dialogues de fichiers, l’ouverture de l’EPUB et les accélérateurs CUDA et Metal. Elle inclut Windows 11 pour le paquet Windows x64.

## Paquets de validation

Le workflow **Package desktop** construit un dossier natif sur chaque cible. Les jobs Linux utilisent les images Docker d’Ubuntu et de Fedora. Windows x64 et macOS ARM64 ont chacun leur job. Le même paquet réunit la fenêtre et son worker autonome. La recette démarre la fenêtre empaquetée dans un dossier utilisateur temporaire, exécute le worker empaqueté avec un serveur simulé et vérifie l’EPUB produit. [Workflow d’empaquetage](../../.github/workflows/package-desktop.yml)

| Cible | Contenu de l’archive |
| --- | --- |
| Ubuntu 24.04 x64 et Fedora 45 x64 | Dossier `babel-quill/` dans une archive `.tar.gz` |
| Windows x64 | Dossier `babel-quill/` dans une archive `.zip` |
| macOS ARM64 | Application `Babel Quill.app` dans une archive `.tar.gz` |

L’archive est accompagnée d’une empreinte SHA‑256 et des versions de construction. Le workflow peut joindre les archives à une exécution manuelle avec `retain_artifacts`. Cette option est désactivée par défaut. Sur un dépôt public, la disponibilité des archives via GitHub Actions relève des conditions de redistribution du projet. [Accès aux artefacts GitHub](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts) · [Conditions de redistribution](technology-analysis.md#conditions-de-redistribution-à-vérifier)

Pour construire un paquet Linux localement, choisissez `DISTRO=ubuntu` et la cible d’archive `ubuntu-24.04-x64`, ou `DISTRO=fedora` et `fedora-45-x64`. L’exemple utilise Ubuntu 24.04.

```bash
docker build --platform linux/amd64 --file ci/desktop.Dockerfile \
  --target distribution --build-arg DISTRO=ubuntu --tag babel-quill-package:ubuntu .
docker run --rm --network none babel-quill-package:ubuntu
mkdir -p dist/artifacts
docker run --rm --network none --volume "$PWD/dist/artifacts:/out" \
  babel-quill-package:ubuntu pdm run python ci/archive_desktop.py ubuntu-24.04-x64 --output /out
```

Sous Windows et macOS, après `pdm sync -G dev -G gui -G packaging` et l’installation d’EPUBCheck, les jobs utilisent ces commandes depuis la racine du dépôt.

```bash
pdm run pyinstaller --noconfirm --distpath dist/native --workpath dist/build ci/desktop.spec
pdm run python ci/desktop_tests.py --package dist/native
```

Lors de la recette empaquetée initiale, les archives Ubuntu 24.04 et Fedora 45 ont passé les huit tests en conteneur. Après décompression, le worker des deux archives a installé les outils depuis les fichiers déjà vérifiés, traduit deux passages avec Hy‑MT3 1.8B sur CPU et produit un EPUB accepté par EPUBCheck. Le job Windows a passé la recette automatisée et créé son archive. Les vérifications restantes sur les paquets figurent dans [les points restants](#points-restants).

Avant une distribution publique, valider le même parcours sur chaque système cible. Il reste à arrêter la licence du projet, à qualifier les formats d’installation, puis à signer les paquets Windows et macOS et à notariser l’application macOS. Les formats du tableau servent à la validation. [Préparation du paquet](../../docs/user_guide.md#essayer-un-paquet-de-validation)
