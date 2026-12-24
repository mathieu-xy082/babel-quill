# Étude concurrentielle et stratégie produit

**Date de référence : 8 décembre 2026.** Ce document reprend les neuf sections de l’analyse présentée dans notre conversation ChatGPT, en complément de la [roadmap opérationnelle](README.md). Les fonctionnalités des concurrents, leurs statistiques GitHub et leurs offres tarifaires correspondent à cette analyse datée ; elles n'ont pas fait l’objet d’une nouvelle vérification ni d'essais comparatifs pour cette transcription. Les propositions de positionnement et de nom ne sont pas des décisions validées.

## 1. État du projet au moment de l’étude

Le dépôt [ruslit-bilingual](https://github.com/mathieu-xy082/ruslit-bilingual), dans son état 0.3.0 sur main (b5dc15c9487f681817682f15facb5db02f092558), contient :

- Un pipeline d'extraction, de normalisation et de segmentation (PDF/TXT et OCR russe).
- Un générateur EPUB 3 avec des passages originaux et traduits alternés.
- Un moteur de traduction locale reposant sur llama.cpp.
- Des mécanismes de sélection automatique des modèles selon les ressources matérielles.
- Un banc d'essai de traduction et un système de constitution de corpus de référence.
- Des tests unitaires, d'intégration et de bout en bout.
- Une matrice de traçabilité des exigences fonctionnelles.
- Des aides pédagogiques facultatives, dont la coloration des cas grammaticaux russes.

Les branches relatives à la sélection des modèles locaux et à la révision des traductions illustrent l'évolution vers un moteur de production éditoriale bilingue. Le multilingue générique reste en cours de développement. Voir le [changelog](../../CHANGELOG.md), le [guide utilisateur](../../docs/user_guide.md) et la [matrice de traçabilité](../../docs/requirements_traceability.md).

## 2. Les principaux concurrents open source

| Projet | Création | Licence | Étoiles GitHub au 08/12/2026 |
| --- | --- | --- | ---: |
| [Bilingual Book Maker](https://github.com/yihong0618/bilingual_book_maker) | Mars 2023 | MIT | 9 987 |
| [Ebook Translator — plugin Calibre](https://github.com/bookfere/ebook-translator-calibre-plugin) | Mars 2023 | GPL-3.0 | 2 706 |
| [TranslateBooksWithLLMs](https://github.com/hydropix/TranslateBooksWithLLMs) | Mai 2025 | AGPL-3.0 | 2 675 |
| [OOMOL EPUB Translator](https://github.com/oomol-lab/epub-translator) | Juillet 2025 | MIT | 891 |
| [Tolmach](https://github.com/KazKozDev/book-translator) | Décembre 2024 | AGPL-3.0 | 142 |

**Bilingual Book Maker.** Concurrent historique direct : génération de livres bilingues, traduction locale via Ollama, PDF, gestion du contexte et reprise après interruption.

**Ebook Translator pour Calibre.** Intégration dans Calibre, plusieurs moteurs et langues, conservation facultative des paragraphes originaux. Son principal avantage est l'accès à la communauté Calibre.

**TranslateBooksWithLLMs.** Application avec interface graphique, traduction locale ou distante, EPUB, PDF, FB2, DOCX, glossaires automatiques, extraction du style littéraire et reprise. Concurrent fonctionnel particulièrement sérieux.

**OOMOL EPUB Translator.** Bibliothèque Python consacrée à la traduction d'EPUB, préservation du formatage, plusieurs rendus bilingues, et possibilité d'employer des modèles distincts pour la traduction et la reconstruction.

**Tolmach.** Traduction littéraire multipasse, glossaire global, révision, vérification et interface de correction. La configuration minimale recommandée repérée dans l'analyse reposait sur des modèles de 12B et 31B, plus gourmands que les nôtres. L'export à passages alternés n'a pas été confirmé.

Les étoiles témoignent de l'intérêt de la communauté, et ne mesurent ni les utilisateurs actifs ni les ventes. Les licences du code ne valent pas autorisation de réutilisation des poids, jeux de données ou œuvres ; vérifier chaque licence avant toute intégration.

## 3. Les produits commerciaux

| Produit | EPUB bilingue alterné selon l'analyse | Modèle économique observé |
| --- | --- | --- |
| [Easy Book Translation](https://easybooktranslation.com/) | Oui | À partir de 0,99 USD/livre ou 9,90 USD/mois |
| [DuoText](https://duotext.io/bilingual-epub/) | Oui | 3,49 USD pour 200 pages, ou abonnement dès 5,99 USD/mois |
| [Immersive Translate](https://immersivetranslate.com/en/docs/features/epub/) | Oui | Freemium |
| [BilingualText](https://bilingualtext.com/) | Oui | Service en ligne |
| [DualBook](https://dualbook.net/) | Oui | Aperçu gratuit, traduction intégrale payante |
| [Palingo](https://palingo.pro/) | Oui | Service en ligne |
| [EPUB Translator — Corotata](https://corotata.com/apps/epub-translator/en/) | Oui | Application iPhone, iPad et Mac |

Easy Book Translation mérite une étude approfondie : glossaire automatique, correction manuelle des paragraphes et reprise après interruption. Son exemple commercial d'une traduction intégrale d'*Orgueil et Préjugés* à 7,37 USD donne un point de comparaison, pas un prix moyen du marché.

Ces tarifs sont des indications relevées lors de l'analyse du 8 décembre et restent à revérifier avant toute décision commerciale. Le marché est existant, mais ni son volume ni les revenus des acteurs n'ont été estimés.

## 4. Comparaison fonctionnelle avec notre projet

Légende : Oui = fonctionnalité identifiée dans l'analyse ; ? = non confirmée (ne signifie pas absente) ; — = non applicable ; À faire / En cours = état de notre projet au moment de l'analyse.

| Fonctionnalité | Ruslit | Book Maker | Calibre Translator | TranslateBooksWithLLMs | Easy Book Translation |
| --- | --- | --- | --- | --- | --- |
| EPUB à paragraphes alternés | Oui | Oui | Oui | Oui | Oui |
| Import PDF | Oui | Oui | Via Calibre | Oui | Oui |
| Import EPUB | À faire | Oui | Oui | Oui | Oui |
| Traduction hors ligne | Oui | Oui | Selon moteur | Oui | Non |
| Sans abonnement obligatoire | Oui | Oui | Oui | Oui | Oui |
| Multilingue générique | En cours | Oui | Oui | Oui | Oui |
| Glossaire terminologique | Oui | Oui | Partiel | Oui | Oui |
| Reprise après interruption | Oui | Oui | Oui | Oui | Oui |
| Sélection automatique du modèle selon la VRAM | Oui | ? | ? | ? | — |
| Répartition CPU/GPU pilotée par l'application | Oui | ? | ? | ? | — |
| Validation EPUBCheck intégrée | Oui | ? | ? | ? | ? |
| Corpus de référence littéraire | Oui | ? | ? | ? | ? |
| Traçabilité exigences-tests | Oui | ? | ? | ? | ? |
| Coloration des cas grammaticaux russes | Oui (annotations) | ? | ? | ? | ? |
| Interface graphique | À faire | CLI | Oui | Oui | Oui |

Sans abonnement ne signifie pas gratuit : certains services facturent chaque livre ou des appels API. La génération bilingue et la traduction locale sont déjà proposées par des concurrents. L'originalité éventuelle réside dans leur combinaison avec l'optimisation matérielle, le contrôle éditorial et la pédagogie ; elle doit encore être démontrée.

## 5. Notre principal avantage potentiel : l'optimisation matérielle

Source interne : [mesures Hy-MT3](../local-translation-model-selection/measurements.md), RTX 500 Ada Laptop, 4 094 Mio de VRAM, Intel Core Ultra 7 165H, 8 décembre 2026.

| Indicateur | Hy-MT3 1.8B Q4_K_M | Hy-MT3 7B Q4_K_M hybride |
| --- | ---: | ---: |
| Couches GPU (profils de référence) | 33/33 | 11/33 |
| Générations complètes | 1 808/1 808 | 1 808/1 808 |
| Troncatures, sorties vides, erreurs HTTP | 0 | 0 |
| chrF2 sur le corpus complet | 58,25 | 61,94 |
| Termes prescrits retrouvés automatiquement | 1 490/1 523 | 1 493/1 523 |
| Passages versifiés conservant le nombre de lignes | 5/5 | 5/5 |
| Passages avec au moins une erreur majeure (relecture de 72 unités) | 18/72 | 6/72 |
| Taux estimé pondéré de passages avec erreur majeure | 25,1 % | 8,3 % |
| Débit médian sur le pilote à un créneau (tokens/s) | 67,4 | 7,9 |

Le pic VRAM du processus 7B a atteint **2 230 Mio** sur le corpus complet, sous le budget de 2 500 Mo (environ 2 384 Mio). Le run 7B a duré 5 h 32 min 24 s, chargement compris. L'exécution hybride permet d'utiliser un modèle plus grand sans imposer un GPU haut de gamme ; elle est sensiblement plus lente.

La réduction estimée du taux de passages avec erreur majeure est d'un facteur proche de trois. Il s'agit d'une relecture appariée de 72 unités, avec une seule relecture assistée, non validée indépendamment. Les exécutions complètes ont utilisé des nombres de créneaux différents (1.8B : trois ; 7B : un). Le pilote à un créneau par modèle est la comparaison directe des débits. Ne pas généraliser à d'autres langues ou ouvrages sans nouveaux benchmarks. Les chiffres mesurent le processus, pas toute la consommation de VRAM du système.

Objectif produit : sélection et répartition automatiques des modèles, arbitrage explicite vitesse/qualité, profil contraint à 2 500 Mo et repli CPU, avec reprise fiable et diagnostics.

## 6. Le marché sur lequel positionner notre projet

| Segment | Besoin | Proposition de valeur à tester |
| --- | --- | --- |
| Apprentissage des langues | Lire des œuvres authentiques dès A2–B1 | Traduction immédiate, passages alternés et aides grammaticales |
| Passionnés de littérature | Accéder aux ouvrages sans édition bilingue ou traduction satisfaisante | Édition numérique personnalisée |
| Confidentialité | Manuscrits et documents non publiés ou sensibles | Traduction locale, sans transmission obligatoire au cloud |
| Édition et enseignement | Produire et corriger des supports contrôlables et reproductibles | Pipeline éditorial, révision, validation et traçabilité |

L'apprentissage des langues est l'hypothèse de segment initial privilégiée ; elle doit être confrontée à de vrais utilisateurs.

### Extensions pédagogiques envisagées

| Langue étudiée | Aides possibles |
| --- | --- |
| Russe | Coloration des cas, accents toniques, aspects verbaux |
| Allemand | Cas grammaticaux, genre des substantifs |
| Chinois | Pinyin, segmentation lexicale |
| Japonais | Furigana, niveaux JLPT |
| Arabe | Voyelles courtes, racines lexicales |
| Anglais | Verbes à particule, expressions idiomatiques |
| Français | Genres, conjugaisons, accords |

Ces fonctionnalités sont des pistes, non un engagement de livraison. Les annotations doivent rester facultatives et ne pas altérer le texte source.

## 7. Les fonctionnalités à prioriser

| Priorité | Fonctionnalité | Intérêt stratégique |
| --- | --- | --- |
| P0 | Internationalisation du pipeline | Fondamental |
| P0 | Import EPUB natif avec conservation de la structure | Fondamental |
| P0 | Traduction locale entièrement automatisée | Fondamental |
| P1 | Interface graphique intuitive | Très élevé |
| P1 | Installation simplifiée et téléchargement automatique des modèles | Très élevé |
| P1 | Révision littéraire locale multipasse | Très élevé |
| P1 | Benchmark multilingue et multimodèle | Très élevé |
| P2 | Système d'enrichissement grammatical par langue | Différenciant |
| P2 | Plugin Calibre | Accès à une communauté existante |
| P2 | Alignement de deux éditions monolingues existantes | Différenciant |
| P3 | Génération d'audiolivres bilingues par TTS locale | Extension intéressante |

L'alignement d'éditions existantes permettrait de réutiliser une traduction littéraire humaine lorsqu'elle est disponible et que son traitement est autorisé, sans imposer une retraduction. [Bilingual EPUB Creator](https://github.com/auroflow/bilingual-epub) travaille déjà sur l'alignement hors ligne.

La [roadmap opérationnelle](README.md#priorités-fonctionnelles) contient les critères d'acceptation et les jalons M0–M4. Elle reste la référence pour les branches d'implémentation et la traçabilité des exigences.

## 8. Faut-il renommer notre projet ?

ruslit-bilingual devient restrictif à mesure que le projet se généralise à d'autres langues.

| Nom proposé | Positionnement |
| --- | --- |
| PolyLit | Littérature multilingue |
| BabelPress | Chaîne de production éditoriale |
| LinguaPress | Édition numérique multilingue |
| ParallelLit | Littérature en textes parallèles |
| PolyglotForge | Fabrication d'ouvrages multilingues |
| LinguaForge | Plateforme linguistique extensible |
| ParallelReads | Lecture bilingue |

PolyLit et BabelPress étaient les préférences initiales de l'assistant, non des choix arrêtés.

**Complément de la discussion suivante : BabelForge.** Proposition de Mathieu, associant la diversité linguistique à la fabrication éditoriale. L'analyse suivante a signalé un risque d'antériorité dans le même secteur, notamment [Foundby](https://foundby.kr/en). BabelSmith, PolyLitForge, LexiForge, ParallelForge, BabelQuill, BabelFoundry et LitForge sont des variantes à examiner. Aucun nom, domaine, marque INPI/EUIPO ou identifiant de paquet n'est confirmé disponible. Effectuer une recherche d'antériorité avant tout renommage.

### Description internationale proposée

> An autonomous, privacy-first multilingual publishing engine for creating bilingual EPUB 3 books using local AI translation, literary refinement and language-learning annotations. Optimized for consumer hardware.

Cette description exprime la cible produit, et non la disponibilité actuelle de toutes les fonctions.

## 9. Évaluation du potentiel du projet

Le marché existe et il est concurrentiel. Le projet ne doit pas se réduire à un traducteur EPUB supplémentaire. L'hypothèse de positionnement est celle d'un **atelier d'édition bilingue intelligent, autonome et pédagogique, optimisé pour des ordinateurs personnels ordinaires**.

### Promesse produit envisagée

> Any book. Any language.  
> Your computer. Your library.  
> No cloud required. No subscription required.

Cette signature est une ambition marketing : limiter les affirmations publiques aux formats, langues, modèles et configurations effectivement pris en charge, et aux contenus que l'utilisateur est autorisé à traiter.

### Validation avant commercialisation

- Installer et tester les concurrents prioritaires sur un même corpus autorisé, avec des critères communs : intégrité du texte, qualité littéraire, temps de traitement, VRAM/RAM, installation, rendu sur liseuse, coût et fonctionnement hors ligne.
- Confronter les quatre segments aux usages réels ; mesurer le confort de lecture, la valeur des annotations et la disposition à payer.
- Évaluer les coûts de maintenance, les licences des dépendances et des modèles, les options de distribution et de support.
- Conserver les œuvres protégées hors du dépôt, ne jamais contourner les DRM, et vérifier les droits de traduction, reproduction et distribution avant tout usage commercial.

L'analyse ne repose pas sur des tests exécutés des concurrents, des chiffres de revenus, une étude de marché représentative ou une évaluation indépendante de la qualité. Le potentiel commercial reste donc à valider. Une ouverture future du moteur logiciel peut être étudiée séparément de la bibliothèque et des textes protégés ; aucune décision de licence ou de visibilité n'est prise ici.
