# Étude concurrentielle et stratégie produit

**Babel Quill au 25 décembre 2026, en préparation de la v0.9.0.** Les fonctionnalités, les étoiles GitHub et les tarifs des concurrents proviennent du relevé du 8 décembre 2026. Leur vérification et les essais comparatifs figurent dans le programme de validation produit. [Roadmap opérationnelle](README.md)

## 1. État du projet

Le dépôt public a pris le nom Babel Quill à la v0.5.0. Les versions 0.6.0 à 0.8.0 ont livré le socle multilingue et la branche de préparation de la v0.9.0 ajoute le parcours de bureau. [Dépôt Babel Quill](https://github.com/mathieu-xy082/babel-quill)

- **Édition bilingue.** Importer des PDF, des TXT ou des EPUB 3 à mise en page adaptable et sans DRM. Exporter un EPUB 3 avec des passages alternés et le vérifier avec EPUBCheck. Des annotations facultatives permettent de colorer les cas grammaticaux russes.
- **Traduction locale.** Choisir la paire dans les 102 langues et variantes d’écriture communes aux modèles Hy‑MT3 1.8B et 7B. Babel Quill sélectionne le modèle selon les ressources, lance llama.cpp et reprend à partir des passages déjà enregistrés.
- **Interface de bureau.** Ajouter une source, choisir les langues, suivre la première traduction, l’arrêter, la reprendre ou supprimer une traduction inachevée pour repartir de zéro. Ouvrir l’EPUB validé dans le lecteur associé.
- **Paquets de validation.** Ubuntu 24.04, Fedora 45, Windows x64 et macOS ARM64 ont passé une traduction réelle sur CPU et EPUBCheck. La recette Windows a aussi confirmé l’ouverture dans calibre. Ce contrôle reste à terminer sur macOS.

Le parcours local fonctionne hors ligne une fois les outils et les modèles installés. Les glossaires fournis sont pris en charge dans la première passe et la relecture ciblée reste principalement éprouvée sur le couple russe–français. [Guide utilisateur](../../docs/user_guide.md) · [Changelog](../../CHANGELOG.md) · [Résultats de la qualification des paquets](../graphical-interface/README.md#architecture-des-tests)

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

La colonne Babel Quill décrit le périmètre préparé pour la v0.9.0. Les colonnes concurrentes reprennent le relevé du 8 décembre 2026. Le symbole « ? » indique une fonctionnalité à vérifier et « — » un critère sans objet.

| Fonctionnalité | Babel Quill | Book Maker | Calibre Translator | TranslateBooksWithLLMs | Easy Book Translation |
| --- | --- | --- | --- | --- | --- |
| EPUB à paragraphes alternés | Oui | Oui | Oui | Oui | Oui |
| Import PDF | Oui | Oui | Via Calibre | Oui | Oui |
| Import EPUB | EPUB 3 adaptable sans DRM | Oui | Oui | Oui | Oui |
| Traduction hors ligne | Oui | Oui | Selon moteur | Oui | Non |
| Sans abonnement obligatoire | Oui | Oui | Oui | Oui | Oui |
| Multilingue générique | Catalogue Hy‑MT3 | Oui | Oui | Oui | Oui |
| Glossaire terminologique | Oui | Oui | Partiel | Oui | Oui |
| Reprise après interruption | Oui | Oui | Oui | Oui | Oui |
| Sélection automatique selon les ressources | RAM et, sous Linux CUDA, VRAM | ? | ? | ? | — |
| Répartition CPU/GPU pilotée par l'application | Hybride sous Linux CUDA | ? | ? | ? | — |
| Validation EPUBCheck intégrée | Oui | ? | ? | ? | ? |
| Corpus de référence littéraire | Oui | ? | ? | ? | ? |
| Traçabilité exigences-tests | Oui | ? | ? | ? | ? |
| Coloration des cas grammaticaux russes | Oui (annotations) | ? | ? | ? | ? |
| Interface graphique | Bibliothèque de bureau | CLI | Oui | Oui | Oui |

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

Le profil automatique préfère le 7B si les ressources le permettent et se replie sur le 1.8B si la mémoire manque ou si le chargement échoue. Le profil de référence sous Linux CUDA utilise un budget GPU de 2 500 Mo. La recette Windows et macOS couvre l’inférence sur CPU. Le choix manuel d’un profil dans l’interface reste à évaluer avec les utilisateurs. [Choix du modèle](../../docs/user_guide.md#choix-automatique-du-modèle-local) · [Jalon interface graphique](../graphical-interface/README.md#points-restants)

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

| Priorité | Fonctionnalité | État et suite |
| --- | --- | --- |
| P0 | Internationalisation du pipeline | Livrée à partir de la v0.6.0 |
| P0 | Import EPUB natif avec conservation de la structure | Livré en v0.7.0 |
| P0 | Traduction locale entièrement automatisée | Livrée en v0.8.0 pour le catalogue Hy‑MT3 |
| P1 | Interface graphique intuitive | Parcours de bureau préparé pour la v0.9.0, ouverture dans le lecteur associé sur macOS et essai d’usage à qualifier |
| P1 | Installation simplifiée et téléchargement automatique des modèles | Installateur Ubuntu et installation des outils depuis les paquets de validation disponibles, distribution à qualifier |
| P1 | Révision littéraire locale multipasse | Relecture ciblée disponible en russe–français, extension à éprouver |
| P1 | Benchmark multilingue et multimodèle | Corpus russe–français et recettes multilingues disponibles, évaluation élargie à mener |
| P2 | Système d'enrichissement grammatical par langue | Aides russes facultatives, extensions à étudier |
| P2 | Plugin Calibre | Intégration à étudier pour accéder à la communauté Calibre |
| P2 | Alignement de deux éditions monolingues existantes | Différenciation à évaluer |
| P3 | Génération d'audiolivres bilingues par TTS locale | Piste exploratoire |

L'alignement d'éditions existantes permettrait de réutiliser une traduction littéraire humaine lorsqu'elle est disponible et que son traitement est autorisé, sans imposer une retraduction. [Bilingual EPUB Creator](https://github.com/auroflow/bilingual-epub) travaille déjà sur l'alignement hors ligne.

La [roadmap opérationnelle](README.md#priorités-fonctionnelles) contient les critères d'acceptation et les jalons M0–M4. Elle reste la référence pour les branches d'implémentation et la traçabilité des exigences.

## 8. Nom et présentation internationale

**Babel Quill** est le nom du projet depuis la v0.5.0. Le dépôt et la commande utilisent `babel-quill`. [Renommage dans le changelog](../../CHANGELOG.md#050---2026-12-09---merge-branch-ecbabel-quill-into-main)

### Description internationale proposée

> Babel Quill creates bilingual EPUBs from supported books and documents. It translates locally with Hy‑MT3 and places each translation after the original passage for reading in your preferred EPUB reader.

Les aides pédagogiques et la relecture littéraire peuvent compléter cette présentation selon la langue et le parcours utilisés.

## 9. Évaluation du potentiel du projet

Le marché existe et il est concurrentiel. Le projet ne doit pas se réduire à un traducteur EPUB supplémentaire. L'hypothèse de positionnement est celle d'un **atelier d'édition bilingue intelligent, autonome et pédagogique, optimisé pour des ordinateurs personnels ordinaires**.

### Promesse produit à tester

> Create bilingual EPUBs on your computer. Read a translation with the original close at hand.

Le parcours local fonctionne sans abonnement ni clé API après installation. La proposition vise les personnes qui peuvent traiter leurs sources et qui souhaitent lire l’original avec sa traduction dans le même EPUB.

### Validation avant commercialisation

- Installer et tester les concurrents prioritaires sur un même corpus autorisé, avec des critères communs : intégrité du texte, qualité littéraire, temps de traitement, VRAM/RAM, installation, rendu sur liseuse, coût et fonctionnement hors ligne.
- Confronter les quatre segments aux usages réels ; mesurer le confort de lecture, la valeur des annotations et la disposition à payer.
- Évaluer les coûts de maintenance, les licences des dépendances et des modèles, les options de distribution et de support.
- Conserver les œuvres protégées hors du dépôt, ne jamais contourner les DRM, et vérifier les droits de traduction, reproduction et distribution avant tout usage commercial.

La validation commerciale reste à mener avec des essais comparatifs, des données de marché représentatives et une évaluation indépendante de la qualité. Le dépôt public permet de recueillir des retours sur le moteur et l’interface. Les conditions de redistribution des paquets, des modèles et des œuvres relèvent de la préparation de la distribution. [Qualification de la distribution](../graphical-interface/README.md#paquets-de-validation)
