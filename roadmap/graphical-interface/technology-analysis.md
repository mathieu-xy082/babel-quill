# Choix techniques pour l’interface graphique

## Recommandation

**Retenir PySide6 avec Qt Widgets pour le premier prototype, avec Ubuntu, Fedora, macOS Apple Silicon et Windows x64 dans la matrice de validation.** Les écrans prévus reposent surtout sur des sélecteurs de fichiers, des formulaires, une progression, des diagnostics et, à terme, des tableaux de passages bilingues. Qt Widgets fournit ces composants et permet de garder l’interface et le moteur dans le même environnement Python. Les bindings et les outils d’empaquetage couvrent les trois familles de systèmes visées. [Widgets Qt pour Python](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/) · [Outil de déploiement PySide6](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html)

La décision porte sur **la fenêtre et le pilotage de l’édition**. La distribution demande également un moteur local, des dépendances natives et un paquet vérifié pour chaque cible. Le premier prototype doit vérifier un parcours complet sur Ubuntu. Les essais de portabilité doivent commencer tôt, sur un écran minimal, avant de développer les écrans de relecture et de gestion de plusieurs ouvrages.

## Comparaison des options

| Option | Pourquoi la retenir | Coût et compromis pour Babel Quill |
| --- | --- | --- |
| **PySide6 + Qt Widgets** | Application de bureau en Python. Dialogues de fichiers, formulaires, raccourcis clavier et tableaux structurés. Le même environnement peut exécuter `run_book()` dans un processus enfant. | Qt et ses plugins entrent dans le paquet. Il faut vérifier leur chargement et le démarrage du worker sur chaque système. [Prise en main Qt pour Python](https://doc.qt.io/qtforpython-6/gettingstarted.html) |
| **PySide6 + Qt Quick/QML** | Même intégration du moteur Python. QML convient à une interface très personnalisée ou à des interactions graphiques riches. | Il faut maintenir la couche déclarative QML et ses échanges avec Python. Les écrans de saisie et de suivi du premier jalon ont déjà des composants adaptés dans Widgets. [Qt, QML et Widgets](https://doc.qt.io/qtforpython-6.11/faq/whatisqt.html) |
| **NiceGUI** | Interface en Python accessible dans le navigateur. Bon candidat pour valider rapidement un parcours via une interface web locale. Une fenêtre dédiée est aussi possible. | L’interface ajoute un serveur HTTP local. Le mode fenêtre dépend d’un moteur web et demande sa propre recette d’empaquetage. Intéressant si l’accès par navigateur devient un besoin en soi. [Architecture et déploiement NiceGUI](https://nicegui.io/documentation/section_configuration_deployment#native-mode) |
| **Flet** | Application de bureau en Python avec des composants Flutter. Bon candidat si l’on veut une apparence homogène et un ensemble de composants prêts à l’emploi. | Il faut valider le client Flutter, son outillage de construction et les dépendances natives de l’application. Le portage du moteur, de ses outils et des poids reste à faire. [Architecture de l’application Flet](https://flet.dev/docs/getting-started/running-app/) · [Distribution Flet](https://flet.dev/docs/publish/) |
| **Tauri + interface web** | Frontend HTML/CSS/JavaScript personnalisable. Le moteur Python peut être distribué comme processus compagnon. | Il faut construire, relier et empaqueter le frontend et le processus Python. Tauri ajoute sa chaîne Rust et, sur Linux, les dépendances WebKitGTK. Cette option prend de la valeur si l’édition visuelle dans une interface web devient centrale. [Binaires compagnons](https://v2.tauri.app/develop/sidecar/) · [Prérequis de Tauri](https://v2.tauri.app/start/prerequisites/) |

Le point qui départage les options est **le nombre de couches à intégrer et à distribuer autour du moteur Python**. Qt Widgets couvre le premier parcours avec une application Python et un worker Python. Flet apporte l’outillage Flutter. Tauri apporte une chaîne web et un exécutable compagnon. NiceGUI est l’option que je réexaminerais en premier si l’interface devait être utilisée depuis un navigateur.

## Architecture proposée pour le parcours

```mermaid
flowchart LR
  UI["Fenêtre Qt Widgets"] -->|"Démarrer ou reprendre"| Worker["Processus Python"]
  UI -->|"Demander l’arrêt"| Worker
  Worker -->|"Progression, erreurs et fichier produit"| UI
  Worker --> Core["run_book et espace de travail"]
  Core --> Model["llama.cpp sur la boucle locale"]
  Core --> Export["Export et EPUBCheck"]
  UI --> Reader["Ouvrir l’EPUB dans le lecteur installé"]
```

- **Le worker appelle `run_book()`** et détient le verrou de l’espace de travail pendant la traduction. Il émet des événements de progression structurés et retourne le chemin de l’EPUB. La CLI et l’interface réutilisent les mêmes opérations. [Point d’entrée Python](../../src/babel_quill/pipeline/application.py)
- **La fenêtre pilote le worker via `QProcess`** et reçoit ses sorties et son état sans bloquer la boucle d’événements. Sous Ubuntu, l’arrêt par interruption dispose déjà d’un test de nettoyage pour le serveur. Pour la distribution, il faut une demande d’arrêt traitée par le worker et une stratégie par système pour vérifier la fin du serveur enfant. Windows a besoin d’une recette propre à son cycle de vie des processus. [QProcess](https://doc.qt.io/qtforpython-6/PySide6/QtCore/QProcess.html) · [Test du cycle serveur](../../tests/integration/test_llama_runtime.py)
- **La reprise réouvre le même espace de travail** avec les mêmes langues et les points de reprise existants. La fenêtre affiche le mode CPU ou GPU retenu et les erreurs utiles. Le lecteur EPUB du système ouvre le fichier après validation. [Reprise et export](../../docs/user_guide.md)

## Ce que le portage implique pour Babel Quill

| Sujet | État dans la v0.8.0 | Travail pour la distribution |
| --- | --- | --- |
| **Installation et outils natifs** | L’installateur cible Ubuntu 24.04 x86-64, passe par `apt` et crée des lanceurs shell. | Résoudre les exécutables et leurs chemins par système. Vérifier Java avec EPUBCheck et Tesseract avec les langues OCR proposées. Fournir des diagnostics depuis l’interface, y compris quand une dépendance manque. [Installateur Ubuntu](../../scripts/install-system.sh) · [Lanceurs natifs](../../src/babel_quill/installation.py) · [EPUBCheck en ligne de commande](https://www.w3.org/publishing/epubcheck/docs/cli/) |
| **Verrou de l’ouvrage** | `Workspace.locked()` utilise `fcntl.flock`. L’import de `fcntl` bloque ce parcours sur Windows. | Conserver la règle du rédacteur unique avec un verrou portable et tester la concurrence entre deux processus sur les systèmes cibles. [Stockage local](../../src/babel_quill/storage/local.py) |
| **Détection des ressources** | La RAM passe par `/proc` et les cgroups Linux. Le GPU et sa mémoire libre sont sondés via `nvidia-smi`. | Fournir une mesure RAM utilisable sous Windows et macOS. Qualifier d’abord un profil CPU portable. Mesurer chaque accélérateur par plateforme avant de l’ajouter à la sélection automatique. Sur Apple Silicon, mesurer la mémoire unifiée avant de fixer un budget Metal. [Détection matérielle actuelle](../../src/babel_quill/translation/providers/llama_hardware.py) · [Backends de llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) |
| **Démarrage du moteur** | Le serveur épinglé est empaqueté pour Ubuntu par notre installateur. Le lanceur sélectionne actuellement CUDA ou CPU. | La même release de llama.cpp publie un binaire macOS ARM64 et un binaire CPU Windows x64. Leur présence permet de commencer les essais. Il faut vérifier le protocole local, les options de lancement, la signature des fichiers distribués et l’arrêt après interruption. [Installation actuelle](../../src/babel_quill/installation.py) · [Lanceur](../../src/babel_quill/translation/providers/llama_runtime.py) · [Binaires attestés de llama.cpp b12977](https://github.com/ggml-org/llama.cpp/attestations/76247570) |

Le GPU est une **capacité par plateforme**. Le parcours de référence sous Windows et macOS doit produire un EPUB en CPU sur une machine adaptée au 1.8B. Metal sur Apple Silicon et CUDA sur les machines Windows compatibles ont leurs propres critères de recette. Les mesures Linux du 7B hybride donnent une référence sur la machine testée. [Recette matérielle actuelle](../multilingual-local-translation/llama-runtime-recipe.md)

## Distribution proposée

1. **Développement et essais internes.** Déclarer Qt comme dépendance optionnelle de l’interface et lancer le premier prototype depuis notre environnement Python sur Ubuntu. Garder les poids dans un répertoire de données utilisateur distinct du paquet applicatif. Les deux fichiers GGUF de référence font environ 1,26 et 4,79 Gio. Leur téléchargement et leur mise à jour peuvent suivre un cycle propre. La traduction fonctionne hors ligne une fois les outils et les poids présents. [Profils et tailles des poids](../../src/babel_quill/translation/providers/llama_profiles.py)
2. **Paquets de validation.** Construire sur chaque système et architecture cibles, à partir de versions épinglées. Essayer d’abord un déploiement en dossier pour vérifier les plugins Qt, les données embarquées et le lancement du worker depuis l’application empaquetée. L’essai à blanc de `pyside6-deploy` produit un exécutable. Le paquet de validation utilise PyInstaller pour réunir dans un même dossier l’application sans console et le worker avec ses flux standard, nécessaires sous Windows. PyInstaller demande un système de construction correspondant à la cible. [Déploiement Qt](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html) · [PyInstaller](https://pyinstaller.org/en/stable/)
3. **Paquets de diffusion.** Qualifier les paquets sur des systèmes propres, puis signer et publier les artefacts adaptés à chaque cible. Conserver un inventaire des binaires, des bibliothèques et des licences incluses. Les artefacts de CI servent à tester l’empaquetage. Le support d’une plateforme est annoncé après essai du parcours de traduction réel.

| Cible proposée | Premier artefact et vérification qui compte |
| --- | --- |
| **Ubuntu 24.04 et une Fedora maintenue, x86-64** | Tester d’abord le paquet en dossier sur les deux distributions, y compris le démarrage graphique, la découverte des bibliothèques et l’ouverture de l’EPUB. Choisir la base Linux et la version de Qt selon les dépendances communes mesurées. Pour PyInstaller, la glibc provient du système cible. Le format de diffusion Linux vient après cette validation. [Compatibilité Linux et glibc](https://pyinstaller.org/en/stable/usage.html#making-gnu-linux-apps) · [Plateformes Qt](https://doc.qt.io/qt-6/supported-platforms.html) |
| **macOS Apple Silicon, ARM64** | Construire un `.app`, vérifier les composants imbriqués puis préparer la signature Developer ID et la notarisation pour la diffusion directe. Valider d’abord le moteur CPU. Tester le mode Metal dans une recette séparée. Un éventuel paquet Intel demande une validation de tout le lot, y compris les binaires d’inférence. [Distribution macOS hors App Store](https://help.apple.com/xcode/mac/current/en.lproj/dev033e997ca.html) |
| **Windows 11 x64** | Tester l’exécutable et ses DLL sur Windows propre, avec un chemin d’installation et un nom d’ouvrage contenant espaces et accents. Valider le verrou, l’arrêt et la reprise avant de choisir l’installateur. Décider du canal de distribution et de la signature pour l’édition publique. [Distribution des applications Windows](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/choose-distribution-path) |

Le minimum système est une décision de version. Les wheels PySide6 6.11.3 pour macOS sont publiées pour macOS 13+, et celles de la version 6.12.1 pour macOS 14+. Ces étiquettes concernent Qt. Le minimum du paquet Babel Quill dépendra aussi de Python, de PyMuPDF et des binaires embarqués. [Wheels PySide6 6.11.3](https://pypi.org/project/PySide6/6.11.3/#files) · [Wheels PySide6 6.12.1](https://pypi.org/project/PySide6/6.12.1/#files)

### Conditions de redistribution à vérifier

La v0.8.0 ne déclare pas de licence de projet dans `pyproject.toml` et aucun fichier `LICENSE` n’est suivi à la racine. Avant une distribution publique, il faut formaliser la licence du projet et vérifier la compatibilité des composants effectivement inclus. PyMuPDF est déjà une dépendance du moteur et Artifex le propose sous AGPL ou licence commerciale. Pour Qt, vérifier les modules retenus et les obligations de la licence choisie. Examiner aussi les notices des exécutables, d’un éventuel Java embarqué et des poids lorsque ceux-ci sont redistribués. [Dépendances du projet](../../pyproject.toml) · [Licences PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) · [Conditions de distribution Qt](https://www.qt.io/development/open-source-lgpl-obligations)

## Essais qui valideront le choix

- **Prototype Ubuntu.** Depuis la fenêtre, ouvrir un EPUB fictif, choisir une paire, afficher le profil prévu, traduire avec progression, arrêter en cours de travail, reprendre et ouvrir l’EPUB contrôlé. Utiliser un livre de test avec des langues de scripts différents.
- **Portabilité avant d’élargir l’interface.** Sur Ubuntu, Fedora, macOS ARM64 et Windows x64, produire le petit paquet ouvrant la fenêtre et lançant un worker empaqueté. Vérifier le verrou, l’arrêt du serveur enfant, la reprise et un export EPUB. Une recette avec un serveur simulé exerce les états de l’interface. Une traduction CPU réelle sur chaque cible est nécessaire avant une diffusion dite compatible.
- **Mesures comparables.** Relever la taille du paquet applicatif hors modèles, le temps avant l’ouverture de la fenêtre, la mémoire au repos et l’effort d’empaquetage. Exécuter le même scénario d’arrêt et de reprise. Si le paquet Qt présente un problème reproductible sur une cible prioritaire, vérifier le même parcours minimal avec NiceGUI ou Flet pour déterminer si la difficulté vient de l’interface ou d’un outil du moteur.
- **Validation d’usage.** Faire essayer le premier parcours à une personne qui découvre le projet. Observer si elle arrive à choisir les langues, comprendre le profil retenu, récupérer après une interruption et retrouver l’EPUB, sans accompagnement dans un terminal.

La décision proposée est **Qt Widgets pour l’interface**, avec un essai d’empaquetage sur les trois systèmes et un portage progressif du moteur. La validation du prototype et les essais sur machines propres fourniront les preuves de distribution.
