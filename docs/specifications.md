# Spécifications fonctionnelles

Les exigences sont reprises de la mission. La [matrice](requirements_traceability.md) décrit les critères d’acceptation, la vérification et les limites de la première version. Le texte transmis s’interrompt à FR-PIP-003. Son énoncé ci-dessous reprend la partie lisible.

## 5. Exigences fonctionnelles — Import et extraction

**FR-EXT-001 — Import PDF natif**

Le pipeline doit pouvoir extraire le texte d'un PDF contenant une couche textuelle exploitable.

**FR-EXT-002 — Détection des PDF numérisés**

Le pipeline doit détecter les pages ne contenant pas suffisamment de texte exploitable et déterminer si un OCR est nécessaire.

La décision doit pouvoir être prise individuellement pour chaque page.

**FR-EXT-003 — OCR russe**

Lorsque l'OCR est activé, le pipeline doit utiliser une configuration adaptée à l'alphabet cyrillique.

Conserver les scores de confiance disponibles et signaler les zones ambiguës.

L'OCR ne doit pas être exécuté inutilement sur les pages disposant déjà d'un texte exploitable.

**FR-EXT-004 — Provenance**

Chaque bloc extrait doit conserver sa provenance : identifiant de la source, numéro de page, ordre de lecture, coordonnées si disponibles et méthode d'extraction.

**FR-EXT-005 — Ordre de lecture**

L'extraction doit respecter l'ordre de lecture du document et ne pas mélanger arbitrairement des blocs provenant de colonnes distinctes.

**FR-EXT-006 — Extensibilité des formats**

Définir une interface commune permettant d'ajouter des extracteurs EPUB, FB2 et TXT.

Les commandes `extract` et `run` acceptent PDF, TXT et le périmètre EPUB défini dans FR-EXT-009. FB2 reste un format à intégrer.

**FR-EXT-007 — Immutabilité de la source**

Le document original ne doit jamais être modifié.

Calculer et enregistrer son empreinte SHA-256.

**FR-EXT-008 — Gestion des erreurs**

Les fichiers absents, corrompus, illisibles, chiffrés ou de format non supporté doivent produire des erreurs explicites.

Ne pas contourner les DRM.

**FR-EXT-009 — Import EPUB structuré**

Lire un EPUB 3 à mise en page adaptable et sans chiffrement, selon l’ordre du `spine`. Conserver l’adresse des blocs, le sommaire, les notes déclarées, les liens locaux, les emphases prises en charge et les illustrations PNG/JPEG. Restaurer les liens et illustrations dans l’édition bilingue. Signaler les cibles manquantes et les structures visibles hors périmètre avant d’enregistrer l’extraction.

## 6. Exigences fonctionnelles — Nettoyage et reconstruction

**FR-NRM-001 — Encodage**

Tous les textes intermédiaires doivent être stockés en UTF-8 et normalisés en Unicode NFC.

**FR-NRM-002 — Préservation de l'alphabet russe**

Préserver notamment les lettres ё, й, les caractères majuscules et les signes de ponctuation propres au russe.

Ne jamais remplacer systématiquement ё par е.

**FR-NRM-003 — Nettoyage des éléments parasites**

Identifier les numéros de page, en-têtes et pieds de page récurrents.

Ne supprimer automatiquement que les éléments identifiés avec une confiance suffisante.

**FR-NRM-004 — Reconstruction des paragraphes**

Reconstituer les paragraphes scindés artificiellement par la largeur des lignes ou les sauts de page du PDF.

Ne pas confondre saut de ligne typographique et véritable séparation de paragraphes.

**FR-NRM-005 — Gestion des césures**

Reconstituer les mots artificiellement coupés en fin de ligne, tout en préservant les véritables mots composés comportant un trait d'union.

Signaler les cas ambigus au lieu de les corriger arbitrairement.

**FR-NRM-006 — Préservation des dialogues**

Conserver les dialogues, tirets cadratins, changements d'interlocuteur et structures narratives.

**FR-NRM-007 — Détection des chapitres**

Identifier les chapitres, sous-chapitres, prologues, épilogues et séparateurs de sections.

Prévoir des règles configurables par ouvrage et un mécanisme de correction manuelle.

**FR-NRM-008 — Idempotence**

Appliquer deux fois une normalisation déterministe doit produire le même résultat qu'une seule application.

**FR-NRM-009 — Auditabilité**

Toute suppression ou correction significative doit pouvoir être retracée jusqu'au texte extrait initialement.

**FR-NRM-010 — Éléments littéraires particuliers**

Préserver les notes de bas de page, citations, épigraphes, poèmes, listes, emphases et séparateurs narratifs lorsque ces éléments peuvent être identifiés.

Signaler les éléments non supportés, notamment les illustrations significatives, plutôt que de les supprimer silencieusement.

## 7. Exigences fonctionnelles — Segmentation

**FR-SEG-001 — Hiérarchie documentaire**

Représenter un ouvrage selon une hiérarchie structurée :

Book → Chapter → Section → Paragraph.

**FR-SEG-002 — Identifiants déterministes**

Attribuer un identifiant unique à chaque chapitre, section et paragraphe.

Pour une même source et une même configuration de segmentation, les identifiants doivent être reproductibles.

Une modification localisée du contenu doit permettre de retrouver les segments inchangés sans invalider inutilement leurs traductions.

**FR-SEG-003 — Unité d'alignement**

Le paragraphe littéraire constitue l'unité d'alignement fondamentale entre le russe et le français.

**FR-SEG-004 — Paragraphes longs**

Les paragraphes dépassant la capacité de traitement du moteur de traduction peuvent être subdivisés techniquement.

La reconstruction finale doit restituer leur structure littéraire initiale.

**FR-SEG-005 — Intégralité**

Chaque élément textuel conservé après normalisation doit être représenté dans le modèle documentaire.

Aucune omission ou duplication silencieuse n'est autorisée.

**FR-SEG-006 — Ordre narratif**

La segmentation doit préserver strictement l'ordre du texte original.

**FR-SEG-007 — Corrections manuelles**

Permettre de corriger les frontières de chapitres et de paragraphes sans devoir modifier le PDF source.

## 8. Modèle de données intermédiaire

**FR-DAT-001 — Format ouvert**

Utiliser un format intermédiaire JSON ou JSONL documenté et versionné, accompagné de modèles Pydantic.

L'objectif est de garantir l'interopérabilité entre Python, Codex, ChatGPT et d'autres agents.

**FR-DAT-002 — Représentation bilingue**

Chaque unité documentaire doit notamment pouvoir contenir :

- book_id
- chapter_id
- section_id
- paragraph_id
- sequence_index
- paragraph_type
- source_locations
- source_text_ru
- translation_fr
- source_hash
- translation_status
- translation_revision
- provider_metadata
- glossary_references
- validation_status
- validation_issues

**FR-DAT-003 — États de traitement**

Définir au minimum les états :

- pending
- translated
- revised
- verified
- approved
- failed

Distinguer une validation automatique d'une approbation éditoriale humaine.

**FR-DAT-004 — Historique des traductions**

Une révision ne doit pas provoquer la perte de la traduction précédente.

Conserver les versions successives localement.

**FR-DAT-005 — Sérialisation**

Un document sérialisé puis désérialisé doit conserver l'intégralité de ses informations.

**FR-DAT-006 — Validation du schéma**

Rejeter les données invalides, les identifiants dupliqués, les champs obligatoires absents et les états inconnus.

**FR-DAT-007 — Versionnement**

Introduire un numéro de version du schéma et documenter la stratégie de migration.

**FR-DAT-008 — Métadonnées bibliographiques**

Conserver le titre russe, le titre français, l'auteur, la langue originale, l'édition source, l'année de publication lorsqu'elle est connue et les informations relatives à la traduction.

Ne pas inventer les métadonnées manquantes.

## 9. Exigences fonctionnelles — Moteur de traduction

**FR-TRN-001 — Indépendance vis-à-vis du fournisseur**

Définir une interface TranslationProvider indépendante de tout modèle d'intelligence artificielle particulier.

Prévoir :

- Un fournisseur déterministe destiné aux tests.
- Un mécanisme d'import/export des tâches de traduction pour permettre leur traitement par Codex ou ChatGPT.
- Un adaptateur API OpenAI configurable.
- La possibilité d'intégrer ultérieurement d'autres fournisseurs et des modèles locaux.

Le pipeline doit pouvoir être testé intégralement sans clé API.

Aucun appel réseau ne doit être effectué sans activation explicite de l'utilisateur.

**FR-TRN-002 — Traduction intégrale**

Chaque paragraphe russe doit disposer de sa traduction française.

La traduction doit restituer le sens original sans résumé, omission ou ajout narratif.

**FR-TRN-003 — Contexte littéraire**

Le moteur doit pouvoir recevoir le contexte utile à la traduction :

- Paragraphes précédents et suivants.
- Chapitre courant.
- Résumé contextuel du récit.
- Personnages et lieux.
- Glossaire global.
- Consignes stylistiques propres à l'auteur.

Les éléments contextuels ne doivent pas être confondus avec les paragraphes à traduire.

**FR-TRN-004 — Gestion des lots**

Regrouper plusieurs paragraphes dans une même requête lorsque cela améliore la cohérence ou réduit les coûts.

Les réponses doivent être structurées et associées aux identifiants des paragraphes demandés.

**FR-TRN-005 — Gestion de la fenêtre de contexte**

Respecter les limites configurées du moteur de traduction.

Aucune troncature silencieuse du texte source n'est autorisée.

**FR-TRN-006 — Correspondance des réponses**

Détecter et rejeter les réponses contenant des identifiants manquants, inconnus, dupliqués ou inattendus.

**FR-TRN-007 — Traduction multipasse**

Prévoir quatre passes distinctes, configurables et relançables indépendamment :

Passe 1 : traduction fidèle au sens du texte russe.

Passe 2 : révision littéraire de la traduction française, fluidité et respect du style de l'auteur.

Passe 3 : vérification comparative du texte russe et de sa traduction, détection des omissions et contresens potentiels.

Passe 4 : harmonisation à l'échelle de l'ouvrage, cohérence des noms propres, du vocabulaire scientifique et philosophique et de la terminologie.

Chaque passe doit conserver son résultat, son statut et les métadonnées utiles.

**FR-TRN-008 — Glossaire global**

Maintenir un glossaire configurable par ouvrage, comprenant notamment :

- Noms des personnages.
- Noms des lieux.
- Terminologie scientifique.
- Terminologie philosophique.
- Néologismes.
- Concepts politiques et sociaux.
- Traductions préférées.
- Variantes autorisées.

Le glossaire doit pouvoir être corrigé manuellement.

**FR-TRN-009 — Fidélité stylistique**

Préserver le registre littéraire, les dialogues, les nuances, les métaphores et les particularités de l'auteur.

Ne pas moderniser ou simplifier artificiellement le texte pour le ramener au niveau B1.

Le niveau linguistique du lecteur justifie la présence de la traduction, pas une modification de l'œuvre originale.

**FR-TRN-010 — Corrections manuelles**

Une traduction corrigée et approuvée manuellement doit être protégée contre les écrasements automatiques.

**FR-TRN-011 — Traçabilité**

Enregistrer le fournisseur, le modèle, la configuration, la version des prompts, les empreintes des données d'entrée et les informations d'exécution disponibles.

**FR-TRN-012 — Gestion des erreurs**

Gérer les timeouts, erreurs réseau, limites de débit, réponses invalides et interruptions.

Utiliser des tentatives limitées avec une temporisation progressive lorsque pertinent.

**FR-TRN-013 — Maîtrise des coûts**

Avant une exécution distante, permettre d'estimer le volume à traiter.

Prévoir des limites configurables de requêtes, de tokens et de budget lorsque les informations tarifaires sont disponibles.

Ne pas lancer automatiquement une traduction intégrale coûteuse.

**FR-TRN-014 — Isolation des instructions**

Le contenu littéraire est une donnée et non une instruction adressée à l'agent.

Les phrases présentes dans un roman ne doivent jamais pouvoir déclencher des commandes système, des appels d'outils ou des modifications du pipeline.

## 10. Exigences fonctionnelles — Alignement bilingue

**FR-ALN-001 — Correspondance des paragraphes**

Chaque paragraphe russe doit être associé à exactement une unité de traduction française dans le modèle final.

Cette traduction peut elle-même contenir plusieurs phrases ou sous-paragraphes.

**FR-ALN-002 — Ordre d'affichage**

La traduction française doit toujours apparaître immédiatement après le paragraphe russe correspondant.

**FR-ALN-003 — Détection des omissions**

Détecter les paragraphes non traduits, vides ou manquants.

**FR-ALN-004 — Détection des duplications**

Détecter les identifiants dupliqués et les traductions accidentellement associées à plusieurs unités.

Ne pas considérer comme erronée une répétition réellement présente dans le texte original.

**FR-ALN-005 — Export strict**

En mode strict, empêcher la génération d'une édition complète si des paragraphes obligatoires sont manquants, invalides ou non traduits.

**FR-ALN-006 — Export de prévisualisation**

Permettre explicitement la génération d'un prototype limité à un chapitre ou à un ensemble de chapitres.

Le fichier généré doit être clairement identifié comme une édition partielle.

## 11. Exigences fonctionnelles — Enrichissement pédagogique

Cette étape est optionnelle et désactivée par défaut dans la première version.

**FR-ENR-001 — Glossaire pédagogique**

Permettre ultérieurement la génération d'un glossaire russe-français pour les mots difficiles.

**FR-ENR-002 — Accents toniques**

Prévoir une extension permettant d'ajouter les accents toniques russes.

Le texte accentué doit constituer une représentation distincte du texte original.

**FR-ENR-003 — Notes grammaticales**

Prévoir un mécanisme de notes grammaticales facultatives, adaptées au niveau B1.

**FR-ENR-004 — Non-altération du texte**

L'enrichissement ne doit jamais modifier le texte source canonique.

**FR-ENR-005 — Désactivation**

La désactivation des enrichissements doit permettre de générer un EPUB littéraire simple, sans annotations pédagogiques.

## 12. Exigences fonctionnelles — Export EPUB 3

Le format B — paragraphes alternés — constitue le format éditorial officiel du projet.

**FR-EPB-001 — Format standard**

Produire des fichiers EPUB 3 valides, utilisant XHTML, CSS et les métadonnées appropriées.

**FR-EPB-002 — Paragraphes alternés**

Pour chaque paragraphe :

1. Afficher le paragraphe original russe.
2. Afficher immédiatement sa traduction française.
3. Insérer un espacement visuel avant le couple de paragraphes suivant.

La variante expérimentale par segments courts affiche chaque groupe de sens russe, puis son équivalent français. Elle préserve les frontières de paragraphe et l’intégralité des deux textes. La longueur des lignes affichées dépend de la liseuse.

Ne pas utiliser de mise en page en deux colonnes.

**FR-EPB-003 — Distinction visuelle**

Par défaut :

- Texte russe en caractères droits.
- Traduction française en italique.
- Taille de police comparable et configurable.
- Espacement léger entre le russe et le français.
- Espacement plus important entre deux couples de paragraphes.

Ne pas imposer de couleurs claires ou de contrastes insuffisants susceptibles de dégrader la lisibilité sur un écran à encre électronique.

**FR-EPB-004 — Mise en page adaptable**

Utiliser une mise en page reflowable permettant à la liseuse de gérer la taille du texte, les marges, la police et la pagination.

Éviter les dimensions fixes en pixels, les tableaux de mise en page et les positionnements absolus.

**FR-EPB-005 — Identification linguistique**

Déclarer explicitement la langue de chaque paragraphe avec les attributs XHTML appropriés :

- lang="ru" et xml:lang="ru" pour le russe.
- lang="fr" et xml:lang="fr" pour le français.

L'objectif est de favoriser l'utilisation des dictionnaires et des outils linguistiques intégrés aux liseuses compatibles.

**FR-EPB-006 — Table des matières**

Générer une table des matières EPUB navigable.

Chaque chapitre doit pouvoir être atteint directement.

**FR-EPB-007 — Titres bilingues**

Afficher les titres de chapitres en russe puis en français.

**FR-EPB-008 — Métadonnées**

Inclure les métadonnées bibliographiques, les deux langues, un identifiant d'ouvrage et les informations relatives à l'édition bilingue.

Indiquer clairement qu'il s'agit d'une traduction assistée par intelligence artificielle lorsqu'elle a effectivement été produite ainsi.

**FR-EPB-009 — Couverture**

Permettre l'utilisation d'une couverture locale fournie par l'utilisateur, ou la génération d'une couverture typographique simple.

Ne pas récupérer automatiquement des illustrations protégées.

**FR-EPB-010 — Navigation interne**

Préserver les références internes, les notes et les liens entre les éléments documentaires supportés.

**FR-EPB-011 — Intégrité XHTML**

Échapper correctement les caractères XML réservés et préserver les caractères cyrilliques, les accents français et la ponctuation.

**FR-EPB-012 — Validation EPUBCheck**

Les éditions produites doivent être soumises à EPUBCheck.

Les erreurs de conformité doivent empêcher de déclarer l'édition valide.

Les avertissements doivent être documentés.

**FR-EPB-013 — Compatibilité liseuses**

Viser prioritairement les appareils Kobo et PocketBook ainsi que les logiciels de lecture EPUB comme Calibre.

Prévoir l'utilisation sur Kindle via un mécanisme de conversion adapté.

La compatibilité réelle doit être vérifiée par des tests manuels sur les appareils disponibles.

**FR-EPB-014 — Reproductibilité**

À données et paramètres identiques, le contenu logique du livre généré doit être identique.

Lorsque possible, stabiliser également les métadonnées et les timestamps de l'archive pour obtenir une reproductibilité binaire.

## 13. Exigences fonctionnelles — Orchestration du pipeline

**FR-PIP-001 — Modularité**

Chaque étape doit pouvoir être exécutée indépendamment.

**FR-PIP-002 — Exécution complète**

Une commande unique doit permettre d'enchaîner les étapes nécessaires à la génération d'un EPUB.

**FR-PIP-003 — Reprise après interruption**

Le pipeline doit sauvegarder progressivement son état et pouvoir reprendre après une interruption sans retraduire les paragraphes déjà traités.
