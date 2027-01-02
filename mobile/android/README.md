# Babel Quill Mobile — Android

M05 ajoute une traduction locale russe → français d’un segment saisi. Le module
`:engine-llama` implémente la frontière JNI ; `:core` reste Kotlin/JVM sans
Android ni JNI ; `:app` gère le sélecteur, l’état du modèle et l’interface.
Pas de réseau, serveur, compte, téléchargement de poids ni import de livre.
Voir l’[ADR 003](../../docs/decisions/003-android-mobile.md).

## Version du projet

La version Android suit automatiquement `project.version` dans `pyproject.toml`,
source de vérité commune au desktop et au mobile. Gradle lit cette valeur sans
exécuter Python. Pour une version numérique `MAJEUR.MINEUR.CORRECTIF`, le
`versionCode` Android vaut `MAJEUR × 1 000 000 + MINEUR × 1 000 + CORRECTIF`
(par exemple `0.12.0` → `12000`). Les composantes mineure et corrective sont
limitées à 999, la majeure à 2099. Ce code croît à chaque release SemVer.
La signature debug reste indépendante de la version ; deux APK de signatures
différentes ne s'installent pas l'un par-dessus l'autre.

## Construire et vérifier

Installer un JDK 17 et les [outils en ligne de commande du SDK Android](https://developer.android.com/tools/sdkmanager).
Configurer `JAVA_HOME`, `ANDROID_HOME` et le `PATH` pour accéder à `sdkmanager`
et `adb`. Le SDK peut être partagé avec Android Studio mais doit rester hors Git.
Accepter les licences du SDK sur la machine de build avant la première installation.

Depuis un clone propre, sous Linux/macOS (sous Windows, remplacer `./gradlew` par
`gradlew.bat` dans `cmd.exe` et utiliser les Platform Tools Windows) :

```sh
sdkmanager --licenses
sdkmanager --install 'cmdline-tools;19.0' 'platforms;android-36' 'build-tools;35.0.0' 'ndk;28.2.13676358' 'cmake;3.22.1' 'platform-tools'
cd mobile/android
./gradlew --no-daemon :core:test :engine-llama:testDebugUnitTest :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
python3 -m unittest discover -s scripts -p 'test_apk_policy.py' -v
bash scripts/verify-debug-apk.sh
```

Le wrapper Gradle 8.13 vérifie la somme SHA-256 de sa distribution. AGP 8.11.1,
Kotlin et le plugin Compose Compiler 2.2.21, le BOM Compose 2025.10.01, les
Build Tools 35.0.0 et les API 31 (min) / 36 (compile et cible) sont épinglés dans
le [catalogue](gradle/libs.versions.toml). Le build natif utilise le NDK r28c
(`28.2.13676358`), CMake `3.22.1` et llama.cpp `b12977` ; l’archive source est
vérifiée par SHA-256, le commit et la somme sont dans `CMakeLists.txt`.
La compilation cible AArch64 de base (`armv8-a`) avec liaison statique de
llama.cpp/ggml, sans backend GPU/DSP ni RPC. `platform-tools` sert à la recette.

Sortie : `app/build/outputs/apk/debug/app-debug.apk`. `verify-debug-apk.sh`
vérifie la signature, les métadonnées, la confidentialité et l’ABI
`arm64-v8a` seule et l’alignement ZIP et ELF à 16 Kio. Pour la vérification ELF,
utiliser `readelf` (GNU Binutils) ou définir `READELF` vers `llvm-readelf`.
Le contrôle de confidentialité utilise `apkanalyzer` (Command-line Tools 19.0)
et Python 3.11+ (bibliothèque standard, sans PDM ni dépendance applicative) sur le
manifeste et les règles compilés. La liste blanche autorise la permission AndroidX de niveau `signature`,
`FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_SPECIAL_USE` et `POST_NOTIFICATIONS`.
La configuration du service de traduction non exporté est vérifiée dans l’APK.
Aucun accès réseau, stockage global ou verrou CPU n’est demandé.
Le script affiche la taille et écrit l’empreinte à côté de l’APK. Les commandes
permettent de reconstruire le projet depuis ses sources et versions épinglées ;
le résultat n’est pas promis identique octet pour octet entre machines,
notamment à cause de la clé debug locale.

Validation de référence sur VPS Linux x86_64 (2 vCPU, 7,8 Gio de RAM, 42 Gio
libres au départ) : Temurin 17, SDK 36 et Build Tools 35.0.0, cinq tests JVM
réussis et APK debug d’environ 25 Mo. Le lint n’a signalé
aucune erreur ; les avertissements concernent les mises à jour des dépendances
et le ciblage ARM64 uniquement, voulu par l’ADR. Le build debug conserve la
bibliothèque AndroidX précompilée sans la dépouiller de ses symboles (pas de NDK).

Le workflow **Android** se déclenche notamment sur les changements dans `mobile/android/`,
dans les profils et fixtures partagés, dans `pyproject.toml` ou dans son propre YAML,
et peut être lancé manuellement. Il contrôle le nom et le code de version dans l'APK. Il n’est pas un check
requis sur `main`. Les autres workflows ne sont pas modifiés. Le job Android
publie l’artefact `babel-quill-android-debug` avec son fichier `.sha256` pour
14 jours. Pour une PR, choisir le run vert correspondant à son dernier commit :

```sh
gh run download RUN_ID --repo mathieu-xy082/babel-quill --name babel-quill-android-debug
sha256sum -c app-debug.apk.sha256
```

Pour contrôler aussi le manifeste et la signature de cet artefact, passer le
chemin de l’APK extrait à `scripts/verify-debug-apk.sh`. Avec un chemin explicite,
le script affiche l’empreinte sans réécrire le fichier `.sha256` téléchargé.

## Confidentialité : sauvegarde et transfert

Le manifeste garde `android:allowBackup="false"`. Comme ce réglage ne bloque pas
à lui seul le transfert appareil à appareil sur tous les modèles, les règles
excluent explicitement les neuf domaines locaux, à la racine de chacun, dans
`cloud-backup` et `device-transfer`. La CI contrôle les règles présentes dans
l’APK ; elle ne qualifie pas le comportement D2D du firmware Huawei.
M05 ne stocke aucun ouvrage ni checkpoint. Lors de leur implémentation, garder
ces données dans le stockage privé exclu de la sauvegarde, notamment
`noBackupFilesDir` lorsque pertinent. Voir la
[documentation Android sur les sauvegardes](https://developer.android.com/identity/data/autobackup).

## Recette sur le Huawei P60 Pro

### Installation directement sur le téléphone, sans ADB

1. Dans le navigateur, connecte-toi au compte GitHub ayant accès au dépôt.
   Depuis **Checks** de la PR, ouvre le run **Android** réussi pour le commit
   à tester. Dans **Artifacts**, télécharge `babel-quill-android-debug`
   (disponible 14 jours). Dans **Fichiers → Téléchargements**, extrais le ZIP.
2. Le ZIP contient `app-debug.apk` et `app-debug.apk.sha256`. Calcule le SHA‑256
   de l’**APK extrait**, avec un outil de confiance installé sur le téléphone
   qui calcule les empreintes **localement**, puis compare-le à la valeur
   publiée pour ce run dans la PR. Le fichier `.sha256` sert aussi de référence ;
   l’ouvrir ne vérifie pas l’APK. Si l’empreinte ne correspond pas ou si tu ne
   peux pas la vérifier, n’installe pas le fichier et utilise la recette avec
   ordinateur ci-dessous. N’envoie pas l’APK à un service de vérification en ligne.
3. Dans **Fichiers**, touche l’APK pour ouvrir l’installateur. Si EMUI demande
   une permission, autorise temporairement **Fichiers** comme source
   d’installation (le libellé dépend du firmware ; voir l’[aide Huawei](https://consumer.huawei.com/au/support/content/en-gb00696141/)),
   puis retire cette autorisation après l’installation. Ne désactive pas les
   protections du téléphone. Un APK debug est réservé à la recette ; n’installe
   que celui du run GitHub officiel vérifié. En cas de conflit de signature,
   utilise un APK de même signature ou vérifie que tu peux perdre les données
   avant de désinstaller l’ancien build.
4. Lance **Babel Quill Mobile** et suis la checklist ci-dessous. Cette recette
   sans ordinateur ne relève pas l’API ni les ABI du firmware : utilise ADB
   pour le contrôle complet.

### Contrôle complet avec ADB

1. Sur un ordinateur, installer les Platform Tools. Sur le téléphone, activer
   les options développeur et le débogage USB, brancher le câble et autoriser
   cet ordinateur. Vérifier la connexion et les caractéristiques du firmware :

   ```sh
   adb devices
   adb shell getprop ro.build.version.sdk
   adb shell getprop ro.product.cpu.abilist
   ```

   Continuer si l’API est au moins `31` et si la liste contient `arm64-v8a`.
   Sinon, remonter ces deux valeurs ; ne pas abaisser le minimum ni contourner
   les règles de sécurité du téléphone.
2. Après vérification SHA-256, installer puis démarrer l’APK :

   ```sh
   adb install -r app-debug.apk
   adb shell am start -W -n org.babelquill.mobile/.MainActivity
   ```

   Pour un build local, utiliser le chemin sous `app/build/outputs/apk/debug/`.
   Les builds de machines différentes peuvent avoir des signatures debug
   différentes. En cas de conflit, reprendre un APK de même signature ou
   désinstaller l’ancien build en sachant que cela efface ses données.
3. Suivre la checklist ci-dessous puis désactiver le débogage USB s’il n’est
   plus nécessaire.

### Checklist sur l’appareil

- [ ] L’app démarre sans erreur, avec le titre « Babel Quill Mobile » et le
  panneau de traduction locale.
- [ ] Après fermeture complète, elle redémarre en mode avion (Wi-Fi coupé),
  sans compte ni demande de services Google.
- [ ] Basculer le système entre clair et sombre, app ouverte puis relancée.
  Dans les deux modes, le fond et le texte suivent le thème ; les icônes de
  statut et de navigation restent lisibles. Vérifier les gestes et, si
  disponible, la navigation à trois boutons ; les barres ne masquent pas le texte.
- [ ] Le lecteur d’écran annonce le titre puis le message, sans doublon ;
  avec une grande taille de police, le contenu reste lisible et défilable.

En cas d’échec, noter la version EMUI, le numéro de build et le message exact.

## Recette M04 — import du GGUF local

Le seul modèle accepté est [le fichier officiel Tencent de la révision épinglée](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/blob/02969629feae5b30a9c084179517a5de188f8862/Hy-MT3-1.8B-Q4_K_M.gguf) :
`Hy-MT3-1.8B-Q4_K_M.gguf`, **1 348 432 160 octets**, SHA-256
`bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942`.
Récupérer le fichier en dehors de Babel Quill et le copier dans **Téléchargements**
sur le téléphone ; l’application ne télécharge rien. Prévoir **au moins 1,35 Go
libre en plus** du fichier source et, en cas de réimport, de toute copie privée
déjà présente. Garder une marge pour le système.

1. Installer l’APK de la PR, relever le modèle et la version du firmware, puis
   activer le mode avion (Wi-Fi coupé). Dans **Modèle GGUF local**, toucher
   **Importer un GGUF local** et sélectionner le fichier dans le sélecteur
   Android. Aucune permission générale de stockage ne doit être demandée.
2. Vérifier la progression, puis le statut **Modèle vérifié installé**, le nom,
   la taille et le SHA-256 affichés. Après un redémarrage du processus, l’app
   revérifie la copie privée par taille et SHA-256 avant d’afficher le statut vérifié.
3. Modèle vérifié en place, tenter un réimport avec un petit fichier fictif :
   il doit être refusé pour taille incorrecte. Retenter avec le bon fichier et
   annuler pendant la copie ; vérifier que le modèle actif reste affiché. On peut
   aussi l’arrêter de force pendant un réimport, puis vérifier après relance
   que le fichier partiel n’a pas été activé.
4. Si l’espace libre est déjà inférieur à la taille du poids, tenter un
   réimport : l’app doit signaler le manque d’espace et garder le modèle actif.
   Ne pas saturer volontairement le téléphone ; ce cas est couvert en JVM.
   Un refus d’accès du fournisseur doit donner un diagnostic invitant à
   resélectionner le document. Un fournisseur qui interrompt le flux peut
   signaler une erreur de lecture plutôt qu’un refus explicite.
5. Toucher **Retirer le modèle privé**, annuler dans la boîte de dialogue et
   vérifier que le modèle reste installé. Recommencer puis confirmer le retrait :
   le statut doit revenir à **Aucun modèle local installé** et l’original doit
   rester dans Téléchargements.

### Rotation, verrouillage et arrière-plan

Partir d’un modèle vérifié et lancer un nouveau réimport pour chaque essai :

1. **Rotation :** activer la rotation automatique avant l’essai. Pendant que
   le pourcentage progresse, passer de portrait à paysage puis revenir. Le
   même import doit continuer, sans redémarrage de la copie ni annulation.
2. **Verrouillage :** pendant la copie, verrouiller l’écran avec le bouton
   d’alimentation, puis déverrouiller et revenir dans l’app. Si le verrouillage
   arrête l’Activity qui a lancé l’import (`onStop`), il doit demander
   l’annulation ; attendre le message **Import annulé** et vérifier que le
   modèle actif est toujours affiché. Noter tout comportement différent du firmware.
3. **Arrière-plan :** pendant un autre réimport, appuyer sur Accueil ou ouvrir
   une autre application plein écran, puis revenir. Attendre **Import annulé**
   et vérifier que le modèle actif est conservé et qu’un nouvel import est possible.

Relever le pourcentage avant chaque action. Si la validation est déjà entrée
dans l’activation atomique, l’import peut réussir malgré l’action. Si le
fournisseur bloque la lecture, **Annulation de l’import…** peut persister
jusqu’au déblocage. Noter ces cas et retenter si possible, sans les compter
comme annulations observées.

### Deux instances de l’écran (avec ADB)

Avec un modèle vérifié, lancer un deuxième écran dans une tâche distincte :

```sh
adb shell am start -n org.babelquill.mobile/.MainActivity -f 0x18000000
adb shell dumpsys activity activities
```

Vérifier que le système affiche deux entrées `MainActivity` dans deux tâches.
Retirer le modèle dans la seconde instance, puis revenir à la première via
les applications récentes : elle doit afficher **Aucun modèle local installé**,
sans l’empreinte vérifiée, même après un nouvel import rejeté pour taille
incorrecte. Si le firmware ne crée pas de deuxième tâche, noter ce test comme
non exercé. En cas d’état indéterminé sur un appareil, essayer **Relancer la
vérification** ou confirmer **Retirer le modèle privé** ; ne pas provoquer de
panne de stockage sur le téléphone pour les besoins de cette recette.

La lecture SAF utilise un accès temporaire à un seul document. Le sélecteur
demande une source locale ; le fournisseur reste responsable de sa réponse.
Le nom, le chemin, le type et la taille déclarée par la source ne sont pas
utilisés comme preuves. Le travail hors UI copie et hache par blocs de 64 Kio
dans `noBackupFilesDir/models/`. Le fichier partiel est dans le même dossier que
la copie active ; après contrôle de la taille et du SHA-256, synchronisation
du fichier et fermeture de la source, un renommage atomique le publie. Il n’y
a ni remplacement non atomique de secours ni reprise d’un fichier partiel.
Une annulation acceptée empêche toute activation ; l’ouverture SAF reçoit un
signal d’annulation et l’app tente de fermer la lecture en cours. Un fournisseur
bloqué peut retarder le retour et le nettoyage ; une activation déjà engagée
n’est pas annulée. Après arrêt forcé, le prochain lancement nettoie le fichier
partiel sans le promouvoir. Aucun chemin ni URI sélectionné n’est journalisé
ou conservé par l’app. Toutes les instances de l’écran observent le même état
dans le processus ; un arrêt hors rotation ne demande l’annulation que pour
l’instance qui a lancé l’import. Une erreur de vérification ne donne pas le
statut vérifié et permet de relancer le contrôle ou de retirer la copie privée.

Les tests JVM simulent notamment une empreinte erronée, une révocation d’accès
et le manque d’espace. Aucun téléphone ni émulateur n’a été utilisé pour cette
validation ; la recette SAF du Huawei avec le vrai poids et le comportement de
son fournisseur restent à vérifier.


## Recette M05 — traduction native hors ligne

1. Installer l’APK ARM64 et importer le **vrai** Hy-MT3 1.8B Q4_K_M selon la
   recette M04. Activer le mode avion et couper le Wi-Fi. Le bouton de traduction
   doit rester indisponible tant que le modèle privé n’est pas vérifié.
2. Saisir `В парке тихо. На скамейке лежит синяя книга.` puis toucher
   **Traduire sur CPU**. Vérifier l’apparition du texte au fil de la génération
   et une traduction française plausible, par exemple « Le parc est calme.
   Un livre bleu est posé sur le banc. » Ne pas exiger une chaîne identique.
3. Relever le modèle, la révision llama.cpp, le backend CPU, les deux comptages,
   le temps de chargement, le TTFT (début de l’inférence native jusqu’au premier
   token de sortie) et le débit après le premier token. En dessous de deux
   tokens, le débit est indiqué N/D ; sans token, le TTFT est également N/D.
   Séparer première exécution et relance ; noter la version EMUI et la durée.
4. Annuler pendant le chargement puis pendant une génération plus longue.
   Vérifier que l’interface reste utilisable, que la tâche se termine, puis
   qu’une nouvelle traduction et le retrait du modèle redeviennent possibles.
   Si la tâche finit avant l’action, noter le cas comme non exercé. Tester un
   texte assez long pour dépasser prompt + budget dans le contexte de 2 048 ;
   vérifier le diagnostic, sans réduire le texte en silence. Si le budget fixe
   de 256 tokens est atteint, le résultat est affiché comme incomplet.

Une seule session tient la copie vérifiée jusqu’à la fermeture du moteur.
Le service de premier plan exécute la traduction ; l’écran se contente
d’observer l’état de la tâche. Un `ON_STOP`, une fenêtre flottante ou une
rotation ne demandent plus l’annulation de la traduction (sans changement
pour l’import SAF). Le texte **soumis**, les fragments, le résultat et les
mesures restent en mémoire tant que le processus vit. Le brouillon non soumis
n’est pas sauvegardé. Une fin normale sans texte non blanc reste un échec.
Les tests JVM utilisent un pilote fictif ; le smoke JNI sur Linux utilise un
très petit GGUF synthétique non entraîné. Il vérifie l’annulation après le
premier fragment, entre deux appels à `llama_decode`, et la réutilisation de la
session, pas l’interruption d’un décodage déjà en cours. Ce smoke ne qualifie ni
l’ABI Android en exécution ni la qualité, le débit ou le chargement du vrai
modèle sur Huawei.

Pour le smoke JNI sur Linux avec JDK 17, CMake et un compilateur hôte :

```sh
cmake -S engine-llama/src/main/cpp -B /chemin/hors-depot/bq-jni-host -DCMAKE_BUILD_TYPE=Release
cmake --build /chemin/hors-depot/bq-jni-host --parallel 2 --target babel_quill_llama
bash scripts/smoke-jni-host.sh /chemin/hors-depot/bq-jni-host/libbabel_quill_llama.so
```

La recette Huawei avec le vrai poids reste à exécuter.


### Correctif #30 — progression et continuité (Huawei P60 Pro)

Le service est démarré uniquement par un geste de traduction sur un écran
visible. L’acceptation prend un bail sur le modèle vérifié avant de demander
le démarrage du service : un import déjà engagé garde la priorité, et un
retour du sélecteur SAF ou un retrait tardif ne peut plus modifier le modèle
réservé. Le moteur n’est créé qu’après promotion du service. Le bail est
libéré si le démarrage échoue ou est annulé ; après démarrage, il reste détenu
jusqu’à la fermeture effective du moteur. Si la demande de démarrage n’est pas
livrée dans les dix secondes, l’application signale l’échec et rend le modèle
disponible. Ce délai de récupération ne remplace pas le délai système de
promotion. Une commande d’un ancien travail ne peut arrêter ni une relance
ni une traduction en cours : le service utilise l’identifiant de traduction
et [`stopSelfResult(startId)`](https://developer.android.com/reference/android/app/Service#stopSelfResult(int)).

Le type [`specialUse`](https://developer.android.com/develop/background-work/services/fgs/service-types#special-use)
(API 34 à 36) décrit ce calcul continu demandé par l’utilisateur : le GGUF est
une entrée en lecture seule, sans synchronisation, transfert, transformation de
fichier ni traitement multimédia. API 31 à 33 : service de premier plan non typé.
Le [quota API 35+ de `dataSync`/`mediaProcessing`](https://developer.android.com/develop/background-work/services/fgs/timeout)
ne s’applique pas à ce type ; un arrêt transmis par Android est pris en charge.
En cas de distribution Google Play, déclarer et justifier ce type dans la Play
Console ; cela ne vaut pas approbation par Google Play.

La notification n’affiche que la phase et le nombre de tokens. Sur API 33+, le
bouton **Autoriser les notifications de progression** demande une permission
facultative. [Le refus ne bloque pas le service](https://developer.android.com/develop/ui/compose/notifications/notification-permission) ;
si le volet ne montre pas la notification, revenir dans l’app pour annuler.
Le service s’arrête après nettoyage et ne redémarre jamais seul. La tâche,
le texte en mémoire et ses métriques ne survivent pas à un arrêt forcé, à la
mort du processus ou à un redémarrage. Le GGUF déjà vérifié reste dans le
stockage privé et est revérifié au prochain lancement.
Aucun verrou CPU : écran verrouillé, Android ou EMUI peut suspendre ou arrêter
le calcul ; la présence du service ne garantit pas la cadence ni la survie
sous toutes les politiques batterie. Ne désactiver aucune protection.

1. Installer l’APK de la PR, vérifier le vrai GGUF et activer le mode avion.
   Saisir un passage fictif russe suffisamment long, dans la limite de contexte
   et avec un budget de sortie de 256 tokens. Noter la phase et le compteur.
   Vérifier la barre dès le démarrage : indéterminée sans mesure réelle, puis
   déterminée pour le **budget consommé**, pas pour le travail restant. Une
   traduction peut finir normalement avant 256 ; le statut reste distinct
   de la limite, de l’annulation et de l’erreur.
2. Pendant le calcul, ouvrir une autre app pendant **au moins 15 s**, revenir,
   puis essayer la fenêtre flottante/minimisée EMUI et la rotation (répéter la
   traduction au besoin). Vérifier que le texte partiel puis final et les
   métriques sont retrouvés sans repasser par le chargement ni recommencer.
   Essayer écran verrouillé puis déverrouillé ; noter suspension ou arrêt,
   le modèle de téléphone, l’API/EMUI et les timings observés.
3. Faire deux autres essais : annuler une fois dans l’app, puis depuis la
   notification (l’autoriser pour cet essai). Les fragments reçus restent en
   mémoire ; une nouvelle traduction et le retrait du modèle redeviennent
   possibles après fermeture effective. Essayer aussi sans autoriser la
   notification ; la traduction et l’annulation depuis l’écran doivent rester
   disponibles. Vérifier la disparition de la notification après la tâche.
4. Comparer temps de chargement, TTFT, débit et activité CPU/batterie (outil
   système ou `adb shell dumpsys batterystats org.babelquill.mobile`) sur des
   essais comparables avant/arrière-plan. Noter les cas terminés trop vite et
   les mesures impossibles, sans en déduire une validation.

**État de validation :** scénarios JVM (événements AndroidX Lifecycle,
livraison des commandes du service avec un Android simulé, réservation du
modèle et moteur lent fictif), manifeste APK et smoke JNI hôte. Ces tests
ne simulent pas la politique de tâches EMUI ni le tiroir de notifications ; la
recette sur Huawei avec la nouvelle version reste à exécuter.
