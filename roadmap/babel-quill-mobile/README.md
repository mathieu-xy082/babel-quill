# Babel Quill Mobile — Android hors ligne

**Objectif :** créer et ouvrir un EPUB 3 bilingue adaptable (format B : original puis traduction) depuis un texte court, sans ordinateur, compte, abonnement ni API distante après import du modèle. La cible de référence est le Huawei P60 Pro, avec Hy‑MT3 1.8B `Q4_K_M` sur CPU ARM64. Le [choix d’architecture et les versions](../../docs/decisions/003-android-mobile.md) sont documentés dans l’ADR ; ce jalon ne livre pas d’application Android. [Epic #6](https://github.com/mathieu-xy082/babel-quill/issues/6) · [Matrice et tests planifiés](../../docs/requirements_traceability.md#babel-quill-mobile).

## Parcours du MVP

1. Importer un TXT UTF-8 ou recevoir un texte partagé ; choisir les langues, le titre et, si connu, l’auteur. La source reste intacte.
2. Importer le GGUF officiel depuis les fichiers locaux ; afficher l’espace nécessaire, la progression et le résultat de la vérification. Pas de modèle embarqué ni de téléchargement automatique.
3. Normaliser et segmenter sans perte hors transformations tracées. Traduire sur CPU en premier plan ; montrer le nombre d’unités terminées et permettre de suspendre puis de reprendre après fermeture.
4. Exporter une fois toutes les unités validées et ouvrir l’EPUB dans un lecteur installé (Readest dans la recette de référence). L’app annonce des contrôles internes, pas une conformité EPUBCheck vérifiée sur le téléphone. Si aucun lecteur n’est disponible, l’export reste partageable.

Messages distincts pour fichier invalide, modèle absent/invalide, mémoire/espace insuffisants et export bloqué. Texte agrandi et navigation accessible ; interface FR/EN. Aucune permission de stockage large ni accès réseau requis pour P0. Le desktop reste le parcours éditorial complet. Le PDF natif et l’OCR, l’EPUB fixe ou avec DRM, iOS, les couleurs grammaticales, le rendu intégré, le modèle 7B et la publication Play Store automatique ne font pas partie du MVP.

## Jalons et critères de passage

Le mainteneur approuve chaque issue `agent:ready` après fusion des prérequis, selon le [workflow Hermes](../hermes-workflow/README.md). La PR du lot ne valide pas ses dépendants. Les tests Android à venir sont identifiés par exigence dans la [matrice](../../docs/requirements_traceability.md#babel-quill-mobile).

| Priorité / jalon | Issue | Dépendances à fusionner | Preuve attendue |
| --- | --- | --- | --- |
| P0 · M01 | [#7](https://github.com/mathieu-xy082/babel-quill/issues/7) — ADR et roadmap | — | Décisions sourcées, périmètre et tests traçables ; documentation seulement. |
| P0 · M02 | [#8](https://github.com/mathieu-xy082/babel-quill/issues/8) — socle Android | #7 | APK debug ARM64, tests JVM/lint et CI Android indépendante de la CI desktop. |
| P0 · M03 | [#9](https://github.com/mathieu-xy082/babel-quill/issues/9) — contrat portable | #7, #8 | Fixtures communes Python/JVM ; versions, prompts et écarts desktop/mobile explicites. |
| P0 · M04 | [#10](https://github.com/mathieu-xy082/babel-quill/issues/10) — import GGUF | #8, #9 | Taille et empreinte contrôlées ; ancien modèle préservé après échec. |
| P0 · M05 | [#11](https://github.com/mathieu-xy082/babel-quill/issues/11) — CPU/JNI | #8, #9, #10 | Compilation ARM64, cycle de vie testé et chargement du GGUF en mode avion sur appareil. |
| P0 · M06 | [#12](https://github.com/mathieu-xy082/babel-quill/issues/12) — TXT/segmentation | #9, #11 | Couverture exacte, NFC et provenance ; erreurs bornées et tests Unicode. |
| P0 · M07 | [#13](https://github.com/mathieu-xy082/babel-quill/issues/13) — reprise | #11, #12 | Tests avec interruptions et checkpoints ; pas de doublon après relance. |
| P0 · M08 | [#14](https://github.com/mathieu-xy082/babel-quill/issues/14) — EPUB format B | #9, #12, #13 | Deux EPUB synthétiques dont un cas RTL passent EPUBCheck hôte ; export incomplet bloqué, publication privée atomique et copie SAF sans écraser un export existant. |
| P0 · M09 | [#15](https://github.com/mathieu-xy082/babel-quill/issues/15) — parcours UI | #10, #13, #14 | UI testée avec faux moteur ; ouverture dans un lecteur Android vérifiée séparément. |
| P0 · M10 | [#16](https://github.com/mathieu-xy082/babel-quill/issues/16) — mesures | #11, #13, #14, #15 | Harnais reproductible ; mesures physiques séparées et sans données privées. |
| P0 · M11 | [#17](https://github.com/mathieu-xy082/babel-quill/issues/17) — alpha | #15, #16 | APK exercé par le mainteneur sur Huawei ; EPUB produit sur téléphone contrôlé par EPUBCheck externe. |
| P1 · M12 | [#18](https://github.com/mathieu-xy082/babel-quill/issues/18) — téléchargement consenti | #10, #15, #17 | Tests HTTP simulés ; modèle vérifié et app toujours utilisable en mode avion. |
| P1 · M13 | [#19](https://github.com/mathieu-xy082/babel-quill/issues/19) — import EPUB adaptable sans DRM | #12, #14, #15, #17 | Fixtures de validité et de refus, provenance, contrôles EPUBCheck et parité ciblée. |
| P1 · M14 | [#20](https://github.com/mathieu-xy082/babel-quill/issues/20) — accélération optionnelle | #11, #16, #17 | Mesures comparables, détection et repli CPU ; pas d’activation sans bénéfice mesuré. |

## Preuves disponibles et limites

L’[epic #6](https://github.com/mathieu-xy082/babel-quill/issues/6) rapporte un **essai exploratoire PocketPal AI**, le 26 décembre 2026, sur Huawei P60 Pro : même famille de GGUF, extrait russe fictif vers le français, contexte de 2 048 tokens. Deux essais CPU ont donné 14,21 et 13,78 tokens/s (2,860 et 7,708 s avant le premier token). Le réglage OpenCL a donné 6,75 tokens/s (8,289 s), sans confirmation du backend effectivement utilisé. Le chargement Hexagon n’a pas donné de mesure exploitable. Le [signalement PocketPal](https://github.com/a-ghorbani/pocketpal-ai/issues/960) concerne un autre appareil/SoC et n’établit pas la cause du comportement sur le Huawei. Le résultat ne mesure ni la fidélité sur un corpus, ni la RAM, ni la chauffe soutenue, ni le mode avion de Babel Quill, ni l’intégration JNI. Les [mesures desktop](../local-translation-model-selection/measurements.md) ont servi de contexte, pas de banc comparatif mobile.

La qualification P0 utilise le CPU en mode avion : texte court (au moins trois répétitions), puis cas d’environ 500 et 5 000 mots, reprise après arrêt, ouverture Readest et EPUBCheck sur ordinateur. Relever modèle, build, backend effectif, couple, paramètres de génération, durée, TTFT, débit, mémoire et conditions thermiques ; indiquer les mesures indisponibles. Le backlog propose ≥ 10 tokens/s soutenus comme objectif à confirmer, pas comme garantie ; budgets mémoire/temps seront fixés sur mesures. Zéro unité perdue ou dupliquée est un invariant fonctionnel. Fixtures synthétiques ou sous licence compatible uniquement ; pas de poids, ouvrages, secrets ni sorties privées en Git/CI.
