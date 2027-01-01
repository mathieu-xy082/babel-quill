# Babel Quill Mobile — Android

Le jalon M04 ajoute l’import et le retrait d’un modèle GGUF local à l’écran Compose.
L’application ne traduit pas encore et n’importe ni n’exporte de livres.
Le projet Gradle est indépendant de Python et de la CI desktop. `:app` contient
l’interface Android ; `:core` est un module Kotlin/JVM sans dépendance Android.
Le module natif `:engine-llama` sera créé lors de M05 : M04 n’ajoute ni JNI
propre au projet, ni moteur de traduction, ni poids GGUF, ni service Google Play.
Le seul binaire natif livré provient d’AndroidX Graphics Path, une dépendance
transitive de Compose. Voir le [choix des versions de l’ADR](../../docs/decisions/003-android-mobile.md#versions-de-départ).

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
sdkmanager --install 'cmdline-tools;19.0' 'platforms;android-36' 'build-tools;35.0.0' 'platform-tools'
cd mobile/android
./gradlew --no-daemon :core:test :app:lintDebug :app:assembleDebug
python3 -m unittest discover -s scripts -p 'test_apk_policy.py' -v
bash scripts/verify-debug-apk.sh
```

Le wrapper Gradle 8.13 vérifie la somme SHA-256 de sa distribution. AGP 8.11.1,
Kotlin et le plugin Compose Compiler 2.2.21, le BOM Compose 2025.10.01, les
Build Tools 35.0.0 et les API 31 (min) / 36 (compile et cible) sont épinglés dans
le [catalogue](gradle/libs.versions.toml). NDK r28c (28.2.13676358) et CMake
3.22.1 sont réservés au jalon natif ; ne pas les installer pour M04. `platform-tools`
sert à la recette appareil et n’entre pas dans la compilation.

Sortie : `app/build/outputs/apk/debug/app-debug.apk`. `verify-debug-apk.sh`
vérifie la signature, les métadonnées, la confidentialité et l’ABI
`arm64-v8a` seule et l’alignement ZIP et ELF à 16 Kio. Pour la vérification ELF,
utiliser `readelf` (GNU Binutils) ou définir `READELF` vers `llvm-readelf`.
Le contrôle de confidentialité utilise `apkanalyzer` (Command-line Tools 19.0)
et Python 3.11+ (bibliothèque standard, sans PDM ni dépendance applicative) sur le
manifeste et les règles compilés. La liste blanche autorise uniquement la
permission de niveau `signature` `org.babelquill.mobile.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`,
déclarée et demandée par AndroidX pour protéger ses receivers non exportés.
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
M04 ne stocke aucun ouvrage ni checkpoint. Lors de leur implémentation, garder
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
  message signalant l’absence de traduction.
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
son fournisseur restent à vérifier. Aucune inférence ne fait partie de M04.
