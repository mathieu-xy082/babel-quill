# Choix techniques pour l’interface graphique

## Choix retenu

**Le prototype utilise PySide6 et Qt Widgets.** La matrice de validation couvre Ubuntu, Fedora, macOS Apple Silicon et Windows x64. La bibliothèque, les formulaires et le suivi de la traduction utilisent les composants Qt. Qt Widgets fournit ces composants et permet de garder l’interface et le moteur dans le même environnement Python. Les bindings et les outils d’empaquetage couvrent les trois familles de systèmes visées. [Widgets Qt pour Python](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/) · [Outil de déploiement PySide6](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html)

La décision porte sur **la fenêtre et le pilotage de l’édition**. La distribution demande également un moteur local, des dépendances natives et un paquet vérifié pour chaque cible. Le parcours Ubuntu a été vérifié avec un lecteur EPUB installé. La matrice automatisée et les recettes des paquets couvrent la portabilité à des niveaux différents. [État du jalon](README.md#état-du-jalon)

## Comparaison des options

| Option | Pourquoi la retenir | Coût et compromis pour Babel Quill |
| --- | --- | --- |
| **PySide6 + Qt Widgets** | Application de bureau en Python. Dialogues de fichiers, formulaires, raccourcis clavier et tableaux structurés. Le même environnement peut exécuter `run_book()` dans un processus enfant. | Qt et ses plugins entrent dans le paquet. Il faut vérifier leur chargement et le démarrage du worker sur chaque système. [Prise en main Qt pour Python](https://doc.qt.io/qtforpython-6/gettingstarted.html) |
| **PySide6 + Qt Quick/QML** | Même intégration du moteur Python. QML convient à une interface très personnalisée ou à des interactions graphiques riches. | Il faut maintenir la couche déclarative QML et ses échanges avec Python. Les écrans de saisie et de suivi du premier jalon ont déjà des composants adaptés dans Widgets. [Qt, QML et Widgets](https://doc.qt.io/qtforpython-6.11/faq/whatisqt.html) |
| **NiceGUI** | Interface en Python accessible dans le navigateur. Bon candidat pour valider rapidement un parcours via une interface web locale. Une fenêtre dédiée est aussi possible. | L’interface ajoute un serveur HTTP local. Le mode fenêtre dépend d’un moteur web et demande sa propre recette d’empaquetage. Intéressant si l’accès par navigateur devient un besoin en soi. [Architecture et déploiement NiceGUI](https://nicegui.io/documentation/section_configuration_deployment#native-mode) |
| **Flet** | Application de bureau en Python avec des composants Flutter. Bon candidat si l’on veut une apparence homogène et un ensemble de composants prêts à l’emploi. | Il faut valider le client Flutter, son outillage de construction et les dépendances natives de l’application. L’empaquetage du client et le lancement du moteur sur chaque plateforme demanderaient encore une validation propre à Flet. [Architecture de l’application Flet](https://flet.dev/docs/getting-started/running-app/) · [Distribution Flet](https://flet.dev/docs/publish/) |
| **Tauri + interface web** | Frontend HTML/CSS/JavaScript personnalisable. Le moteur Python peut être distribué comme processus compagnon. | Il faut construire, relier et empaqueter le frontend et le processus Python. Tauri ajoute sa chaîne Rust et, sur Linux, les dépendances WebKitGTK. Cette option prend de la valeur si l’édition visuelle dans une interface web devient centrale. [Binaires compagnons](https://v2.tauri.app/develop/sidecar/) · [Prérequis de Tauri](https://v2.tauri.app/start/prerequisites/) |

Le point qui départage les options est **le nombre de couches à intégrer et à distribuer autour du moteur Python**. Qt Widgets couvre le premier parcours avec une application Python et un worker Python. Flet apporte l’outillage Flutter. Tauri apporte une chaîne web et un exécutable compagnon. NiceGUI est l’option que je réexaminerais en premier si l’interface devait être utilisée depuis un navigateur.

## Architecture du parcours

```mermaid
flowchart LR
  UI["Fenêtre Qt Widgets"] -->|"Démarrer ou reprendre"| Worker["Processus Python"]
  UI -->|"Demander l’arrêt"| Worker
  Worker -->|"États JSON, progression et erreurs"| UI
  Worker --> Core["run_book et espace de travail"]
  Core --> Model["llama.cpp sur la boucle locale"]
  Core --> Export["Export et EPUBCheck"]
  UI --> Reader["Ouvrir l’EPUB dans le lecteur installé"]
```

- **Le worker appelle `run_book()`** et détient le verrou de l’espace de travail pendant la traduction. Il émet des états JSON. La fenêtre retrouve l’EPUB dans l’espace de travail après validation. La CLI et l’interface réutilisent les mêmes opérations. [Point d’entrée Python](../../src/babel_quill/pipeline/application.py)
- **La fenêtre pilote le worker via `QProcess`** et reçoit ses sorties et son état sans bloquer la boucle d’événements. La fenêtre transmet l’arrêt au worker, qui l’applique à un point de reprise. Le cycle de vie du serveur simulé est testé sur les quatre cibles. Le signal SIGINT est testé sur les systèmes POSIX. [QProcess](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QProcess.html) · [Test du cycle serveur](../../tests/integration/test_llama_runtime.py)
- **La reprise réouvre le même espace de travail** avec les mêmes langues et les points de reprise existants. La fenêtre affiche le mode CPU ou GPU retenu et les erreurs utiles. Le lecteur EPUB du système ouvre le fichier après validation. [Reprise et export](../../docs/user_guide.md)

## Ce que le portage implique pour Babel Quill

| Sujet | Implémentation de la branche | Validation restante |
| --- | --- | --- |
| **Outils natifs** | L’installateur Ubuntu prépare le parcours complet. Le module d’installation Python prépare aussi llama.cpp CPU, les poids et EPUBCheck sur macOS ARM64 et Windows x64. Le mode empaqueté installe les outils depuis son worker. | Vérifier les prérequis, l’OCR et l’ouverture de l’EPUB sur les postes cibles. [Installation](../../docs/user_guide.md#essayer-un-paquet-de-validation) |
| **Verrou de l’ouvrage** | Portalocker conserve le fichier `.lock` et le verrou exclusif entre processus. Les espaces de travail existants sont réutilisables. | La concurrence entre processus est déjà vérifiée dans la matrice. La recette réelle rejoue l’arrêt et la reprise depuis les paquets natifs. [Stockage local](../../src/babel_quill/storage/local.py) |
| **Détection des ressources** | Linux utilise la RAM disponible et le plafond des cgroups. La sélection CUDA repose sur la VRAM mesurée via `nvidia-smi`. Sous macOS et Windows, psutil fournit la RAM disponible pour la sélection CPU. | Qualifier les accélérateurs sur chaque système avant de les proposer dans la sélection automatique. [Détection matérielle](../../src/babel_quill/translation/providers/llama_hardware.py) · [Backends de llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) |
| **Démarrage du moteur** | L’installateur vérifie les archives llama.cpp `b12977` adaptées à la plateforme. L’application empaquetée lance un worker distinct qui démarre le serveur et pilote l’export. | Terminer les recettes des paquets Windows et macOS avec le modèle réel. [Archives de référence](https://github.com/ggml-org/llama.cpp/releases/tag/b12977) · [Installation](../../src/babel_quill/installation.py) |

Le GPU est une **capacité par plateforme**. Le parcours de référence sous Windows et macOS doit produire un EPUB en CPU sur une machine adaptée au 1.8B. Metal sur Apple Silicon et CUDA sur les machines Windows compatibles ont leurs propres critères de recette. Les mesures Linux du 7B hybride donnent une référence sur la machine testée. [Recette matérielle actuelle](../multilingual-local-translation/llama-runtime-recipe.md)

## Distribution

1. **Développement et essais internes.** Qt est déclaré dans le groupe optionnel `gui`. Le prototype se lance depuis l’environnement Python et les paquets utilisent un répertoire de données utilisateur distinct. Les deux fichiers GGUF de référence font environ 1,26 et 4,79 Gio. Leur téléchargement et leur mise à jour peuvent suivre un cycle propre. La traduction fonctionne hors ligne une fois les outils et les poids présents. [Profils et tailles des poids](../../src/babel_quill/translation/providers/llama_profiles.py)
2. **Paquets de validation.** Le workflow d’empaquetage construit un dossier natif par cible avec les versions verrouillées. Sa recette démarre la fenêtre et exerce le worker empaqueté jusqu’à EPUBCheck. L’essai à blanc de `pyside6-deploy` produit un exécutable. Le paquet de validation utilise PyInstaller pour réunir dans un même dossier l’application sans console et le worker avec ses flux standard, nécessaires sous Windows. PyInstaller demande un système de construction correspondant à la cible. [Déploiement Qt](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html) · [PyInstaller](https://pyinstaller.org/en/stable/)
3. **Paquets de diffusion.** Qualifier les paquets sur des systèmes propres, puis signer et publier les artefacts adaptés à chaque cible. Conserver un inventaire des binaires, des bibliothèques et des licences incluses. Les artefacts de CI servent à tester l’empaquetage. Le support d’une plateforme est annoncé après essai du parcours de traduction réel.

| Cible proposée | Premier artefact et vérification qui compte |
| --- | --- |
| **Ubuntu 24.04 et Fedora 45, x86-64** | Les archives de validation ont passé le scénario empaqueté et la traduction CPU réelle. Vérifier l’ouverture dans les lecteurs installés et choisir le format d’installateur. Pour PyInstaller, la glibc provient du système cible. Le format de diffusion Linux vient après cette validation. [Compatibilité Linux et glibc](https://pyinstaller.org/en/stable/usage.html#making-gnu-linux-apps) · [Plateformes Qt](https://doc.qt.io/qt-6/supported-platforms.html) |
| **macOS Apple Silicon, ARM64** | Le workflow construit un `.app`. Qualifier le paquet avec le correctif de CI, puis préparer la signature Developer ID et la notarisation pour la diffusion directe. Valider d’abord le moteur CPU. Tester le mode Metal dans une recette séparée. Un éventuel paquet Intel demande une validation de tout le lot, y compris les binaires d’inférence. [Distribution macOS hors App Store](https://help.apple.com/xcode/mac/current/en.lproj/dev033e997ca.html) |
| **Windows 11 x64** | Tester l’exécutable et ses DLL sur Windows propre, avec un chemin d’installation et un nom d’ouvrage contenant espaces et accents. Valider le verrou, l’arrêt et la reprise avant de choisir l’installateur. Décider du canal de distribution et de la signature pour l’édition publique. [Distribution des applications Windows](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/choose-distribution-path) |

Le minimum système est une décision de version. Les wheels PySide6 6.11.3 pour macOS sont publiées pour macOS 13+, et celles de la version 6.12.1 pour macOS 14+. Ces étiquettes concernent Qt. Le minimum du paquet Babel Quill dépendra aussi de Python, de PyMuPDF et des binaires embarqués. [Wheels PySide6 6.11.3](https://pypi.org/project/PySide6/6.11.3/#files) · [Wheels PySide6 6.12.1](https://pypi.org/project/PySide6/6.12.1/#files)

### Conditions de redistribution à vérifier

La licence du projet et la compatibilité des composants du paquet doivent être établies avant une distribution publique. PyMuPDF est déjà une dépendance du moteur et Artifex le propose sous AGPL ou licence commerciale. Pour Qt, vérifier les modules retenus et les obligations de la licence choisie. Examiner aussi les notices des exécutables, d’un éventuel Java embarqué et des poids lorsque ceux-ci sont redistribués. [Dépendances du projet](../../pyproject.toml) · [Licences PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) · [Conditions de distribution Qt](https://www.qt.io/development/open-source-lgpl-obligations)

## Recettes de validation

- **Prototype Ubuntu.** La recette a couvert l’import d’un EPUB fictif, le choix des langues, l’arrêt, la reprise et l’ouverture de l’EPUB final dans Okular. [Résultat](README.md#recette-du-prototype-sous-ubuntu)
- **Portabilité.** Les quatre cibles partagent une recette avec serveur simulé qui vérifie le verrou, le cycle du serveur, la reprise et l’export. La traduction CPU réelle reste à vérifier avec les paquets macOS et Windows. [Points restants](README.md#points-restants)
- **Mesures comparables.** Relever la taille du paquet applicatif hors modèles, le temps avant l’ouverture de la fenêtre, la mémoire au repos et l’effort d’empaquetage. Exécuter le même scénario d’arrêt et de reprise. Si le paquet Qt présente un problème reproductible sur une cible prioritaire, vérifier le même parcours minimal avec NiceGUI ou Flet pour déterminer si la difficulté vient de l’interface ou d’un outil du moteur.
- **Validation d’usage.** Faire essayer le premier parcours à une personne qui découvre le projet. Observer si elle arrive à choisir les langues, comprendre le profil retenu, récupérer après une interruption et retrouver l’EPUB, sans accompagnement dans un terminal.
