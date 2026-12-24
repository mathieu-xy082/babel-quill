# Matrice de traçabilité

Les noms de tests ci-dessous renvoient à `tests/`. « Partiel » indique une capacité présente dont une partie de l’exigence reste ouverte. « Manuel » demande une recette éditoriale ou matérielle. Les essais avec un faux fournisseur valident les mécanismes de la chaîne. Ils ne mesurent pas la qualité du français produit par un modèle.

| Exigence | Critère d’acceptation | Vérification | État |
| --- | --- | --- | --- |
| FR-EXT-001 | Extraire les blocs attendus d’un PDF natif | `test_native_and_scan_detection_preserve_columns_and_hash` | Couvert |
| FR-EXT-002 | Distinguer une page native, une page image et une page blanche | `test_native_and_scan_detection_preserve_columns_and_hash`, `test_tesseract_russian` | Couvert par heuristique |
| FR-EXT-003 | Lire « Русский текст » par OCR russe, conserver la confiance et signaler un score inférieur à 65 | `test_tesseract_russian`, `test_native_and_scan_detection_preserve_columns_and_hash` | Couvert |
| FR-EXT-004 | Conserver SHA-256, provenance paginée ou adresse XHTML, ordre et méthode | `test_native_and_scan_detection_preserve_columns_and_hash`, `test_normalization_audit_and_literary_structure`, `test_native_epub_roundtrip` | Couvert |
| FR-EXT-005 | Restituer la colonne gauche avant la droite et accepter un ordre manuel des blocs sans omission | `test_native_and_scan_detection_preserve_columns_and_hash`, `test_manual_block_order_preserves_provenance` | Partiel, disposition complexe à vérifier |
| FR-EXT-006 | Extraire PDF, TXT et EPUB via la même commande | `test_native_and_scan_detection_preserve_columns_and_hash`, `test_import_then_strict_epubcheck`, `test_native_epub_roundtrip` | PDF, TXT et EPUB 3 couverts, FB2 reporté |
| FR-EXT-007 | Retrouver le SHA-256 des octets et la source byte pour byte | `test_native_and_scan_detection_preserve_columns_and_hash` | Couvert |
| FR-EXT-008 | Rejeter avec une erreur explicite les fichiers absents, corrompus, chiffrés ou de format inconnu | `test_invalid_sources`, `test_epub_import_failure_keeps_previous_extraction` | Couvert |
| FR-EXT-009 | Restituer l’ordre du spine et les structures EPUB prises en charge dans l’édition bilingue | `test_native_epub_roundtrip`, `test_epub_import_failure_keeps_previous_extraction` | Couvert sur un EPUB synthétique, périmètre détaillé dans le guide |
| FR-NRM-001 | Encoder en UTF-8 et normaliser les lettres combinées en NFC | `test_nfc_idempotent`, `test_normalization_audit_and_literary_structure` | Couvert |
| FR-NRM-002 | Retrouver `Й`, `Ё`, `ё` et les tirets dans les unités ou l’EPUB | `test_normalization_audit_and_literary_structure`, `test_import_then_strict_epubcheck` | Couvert |
| FR-NRM-003 | Supprimer un élément de marge identique constaté sur au moins trois pages, ou une numérotation régulière en marge | `test_normalization_audit_and_literary_structure` | Heuristique |
| FR-NRM-004 | Reconstruire un retour de ligne lié à la largeur et une continuation en bas de page sans fusionner les dialogues du cas testé | `test_normalization_audit_and_literary_structure` | Partiel, mises en page complexes à revoir |
| FR-NRM-005 | Appliquer une césure explicitement corrigée et conserver le trait dans les autres cas avec un signalement | `test_normalization_audit_and_literary_structure` | Partiel, résolution lexicale à venir |
| FR-NRM-006 | Conserver les changements de locuteur et les tirets de dialogue | `test_normalization_audit_and_literary_structure` | Couvert sur les formes reconnues |
| FR-NRM-007 | Classer titres et séparateurs selon des règles propres au livre et accepter les corrections | `test_segmentation_integrity_and_stable_ids`, `test_normalization_audit_and_literary_structure` | Partiel, hiérarchie complexe à revoir |
| FR-NRM-008 | Vérifier `f(f(x)) == f(x)` sur les textes Unicode testés | `test_nfc_idempotent` | Couvert |
| FR-NRM-009 | Retrouver la localisation et le texte de toute suppression ou fusion du cas testé | `test_normalization_audit_and_literary_structure` | Couvert |
| FR-NRM-010 | Préserver le découpage d’un poème déclaré et signaler les images détectées | `test_normalization_audit_and_literary_structure`, recette PDF | Partiel, sens des blocs, emphase et liens non inférés |
| FR-SEG-001 | Former au moins deux chapitres dont un avec deux sections et les unités attendues | `test_segmentation_integrity_and_stable_ids` | Couvert |
| FR-SEG-002 | Reproduire les identifiants et conserver les clés des textes intacts après insertion | `test_segmentation_integrity_and_stable_ids` | Couvert pour les textes uniques, reprise conservatrice des répétitions |
| FR-SEG-003 | Relier la traduction à l’identifiant du paragraphe | `test_import_then_strict_epubcheck`, `test_import_is_atomic` | Couvert |
| FR-SEG-004 | Fractionner sans perdre de caractère et reconstituer une seule unité bilingue | `test_split_never_discards_text`, `test_long_paragraph_roundtrip` | Partiel, les passes de révision exigent un paragraphe entier |
| FR-SEG-005 | Comparer chaque unité segmentée au texte normalisé | `test_segmentation_integrity_and_stable_ids` | Couvert |
| FR-SEG-006 | Restituer la liste ordonnée de textes et valider les indices | `test_segmentation_integrity_and_stable_ids` | Couvert |
| FR-SEG-007 | Corriger les frontières et types par adresse de bloc sans écrire la source | `test_manual_split_and_merge`, `test_page_continuation_across_footnote_keeps_dash_in_paragraph` | Couvert à l’échelle bloc/ligne |
| FR-DAT-001 | Lire et écrire des instantanés JSON versionnés avec Pydantic | `test_segmentation_integrity_and_stable_ids`, `test_invalid_schema` | Couvert |
| FR-DAT-002 | Retrouver texte, provenance, métadonnées et révisions après lecture | `test_resumption_and_passes`, `test_segmentation_integrity_and_stable_ids` | Couvert, français et état courant dérivés |
| FR-DAT-003 | Distinguer les six états entre historique et approbation | `test_resumption_and_passes`, `test_import_then_strict_epubcheck` | Couvert |
| FR-DAT-004 | Retrouver les quatre versions successives et protéger l’approbation humaine | `test_resumption_and_passes` | Couvert |
| FR-DAT-005 | Obtenir un objet égal après un aller-retour JSON | `test_segmentation_integrity_and_stable_ids`, `test_resumption_and_passes` | Couvert |
| FR-DAT-006 | Rejeter identifiant dupliqué, champs obligatoires absents et schéma invalide | `test_invalid_schema`, `test_segmentation_integrity_and_stable_ids` | Couvert |
| FR-DAT-007 | Rejeter une version inconnue et documenter la migration | `test_invalid_schema`, `data_model.md` | Couvert |
| FR-DAT-008 | Stocker auteur, deux titres, langue et champs d’édition facultatifs | `test_import_then_strict_epubcheck`, `test_invalid_schema` | Couvert |
| FR-TRN-001 | Faire tourner la chaîne hors ligne et refuser le fournisseur API sans activation | `test_run_uses_configured_local_provider`, `test_openai_reserves_retries_against_limit`, `test_import_then_strict_epubcheck` | Vérifié avec llama.cpp et avec transport OpenAI simulé |
| FR-TRN-002 | Obtenir exactement une traduction par unité et la comparer au russe | `test_import_then_strict_epubcheck`, relecture humaine | Structure automatisée, fidélité manuelle |
| FR-TRN-003 | Fournir métadonnées, voisinage et glossaire dans un contexte distinct | `test_resumption_and_passes` | Couvert |
| FR-TRN-004 | Regrouper les unités dans la limite de taille et les associer par identifiant | `test_import_then_strict_epubcheck`, `test_long_paragraph_roundtrip` | Couvert |
| FR-TRN-005 | Respecter le majorant configuré ou refuser explicitement | `test_long_paragraph_roundtrip`, `test_openai_reserves_retries_against_limit` | Couvert par estimation UTF-8 |
| FR-TRN-006 | Rejeter toute réponse manquante, dupliquée, inconnue ou vide | `test_import_is_atomic` | Couvert |
| FR-TRN-007 | Exécuter les quatre passes et conserver les quatre révisions | `test_resumption_and_passes` | Couvert par unité, harmonisation guidée par données éditoriales |
| FR-TRN-008 | Charger le glossaire YAML avec variante et catégorie et le transmettre au lot | `test_resumption_and_passes` | Couvert |
| FR-TRN-009 | Vérifier registre, voix, nuances et métaphores par comparaison avec le texte russe | `translation_guidelines.md`, recette éditoriale | Manuel |
| FR-TRN-010 | Exclure un paragraphe approuvé même lors d’une relance forcée | `test_resumption_and_passes` | Couvert |
| FR-TRN-011 | Retrouver le modèle, les tarifs, l’empreinte de requête, la réserve, le statut et les tokens rapportés | `test_resumption_and_passes`, `test_openai_transport` | Couvert en local et par transport simulé |
| FR-TRN-012 | Limiter les tentatives et conserver les réserves dont la consommation reste inconnue | `test_openai_transport`, `test_book_budget_blocks_retries_and_survives_restart` | Couvert par transport simulé |
| FR-TRN-013 | Estimer sans clé ni réseau, réserver avant l’envoi et refuser le dépassement du plafond de l’ouvrage après relance | `test_api_budget_preflight_has_no_side_effects`, `test_book_budget_blocks_retries_and_survives_restart`, `test_cli_reuses_book_cap_across_invocations` | Couvert par journal local, tarifs et volume estimatifs |
| FR-TRN-014 | Isoler le texte en données utilisateur et ne déclarer aucun outil dans l’adaptateur | `test_resumption_and_passes`, `test_openai_transport` | Couvert |
| FR-LOC-001 | Traduire et exporter avec llama-server hors ligne sur la boucle locale | `test_run_uses_configured_local_provider`, [recette locale](../roadmap/local-translation/README.md) | Vérifié |
| FR-LOC-002 | Observer un pic inférieur ou égal à 2 500 Mo pour le processus d’inférence | `nvidia-smi` sur RTX 500 Ada, [mesures du 1.8B](../roadmap/local-translation/README.md), [mesures hybrides du 7B](../roadmap/local-translation-model-selection/measurements.md) | 7B Q4_K_M à 11 couches GPU et un créneau de 3 072 tokens, 1.8B Q4_K_M à trois créneaux de 3 072 tokens et Q8_0 à un créneau de 2 048 tokens |
| FR-LOC-003 | Traduire sans abonnement ni clé API après installation locale | `test_local_cli_resume_preserves_approval_and_reuses_checkpoint`, [installation Ubuntu](user_guide.md#installer-et-préparer-un-ouvrage) | Couvert |
| FR-LOC-004 | Configurer l’alias et les poids chargés par le fournisseur | `test_run_uses_configured_local_provider`, exemple YAML | Paramétrable, Hy‑MT3 validé |
| FR-LOC-005 | Choisir le fichier GGUF quantifié et vérifier son empreinte | `test_local_provider_checks_weights_before_connecting`, [comparaison Q4 et Q8](../roadmap/local-translation/README.md#comparaison-de-q4-et-q8) | Paramétrable, poids Q4_K_M et Q8_0 vérifiés et mesurés |
| FR-LOC-006 | Reprendre en mode CPU avec la même configuration du fournisseur | Recette locale, jalon 4 | Manuel, vérifié |
| FR-LOC-007 | Transmettre les termes du glossaire présents dans l’unité | `test_local_cli_resume_preserves_approval_and_reuses_checkpoint`, `test_multilingual_local_run_resumes_with_glossary_and_approval`, [recette multilingue](../roadmap/multilingual-local-translation/README.md) | Transmission vérifiée sur trois couples, qualité à relire |
| FR-LOC-008 | Refuser une fin tronquée et signaler une sortie anormalement courte | `test_local_cli_resume_preserves_approval_and_reuses_checkpoint`, `test_local_provider_flags_abnormally_short_output`, [reprise des deux passages tronqués](../roadmap/local-translation/README.md#reprise-des-passages-tronqués) | Couvert. La relance avec une fenêtre de 3 072 tokens et une sortie maximale de 1 200 a terminé les deux passages. |
| FR-LOC-009 | Relever la durée, le débit et les pics VRAM | Banc d’essai et `nvidia-smi` | Manuel, vérifié |
| FR-LOC-010 | Reproduire les mesures sur un corpus versionné et comparer les mêmes unités | `test_reference_dataset_fixes_splits_and_checks_integrity`, `test_comparison_scores_common_complete_units_only`, `test_parallel_benchmark_resumes_only_with_the_same_concurrency`, [manifeste et protocole](../dataset/README.md) | Comparaison vérifiée sur 120 unités de mise au point et 240 unités réservées. Contrôles automatiques exécutés sur les 1 808 paires. |
| FR-LOC-011 | Reprendre après une indisponibilité du serveur et réutiliser les réponses persistées | `test_local_cli_resume_preserves_approval_and_reuses_checkpoint`, redémarrage CPU | Panne simulée, repli CPU vérifié |
| FR-LOC-012 | Vérifier les poids par SHA‑256 et conserver la version du moteur dans les révisions | `test_local_provider_checks_weights_before_connecting`, `test_local_cli_resume_preserves_approval_and_reuses_checkpoint`, `test_installation_rejects_bad_download_and_reuses_verified_file` | Couvert à l’installation et à l’inférence |
| FR-LOC-013 | Choisir le 7B puis le 1.8B d’après la RAM et la VRAM disponibles, expliquer la décision avant le chargement | `test_chooses_profile_from_resources`, `test_checks_cgroup_parents`, `test_preview_tolerates_missing_weight_without_starting_server` | Couvert pour les profils CPU et CUDA |
| FR-LOC-014 | Vérifier la répartition des couches appliquée par llama.cpp et essayer un profil compatible après un échec au démarrage | `test_falls_back_before_inference`, `test_inference_failure_releases_current_server_without_switching`, [mesures CPU et CUDA](../roadmap/local-translation-model-selection/measurements.md) | Repli simulé, mesures sur RTX 500 Ada |
| FR-LOC-015 | Exécuter le choix automatique via les deux commandes locales et conserver la répartition dans les révisions et points de reprise | `test_run_uses_auto_and_records_profile`, `test_run_uses_configured_local_provider` | Couvert |
| FR-LOC-016 | Sélectionner les mêmes entrées et formes russes du glossaire dans la traduction locale et le banc d’essai | `test_local_provider_and_benchmark_select_the_same_glossary_forms` | Couvert |
| FR-LOC-017 | Fabriquer un glossaire d’ouvrage à partir d’occurrences répétées en conservant la priorité éditoriale | `test_glossary_candidates_require_multiple_passages_and_respect_editorial_entries` | Couvert pour les candidats et formes observées |
| FR-LOC-018 | Produire des alertes structurées de qualité après la première traduction | `test_review_accepts_equivalent_quantities`, `test_review_reports_quantity_glossary_structure_and_missing_text` | Couvert |
| FR-LOC-019 | Relire localement les passages signalés avec des retouches ancrées et au plus deux lectures par passage | `test_reviewer_edit_needs_a_unique_literal_anchor`, `test_local_run_reviews_only_alerts_and_resumes_without_duplicate_revisions` | Fournisseur simulé, vérification sur corpus dans le bilan de branche |
| FR-ALN-001 | Associer exactement une traduction courante au russe | `test_import_then_strict_epubcheck`, `test_import_is_atomic` | Couvert |
| FR-ALN-002 | Voir chaque segment français suivre immédiatement son segment russe | `test_preview_is_reproducible_and_selectable`, `test_import_then_strict_epubcheck` | Couvert |
| FR-ALN-003 | Bloquer un export après omission d’une traduction valide | `test_block_invalid_alignment` | Couvert |
| FR-ALN-004 | Rejeter les identifiants dupliqués et signaler une même traduction pour des sources différentes | `test_segmentation_integrity_and_stable_ids`, `test_import_is_atomic`, `test_block_invalid_alignment` | Couvert, collision textuelle signalée comme avertissement |
| FR-ALN-005 | Empêcher l’export complet en cas de problème bloquant | `test_preview_is_reproducible_and_selectable`, `test_block_invalid_alignment` | Couvert |
| FR-ALN-006 | Exporter les seuls chapitres demandés et marquer le fichier comme partiel | `test_preview_is_reproducible_and_selectable` | Couvert |
| FR-ENR-001 | Afficher un glossaire généré à partir de mots difficiles | Recette future | Reporté, annotations manuelles possibles |
| FR-ENR-002 | Préserver la version accentuée dans un champ distinct | `test_optional_annotations` | Modèle et affichage couverts, accentuation automatique reportée |
| FR-ENR-003 | Accepter une annotation facultative ou un code couleur grammatical dont la légende paraît une seule fois | `test_optional_annotations`, `test_cases_keep_russian_and_legend_separate` | Couvert, détection automatique reportée |
| FR-ENR-004 | Exporter le russe canonique à l’identique, y compris les mots entourés de couleurs | `test_optional_annotations`, `test_cases_keep_russian_and_legend_separate` | Couvert |
| FR-ENR-005 | Masquer les annotations à l’export par défaut et activer le code couleur sur demande | `test_optional_annotations`, `test_cases_keep_russian_and_legend_separate` | Couvert |
| FR-EPB-001 | Produire un EPUB 3 accepté par EPUBCheck | `test_import_then_strict_epubcheck` | Couvert |
| FR-EPB-002 | Alterner russe et français par paragraphe ou par segment court aligné, conserver les paragraphes et vérifier que les deux textes sont complets | `test_preview_is_reproducible_and_selectable`, `test_import_then_strict_epubcheck` | Couvert |
| FR-EPB-003 | Vérifier italique français et contraste hérité du lecteur | `test_preview_is_reproducible_and_selectable`, recette liseuse | Style couvert, contrôle visuel manuel |
| FR-EPB-004 | N’utiliser ni colonne ni taille fixe pour le texte courant, tester le redimensionnement | `test_preview_is_reproducible_and_selectable`, recette liseuse | Couvert côté CSS, appareil à vérifier |
| FR-EPB-005 | Déclarer `lang` et `xml:lang` pour chaque texte affiché | `test_preview_is_reproducible_and_selectable` | Couvert |
| FR-EPB-006 | Résoudre les liens du sommaire généré ou importé dans l’édition produite | `test_preview_is_reproducible_and_selectable`, `test_import_then_strict_epubcheck`, `test_native_epub_roundtrip` | Couvert |
| FR-EPB-007 | Afficher les titres de chapitres russe puis français après traduction | `test_import_then_strict_epubcheck` | Couvert |
| FR-EPB-008 | Lire les deux langues, l’identifiant et la mention IA quand applicable | `test_import_then_strict_epubcheck` | Couvert |
| FR-EPB-009 | Inclure une couverture PNG/JPEG locale dans le manifeste | `test_import_then_strict_epubcheck` | Couvert pour une image fournie |
| FR-EPB-010 | Rétablir les renvois et liens de retour pour une note déclarée | `test_import_then_strict_epubcheck`, `test_native_epub_roundtrip` | Couvert pour les notes déclarées par règle ou dans le XHTML source |
| FR-EPB-011 | Parser en XML les paragraphes contenant `&`, `<` et du cyrillique | `test_preview_is_reproducible_and_selectable`, `test_import_then_strict_epubcheck` | Couvert |
| FR-EPB-012 | Refuser la publication d’un export complet si EPUBCheck échoue, journaliser le résultat | `test_import_then_strict_epubcheck`, `test_epubcheck_rejection`, `test_native_epub_roundtrip` | Couvert |
| FR-EPB-013 | Tester le sommaire, les deux langues et les polices sur Kobo, PocketBook et Calibre, documenter Kindle | `quality_assurance.md` | Manuel, appareils à vérifier |
| FR-EPB-014 | Comparer les octets de deux exports successifs identiques | `test_preview_is_reproducible_and_selectable` | Couvert |
| FR-PIP-001 | Exécuter import, nettoyage, segmentation, traduction et export séparément | `test_import_then_strict_epubcheck` | Couvert |
| FR-PIP-002 | Générer un EPUB avec la commande `run` | `test_preview_is_reproducible_and_selectable`, `test_import_then_strict_epubcheck` | Couvert |
| FR-PIP-003 | Reprendre après un arrêt sans renvoyer les paragraphes achevés ni les réponses déjà enregistrées | `test_resumption_and_passes`, `test_openai_resumes_checkpoint_without_resending` | Couvert en local, réseau simulé |
| FR-LNG-001 | Valider les tags BCP 47, conserver le couple dès l’import et refuser son changement avant l’écriture | `test_language_tags_preserve_subtags`, `test_invalid_language_tags`, `test_pipeline_binds_languages_before_writing` | Couvert |
| FR-LNG-002 | Reprendre un espace v0.5.0 avec ses identifiants, approbations, révisions et réponse locale en cache | `test_v050_workspace_resumes_existing_local_response` | Couvert sur un espace v1 fictif |
| FR-LNG-003 | Sélectionner la segmentation et le modèle OCR par langue source, et signaler un modèle absent | `test_source_profile_and_editorial_rules`, `test_ocr_uses_source_profile`, `test_tesseract_russian` | OCR russe réel, allemand et japonais simulés |
| FR-LNG-004 | Exporter les paires allemand–anglais et japonais–anglais avec segments et langues OPF, XHTML et sommaire | `test_multilingual_input_to_strict_epub` | Traductions fournies, export vérifié par EPUBCheck |
| FR-LNG-005 | Choisir le prompt Hy‑MT3 à partir du couple déclaré et signaler un couple indisponible avant de traduire | `test_multilingual_local_run_resumes_with_glossary_and_approval`, `test_local_run_rejects_unsupported_pair_and_review_before_extraction`, [recette multilingue](../roadmap/multilingual-local-translation/README.md) | Allemand–anglais, japonais–anglais et russe–français vérifiés en CPU et avec EPUBCheck |
| FR-LNG-006 | Distinguer les réponses locales par couple complet et préserver les traductions approuvées après une interruption | `test_multilingual_local_checkpoints_are_separate_for_full_language_pairs`, `test_multilingual_local_run_resumes_with_glossary_and_approval`, `test_v050_workspace_resumes_existing_local_response` | Reprise multilingue simulée et réponse v0.5.0 réutilisée |
