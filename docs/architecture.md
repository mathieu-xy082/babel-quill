# Architecture

```mermaid
flowchart LR
  Source["PDF, TXT ou EPUB local"] --> Extraction["Extraction et provenance"]
  Extraction --> Normalisation["Normalisation et audit"]
  Normalisation --> Segmentation["Chapitres, sections et paragraphes"]
  Segmentation --> Traduction["Lots, passes et révisions"]
  Traduction --> Validation["Contrôle d’intégralité et d’alignement"]
  Validation --> EPUB["EPUB et EPUBCheck"]
```

`extraction` retourne des pages annotées pour PDF et TXT. `preprocessing` reconstruit leurs unités et journalise les transformations significatives. Pour EPUB, le lecteur transmet les blocs déjà structurés du XHTML dans l’ordre du `spine`. L’export reconstruit le balisage depuis les fragments typés et réassocie les liens et les images à la nouvelle édition. `segmentation` attribue des clés déterministes et rattache les révisions existantes aux unités inchangées. `translation` construit les lots et valide la bijection entre requête et réponse avant d’écrire. L’alignement par identifiant repose sur le modèle documentaire et `validation`. L’enrichissement réside dans les annotations optionnelles du modèle et de l’export.

`pipeline` orchestre les étapes. `storage` écrit des instantanés par remplacement atomique et verrouille l’espace de travail pendant une commande. Portalocker applique le verrou exclusif entre processus sur Linux, macOS et Windows. Une reprise ignore les paragraphes déjà terminés pour la passe demandée. L’adaptateur OpenAI enregistre une réserve dans le journal de l’ouvrage avant tout envoi. Une réponse validée est enregistrée par empreinte de requête avant d’être intégrée au livre. Une interruption après cet enregistrement permet de reprendre le lot localement, même si le paragraphe attend d’autres sous-segments. Une interruption avant l’enregistrement peut nécessiter un nouvel envoi. La réserve précédente reste comptabilisée en l’absence de données de consommation. Le texte source reste en lecture seule et son SHA-256 est attaché aux blocs.

`babel_quill.pipeline.application.run_book` est le point d’entrée Python du parcours complet. Il retourne le chemin de l’EPUB. `progress` transmet les messages et `on_local_saved` reçoit le livre après l’enregistrement d’un lot local. Les commandes Typer utilisent les opérations de ce module. Un appelant Python tient le verrou via `with work.locked()` pendant le parcours.

La bibliothèque de bureau crée un espace de travail par ouvrage. La fenêtre Qt lance le worker via `QProcess` et reçoit des états JSON. Le worker appelle `run_book()` sous les verrous de la bibliothèque et de l’ouvrage. Il traite l’arrêt à un point de reprise et utilise le même espace à la relance. Les paquets de validation contiennent deux exécutables PyInstaller qui partagent leurs bibliothèques. Les données utilisateur restent à part. [Interface de bureau](../roadmap/graphical-interface/README.md) · [Fichiers de bibliothèque](data_model.md#bibliothèque-de-bureau)

L’export produit directement un conteneur EPUB, avec des modèles Jinja2 embarqués dans le paquet. Les dates, l’ordre des entrées et les horodatages ZIP sont stables à paramètres identiques. EPUBCheck valide le fichier temporaire avant son remplacement. Voir la [décision EPUB](decisions/001-epub.md).

Les outils d’extraction et de traduction sont injectables. Le pipeline appelle Tesseract, EPUBCheck et le serveur llama.cpp avec des arguments construits par le code. Le texte à traduire est envoyé à llama.cpp comme donnée via la boucle locale. Les empreintes des lots intègrent le couple de langues pour les tâches multilingues. Les réponses et révisions du parcours historique russe–français restent compatibles avec les espaces v1.

`llama_runtime` gère le processus serveur et le client `LlamaCppClient` vérifie le serveur et échange les requêtes HTTP sur la boucle locale. L’adaptateur `HyMTProvider` construit les prompts de première passe et conserve leurs réponses dans `llama-checkpoints`. La relecture et la génération du glossaire utilisent directement le client et définissent leurs propres requêtes JSON. La relecture conserve ses décisions dans `review-checkpoints`.
