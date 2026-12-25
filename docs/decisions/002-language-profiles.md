# 002 — Langues de l’ouvrage et profils de traitement

Décision de conception du jalon M0 mise en œuvre par les trois branches P0, livrées en versions 0.6.0 à 0.8.0. [Audit et critères de validation](../../roadmap/international-product/audit-m0.md)

## Choisir les langues à l’import

Les métadonnées de l’ouvrage portent une langue source et une langue cible explicites, chacune avec une balise BCP 47. Le couple ordonné identifie la traduction d’un ouvrage. `run SOURCE METADATA` lit le couple avant l’extraction. En exécution par étapes, `extract` accepte les mêmes métadonnées pour définir le couple dès l’import. `normalize` reprend le couple enregistré et `segment` vérifie la concordance avec les métadonnées du livre. Les entrées historiques sans paire explicite ont pour valeur `ru` vers `fr`. [BCP 47, RFC 5646](https://www.rfc-editor.org/rfc/rfc5646#section-2.2.9)

Valider la forme des tags à l’entrée, les comparer sans tenir compte de la casse et conserver les sous-tags utiles à l’export, par exemple `pt-BR` et `zh-Hant`. La sélection d’un profil utilise la balise exacte puis un profil de langue plus général lorsque son écriture convient. Une opération nécessitant un profil absent produit un diagnostic explicite. L’import EPUB peut relever des balises déclarées dans le livre. Les métadonnées de Babel Quill fixent la paire et les balises des passages importés restent disponibles pour le rendu de la source.

## Attribuer une responsabilité à chaque profil

Le profil de langue porte les réglages qui dépendent d’une seule langue, dont les codes du moteur OCR, les motifs de titres, les conventions de ponctuation et les règles de continuité. Les corrections éditoriales explicites propres à l’ouvrage gardent la priorité. Les règles croisées, par exemple la comparaison des nombres écrits dans les deux textes, sont activées par couple. Le choix du moteur, des poids et du placement CPU/GPU reste dans le fournisseur.

La normalisation Unicode, la provenance, l’ordre et la vérification de couverture restent communs au pipeline. Le lecteur EPUB transmet ses frontières structurelles et les éléments de rendu pris en charge au modèle commun. La provenance EPUB associe l’empreinte du fichier, un document du paquet et une adresse de bloc ou ancre. Les paragraphes des formats paginés conservent leurs adresses page/bloc. [Ordre de lecture EPUB](https://www.w3.org/TR/epub-33/#sec-spine-elem)

Les gabarits utilisent les rôles source et traduction pour le rendu. L’export renseigne `dc:language`, `lang` et `xml:lang` aux endroits concernés. Les libellés de l’interface et de la navigation conservent leur propre langue. Les enrichissements linguistiques, comme les couleurs des cas russes, restent des modules facultatifs. [Métadonnées de langue EPUB](https://www.w3.org/TR/epub-33/#sec-opf-dclanguage)

## Préserver les espaces de travail v1

Le modèle commun utilise des champs indépendants des langues, par exemple `source_text`, `translation_text`, `source_title` et `target_title`. La traduction courante reste dérivée de l’historique des révisions. Pour chaque format JSON dont la structure change, écrire une version explicite et conserver un lecteur de la v1. Le YAML des métadonnées et du glossaire garde un chemin de lecture pour les champs historiques. Les fichiers d’origine doivent rester disponibles si une conversion est nécessaire.

Les migrations doivent préserver le texte, la provenance, les clés des unités, les approbations, l’historique et le journal des dépenses par ouvrage. Traiter ensemble les instantanés liés et les empreintes des tâches. Une réponse v1 reste réutilisable lorsque la paire, le texte, les consignes et le fournisseur sont les mêmes et que l’empreinte historique est vérifiable. Les nouvelles requêtes portent explicitement la paire et la version de leurs consignes dans leur identité. Un changement de paire se fait dans un autre espace de travail. [Formats et points de reprise v1](../data_model.md)

Le corpus d’évaluation russe–français v1 conserve son format, ses jeux et ses empreintes. Une évaluation d’un autre couple a son propre manifeste. Les fixtures multilingues valident l’intégrité du pipeline avec des résultats fournis ou simulés. La qualité et le fonctionnement avec un modèle réel sont validés séparément pour chaque couple et configuration. [Corpus de référence](../../dataset/README.md)
