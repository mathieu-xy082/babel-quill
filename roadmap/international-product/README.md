# Feuille de route internationale — édition bilingue autonome

L’audit de la branche `roadmap/international-product` prend pour base la v0.5.0 de `main` (`1f3db74`).

L’étude du 8 décembre 2026 conserve le comparatif fonctionnel, les offres commerciales, les mesures matérielles et les hypothèses de marché de la discussion initiale. [Analyse concurrentielle et stratégie produit](market-analysis.md)

Le jalon M0 documente les hypothèses russe–français de la v0.5.0 et fixe les périmètres et critères de validation des trois branches P0. [Audit M0](audit-m0.md) · [Décision sur les langues et les profils](../../docs/decisions/002-language-profiles.md)

## Vision et positionnement

Faire évoluer Babel Quill vers un atelier d’édition bilingue multilingue, autonome, confidentiel et pédagogique, optimisé pour des ordinateurs personnels ordinaires. Le format de référence est l’EPUB 3 reflowable, où chaque passage original est suivi de sa traduction, avec séparation visuelle et métadonnées linguistiques. La traduction locale est le parcours privilégié. Les services distants sont facultatifs et soumis à autorisation explicite.

Les publics à explorer sont les apprenants de langues, les lecteurs d’œuvres étrangères, les utilisateurs de documents confidentiels, les enseignants, les traducteurs et les petits éditeurs.

## État de départ

La v0.5.0 fournit l’import PDF/TXT, l’OCR russe, la segmentation et les corrections éditoriales, l’export EPUB 3 alterné validé par EPUBCheck et un installateur Ubuntu. La traduction locale Hy‑MT3 via llama.cpp dispose déjà d’une reprise, d’un glossaire et d’une sélection de modèle selon les ressources CPU/GPU. Les alertes et la relecture locale ciblée du russe–français sont disponibles depuis la v0.4.0. Les prompts, les métadonnées et plusieurs règles du pipeline portent encore les hypothèses de ce couple. [Guide utilisateur](../../docs/user_guide.md) · [Changelog](../../CHANGELOG.md) · [Audit du pipeline](audit-m0.md#hypothèses-relevées)

Les mesures internes sur 1 808 unités russes–françaises donnent chrF2 58,25 (1.8B) et 61,94 (7B hybride), avec un pic VRAM de 2 230 Mio pour le 7B. La relecture appariée de 72 unités estime les passages avec erreur majeure à 25,1 % et 8,3 % respectivement. Ces résultats ne sont pas une validation indépendante ni multilingue ; ne pas les généraliser. Le plafond de 2 500 Mo (2 384 Mio) demeure la cible de référence du profil contraint, à distinguer d’une garantie matérielle universelle.

## État du plan

Le socle P0 est livré dans les versions 0.6.0 à 0.8.0. Les langues sont configurables, l’import EPUB natif est disponible et la première passe locale couvre le catalogue Hy‑MT3. La branche d’interface graphique a livré le prototype du concept B et ses paquets de validation. Les recettes des paquets natifs et l’essai d’usage constituent la suite immédiate. [Changelog](../../CHANGELOG.md) · [Jalon interface graphique](../graphical-interface/README.md#points-restants)

## Priorités fonctionnelles

| Priorité | Axe | Résultat et critères d’acceptation proposés |
| --- | --- | --- |
| P0 | Internationalisation du pipeline | Langues source/cible configurables avec tags BCP 47 ; règles d’OCR, segmentation, normalisation et prompts par langue ; métadonnées et attributs de langue corrects dans l’EPUB. Tests de non-régression russe–français et corpus synthétiques pour au moins deux autres paires, dont un script non latin. |
| P0 | Import EPUB natif | Lecture des EPUB sans DRM en respectant OPF, spine, navigation, paragraphes, dialogues, emphases, notes, liens et images autorisées ; conservation de l’ordre et provenance ; erreurs explicites pour les éléments non pris en charge ; fixtures EPUB synthétiques et tests d’intégrité/export. |
| P0 | Traduction locale automatisée | Consolider le chemin existant de bout en bout pour plusieurs langues, détection des capacités, choix du modèle, repli CPU, reprise et diagnostic d’OOM ; vérifier l’absence de trafic externe une fois les ressources installées ; conserver le budget mémoire configurable et la traçabilité des poids. |
| P1 | Interface graphique intuitive | Import, choix des langues, suivi du profil local, progression, arrêt et reprise, export et ouverture de l’EPUB. Évaluer le choix manuel du profil et l’aperçu intégré lors de l’essai d’usage. L’interface réutilise le moteur et la recette automatisée s’exécute sur des œuvres fictives. |
| P1 | Installation simplifiée et modèles | Étendre l’installateur Ubuntu existant. Vérifier les licences, la reprise des téléchargements et l’installation à partir de ressources déjà disponibles hors ligne. Conserver le refus des fichiers dont l’empreinte SHA‑256 est incorrecte. |
| P1 | Révision littéraire locale multipasse | Étendre les passes existantes de première traduction, de relecture ciblée et de vérification. Évaluer la révision stylistique et l’harmonisation sur les couples retenus. Conserver l’historique, les corrections approuvées, les identifiants et les alertes. Comparer les gains à une première passe seule. |
| P1 | Benchmark multilingue et multimodèle | Corpus légal et versionné, splits fixes, chrF/COMET si pertinents, relecture bilingue, débit, mémoire, troncatures, omissions et terminologie ; évaluer à réglages documentés, sans prétendre qu’un score suffit à valider la fidélité littéraire. |
| P2 | Enrichissement pédagogique par langue | Interface de modules facultatifs ; russe (cas, accents, aspects), allemand (cas, genre), chinois (segmentation, pinyin), japonais (furigana), arabe (voyelles, racines), anglais (expressions), français (accords) comme pistes ; conserver le texte canonique et vérifier les modes avec/sans annotations. |
| P2 | Plugin Calibre | Intégrer le moteur via une API/CLI stable sans dupliquer sa logique ; import/export, choix des langues, traitement local, gestion des erreurs ; tester avec un livre synthétique. |
| P2 | Alignement de deux éditions existantes | Importer deux textes autorisés, aligner les passages 1:1 et n:m, signaler les écarts et permettre une correction manuelle ; aucun texte perdu silencieusement ; générer l’EPUB alterné sans retraduction. |
| P3 | Audiolivres bilingues TTS locale | Étudier des voix locales et les licences ; alterner les langues et conserver les correspondances avec les unités éditoriales ; démonstrateur sur corpus synthétique, sans dépendance obligatoire pour le pipeline EPUB. |

Les priorités représentent des axes produit, pas des exigences déjà satisfaites. Les critères ci-dessus sont des propositions à affiner avant implémentation.

## Jalons et dépendances

1. **M0 — audit internationalisation.** L’inventaire et la décision sur les profils sont documentés. Les critères de reprise des données v1 et les tests de bout en bout sont précisés dans l’audit. [Audit et plan P0](audit-m0.md)
2. **M1 — socle P0 livré.** `feat/language-profiles` a fourni le socle à `feat/epub-import` et à `feat/multilingual-local-translation`. Les recettes couvrent de nouvelles paires et le cas historique. [Périmètres et critères des trois branches](audit-m0.md#branches-p0)
3. **M2 — qualité et accessibilité P1 en cours.** Finaliser la qualification de l’interface de bureau et des paquets. Les évaluations de qualité et l’installation restent des axes de travail propres au P1.
4. **M3 — différenciation P2** : alignement d’éditions existantes, modules pédagogiques et intégration Calibre.
5. **M4 — exploration P3** : évaluer la TTS locale ; ne l’industrialiser qu’après validation des usages principaux.

## Concurrence et validation produit

Concurrents à étudier en priorité (fonctionnalités documentées, non testées comparativement) :

- [Bilingual Book Maker](https://github.com/yihong0618/bilingual_book_maker) — génération bilingue, moteurs locaux et distants.
- [Ebook Translator pour Calibre](https://github.com/bookfere/ebook-translator-calibre-plugin) — intégration dans l’écosystème Calibre.
- [TranslateBooksWithLLMs](https://github.com/hydropix/TranslateBooksWithLLMs) — GUI et traduction de livres par LLM.
- [OOMOL EPUB Translator](https://github.com/oomol-lab/epub-translator) — traduction et mise en forme EPUB.
- [Tolmach](https://github.com/KazKozDev/book-translator) — traduction littéraire multipasse.
- [Bilingual EPUB Creator](https://github.com/auroflow/bilingual-epub) — alignement d’éditions existantes.
- [Easy Book Translation](https://easybooktranslation.com/), [DuoText](https://duotext.io/bilingual-epub/), [Immersive Translate](https://immersivetranslate.com/en/docs/features/epub/) — offres commerciales à comparer.

La génération de livres alternés et la traduction hors ligne ne sont pas inédites. Évaluer la différenciation sur le matériel modeste, la confidentialité, l’intégrité éditoriale, la pédagogie et la qualité mesurée. Tester les concurrents sur des œuvres du domaine public et comparer les parcours, les temps de traitement, les coûts et le rendu. Ne pas inférer les utilisateurs actifs à partir des étoiles GitHub ni affirmer l’absence de fonctions non vérifiées.

## Règles d’ingénierie et validation

- Conserver les identifiants d’exigences existants ; créer des identifiants stables pour les nouvelles exigences et compléter `docs/requirements_traceability.md` dans les branches d’implémentation.
- Associer chaque comportement déterministe à des tests unitaires ; compléter par intégration, E2E, EPUBCheck, essais sur matériel réel et relecture humaine selon le type d’exigence.
- Respecter AGENTS.md : Python 3.12+, PDM, Ruff, mypy et pytest. Ne pas introduire de régressions dans le cas russe–français.
- Vérifier manuellement le rendu dans Thorium, Foliate et Readest (langues, italique, notes, navigation, redimensionnement, écrans en niveaux de gris).
- Aucune œuvre protégée, traduction intégrale, clé API ou poids de modèle dans Git. Utiliser des fixtures synthétiques ou autorisées. Vérifier les licences des modèles et dépendances avant redistribution.
- Garder les espaces de travail, les œuvres et les traductions dans les dossiers locaux ignorés par Git. Traiter les décisions de licence et de diffusion commerciale dans un chantier dédié.

## Plans d’implémentation

Les branches d’implémentation détaillent les travaux, leurs résultats et les critères de validation. [Plans de travail par branche](../README.md)
