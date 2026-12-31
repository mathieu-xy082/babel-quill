# Babel Quill Mobile — Android

M02 livre un écran de démarrage Compose, sans traduction, import ni export.
Le projet Gradle est indépendant de Python et de la CI desktop. `:app` contient
l’interface Android ; `:core` est un module Kotlin/JVM sans dépendance Android.
Le module natif `:engine-llama` sera créé lors de M05 : M02 n’ajoute ni JNI
propre au projet, ni moteur de traduction, ni poids GGUF, ni service Google Play.
Le seul binaire natif livré provient d’AndroidX Graphics Path, une dépendance
transitive de Compose. Voir le [choix des versions de l’ADR](../../docs/decisions/003-android-mobile.md#versions-de-départ).

## Construire et vérifier

Installer un JDK 17 et les [outils en ligne de commande du SDK Android](https://developer.android.com/tools/sdkmanager).
Configurer `JAVA_HOME`, `ANDROID_HOME` et le `PATH` pour accéder à `sdkmanager`
et `adb`. Le SDK peut être partagé avec Android Studio mais doit rester hors Git.
Accepter les licences du SDK sur la machine de build avant la première installation.

Depuis un clone propre, sous Linux/macOS (sous Windows, remplacer `./gradlew` par
`gradlew.bat` dans `cmd.exe` et utiliser les Platform Tools Windows) :

```sh
sdkmanager --licenses
sdkmanager --install 'platforms;android-36' 'build-tools;35.0.0' 'platform-tools'
cd mobile/android
./gradlew --no-daemon :core:test :app:lintDebug :app:assembleDebug
bash scripts/verify-debug-apk.sh
```

Le wrapper Gradle 8.13 vérifie la somme SHA-256 de sa distribution. AGP 8.11.1,
Kotlin et le plugin Compose Compiler 2.2.21, le BOM Compose 2025.10.01, les
Build Tools 35.0.0 et les API 31 (min) / 36 (compile et cible) sont épinglés dans
le [catalogue](gradle/libs.versions.toml). NDK r28c (28.2.13676358) et CMake
3.22.1 sont réservés au jalon natif ; ne pas les installer pour M02. `platform-tools`
sert à la recette appareil et n’entre pas dans la compilation.

Sortie : `app/build/outputs/apk/debug/app-debug.apk`. `verify-debug-apk.sh`
vérifie la signature, les métadonnées et les permissions de l’APK, l’ABI
`arm64-v8a` seule et l’alignement ZIP et ELF à 16 Kio. Pour la vérification ELF,
utiliser `readelf` (GNU Binutils) ou définir `READELF` vers `llvm-readelf`.
Le script affiche la taille et écrit l’empreinte à côté de l’APK. Les commandes
permettent de reconstruire le projet depuis ses sources et versions épinglées ;
le résultat n’est pas promis identique octet pour octet entre machines,
notamment à cause de la clé debug locale.

Validation de référence sur VPS Linux x86_64 (2 vCPU, 7,8 Gio de RAM, 42 Gio
libres au départ) : Temurin 17, SDK 36 et Build Tools 35.0.0, cinq tests JVM
réussis et APK local de 25 796 513 octets (≈ 24,6 Mio). Le lint n’a signalé
aucune erreur ; les avertissements concernent les mises à jour des dépendances
et le ciblage ARM64 uniquement, voulu par l’ADR. Le build debug conserve la
bibliothèque AndroidX précompilée sans la dépouiller de ses symboles (pas de NDK).

Le workflow **Android** se déclenche sur les changements dans `mobile/android/`
ou dans son propre YAML, et peut être lancé manuellement. Il n’est pas un check
requis sur `main`. Les autres workflows ne sont pas modifiés. Le job Android
publie l’artefact `babel-quill-android-debug` avec son fichier `.sha256` pour
14 jours. Pour une PR, choisir le run vert correspondant à son dernier commit :

```sh
gh run download RUN_ID --repo mathieu-xy082/babel-quill --name babel-quill-android-debug
sha256sum -c app-debug.apk.sha256
```

## Recette sur le Huawei P60 Pro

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
3. Vérifier que « Babel Quill Mobile » s’affiche comme titre, suivi du message
   signalant l’absence de traduction. Refaire le démarrage en mode avion ;
   vérifier qu’aucun compte ni service Google n’est demandé. Avec le lecteur
   d’écran installé (par ex. TalkBack), vérifier l’annonce du titre et du texte
   sans doublon ; agrandir la police et vérifier que le contenu reste lisible
   et défilable. Désactiver le débogage USB après la recette si inutile.

Le VPS n’a pas `/dev/kvm`. Aucun émulateur ni téléphone n’est requis par la CI ;
il n’y a pas de test instrumenté en M02 et la recette physique reste à exécuter.
La compilation et la validation statique ne qualifient pas le firmware réel.
