# Feuille de route internationale — édition bilingue autonome

Date : 8 décembre 2026  
Branche : `roadmap/international-product`  
Base : `main` (b5dc15c9487f681817682f15facb5db02f092558)

**Étude complémentaire :** [Analyse concurrentielle et stratégie produit — les neuf sections](market-analysis.md), incluant le comparatif fonctionnel, les offres commerciales, les mesures matérielles, les segments de marché et les pistes de nom.

## Vision et positionnement

Faire évoluer ruslit-bilingual vers un atelier d’édition bilingue multilingue, autonome, confidentiel et pédagogique, optimisé pour des ordinateurs personnels ordinaires. Le format de référence reste l’EPUB 3 reflowable : passage original suivi immédiatement de sa traduction, avec séparation visuelle et métadonnées linguistiques. La traduction locale est le chemin privilégié ; les services distants restent facultatifs et soumis à autorisation explicite.

Publics à explorer : apprenants de langues, lecteurs d’œuvres étrangères, utilisateurs de documents confidentiels, enseignants, traducteurs et petits éditeurs. Aucun changement de nom n’est décidé : les propositions (dont BabelForge) nécessitent une recherche d’antériorité ; BabelForge semble déjà utilisé dans le domaine.

## État de départ

La version 0.3.0 fournit déjà PDF/TXT, OCR russe, segmentation et corrections éditoriales, EPUB 3 alterné et EPUBCheck, traduction locale Hy-MT3 via llama.cpp, reprise, glossaire, sélection des modèles selon les ressources CPU/GPU, corpus de référence et tests. La révision littéraire locale fait l’objet d’un travail distinct ; ne pas réimplémenter ce qui existe. Le README et certaines règles (OCR, motifs de chapitres, métadonnées et prompts) restent orientés russe–français. Voir le [guide](../../docs/user_guide.md), le [changelog](../../CHANGELOG.md) et les [mesures](../local-translation-model-selection/measurements.md).

Les mesures internes sur 1 808 unités russes–françaises donnent chrF2 58,25 (1.8B) et 61,94 (7B hybride), avec un pic VRAM de 2 230 Mio pour le 7B. La relecture appariée de 72 unités estime les passages avec erreur majeure à 25,1 % et 8,3 % respectivement. Ces résultats ne sont pas une validation indépendante ni multilingue ; ne pas les généraliser. Le plafond de 2 500 Mo (2 384 Mio) demeure la cible de référence du profil contraint, à distinguer d’une garantie matérielle universelle.

## Priorités fonctionnelles

| Priorité | Axe | Résultat et critères d’acceptation proposés |
| --- | --- | --- |
| P0 | Internationalisation du pipeline | Langues source/cible configurables avec tags BCP 47 ; règles d’OCR, segmentation, normalisation et prompts par langue ; métadonnées et attributs de langue corrects dans l’EPUB. Tests de non-régression russe–français et corpus synthétiques pour au moins deux autres paires, dont un script non latin. |
| P0 | Import EPUB natif | Lecture des EPUB sans DRM en respectant OPF, spine, navigation, paragraphes, dialogues, emphases, notes, liens et images autorisées ; conservation de l’ordre et provenance ; erreurs explicites pour les éléments non pris en charge ; fixtures EPUB synthétiques et tests d’intégrité/export. |
| P0 | Traduction locale automatisée | Consolider le chemin existant de bout en bout pour plusieurs langues, détection des capacités, choix du modèle, repli CPU, reprise et diagnostic d’OOM ; vérifier l’absence de trafic externe une fois les ressources installées ; conserver le budget mémoire configurable et la traçabilité des poids. |
| P1 | Interface graphique intuitive | Import, choix des langues, choix du profil local, progression, annulation/reprise, aperçu et export ; UI indépendante du moteur métier ; parcours utilisateur testables sans réseau ni œuvres protégées. |
| P1 | Installation simplifiée et modèles | Installation guidée et téléchargement explicite des binaires/poids, contrôle des licences et SHA-256, reprise du téléchargement et installation hors ligne ultérieure ; échec sûr en cas de checksum incorrect. |
| P1 | Révision littéraire locale multipasse | Traduction fidèle, révision stylistique, vérification bilingue, harmonisation ; conserver l’historique, les corrections approuvées, les identifiants et les alertes ; comparer les gains à une première passe seule. Coordonner avec feat/local-translation-review. |
| P1 | Benchmark multilingue et multimodèle | Corpus légal et versionné, splits fixes, chrF/COMET si pertinents, relecture bilingue, débit, mémoire, troncatures, omissions et terminologie ; évaluer à réglages documentés, sans prétendre qu’un score suffit à valider la fidélité littéraire. |
| P2 | Enrichissement pédagogique par langue | Interface de modules facultatifs ; russe (cas, accents, aspects), allemand (cas, genre), chinois (segmentation, pinyin), japonais (furigana), arabe (voyelles, racines), anglais (expressions), français (accords) comme pistes ; conserver le texte canonique et vérifier les modes avec/sans annotations. |
| P2 | Plugin Calibre | Intégrer le moteur via une API/CLI stable sans dupliquer sa logique ; import/export, choix des langues, traitement local, gestion des erreurs ; tester avec un livre synthétique. |
| P2 | Alignement de deux éditions existantes | Importer deux textes autorisés, aligner les passages 1:1 et n:m, signaler les écarts et permettre une correction manuelle ; aucun texte perdu silencieusement ; générer l’EPUB alterné sans retraduction. |
| P3 | Audiolivres bilingues TTS locale | Étudier des voix locales et les licences ; alterner les langues et conserver les correspondances avec les unités éditoriales ; démonstrateur sur corpus synthétique, sans dépendance obligatoire pour le pipeline EPUB. |

Les priorités représentent des axes produit, pas des exigences déjà satisfaites. Les critères ci-dessus sont des propositions à affiner avant implémentation.

## Jalons et dépendances

1. **M0 — audit internationalisation** : inventorier les hypothèses russes–françaises dans le code, la configuration, les prompts, les tests et la documentation ; prendre une décision d’architecture sur les profils de langue. Rebaser ou coordonner avec les branches d’internationalisation éventuellement en cours, sans écraser leurs travaux.
2. **M1 — socle P0** : généraliser les langues et ajouter l’import EPUB, consolider le mode local ; obtenir un pipeline hors ligne sur les nouvelles paires et sur le cas historique.
3. **M2 — qualité et accessibilité P1** : évaluer la révision multipasse et les modèles, simplifier l’installation, développer une première interface graphique au-dessus du cœur stable.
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
- Maintenir le dépôt privé ; aucun changement de visibilité, de nom, de licence du code ou de publication commerciale dans cette branche.

## Hors périmètre de cette branche

Cette branche documente la roadmap et ses critères proposés. Elle n’implémente pas les fonctionnalités, ne modifie pas les interfaces existantes et ne fusionne aucune branche. Les travaux seront répartis dans des branches dédiées après audit et priorisation.
