# Traduction locale russe–français

Branche `feat/local-translation`, issue de `main` après la release `v0.1.0`.

L’objectif est de produire une première traduction littéraire du russe vers le français entièrement hors ligne après installation du moteur et téléchargement des poids. Le premier essai associe Hy‑MT3‑1.8B en GGUF `Q4_K_M` à llama.cpp avec CUDA, sur la RTX 500 Ada. Le plafond visé est de **2 500 Mo de VRAM**.

## Jalons

### 1. Mettre à jour les dépendances et préparer la configuration

Le mode de traduction locale dépendra de **llama.cpp avec CUDA** pour l’inférence et du **fichier GGUF Hy‑MT3‑1.8B `Q4_K_M`** pour la traduction. Le guide d’installation du projet couvrira ces deux dépendances d’exécution. PDM continuera de gérer l’environnement Python.

- [ ] Vérifier les versions de Python, PDM et des dépendances du projet. Appliquer les mises à jour retenues dans `pyproject.toml`, régénérer `pdm.lock` si nécessaire et vérifier la cohérence avec GitHub Actions.
- [ ] Fixer une version de référence de llama.cpp, vérifier les prérequis NVIDIA/CUDA et documenter l’installation de `llama-server`.
- [ ] Fixer la révision du dépôt de modèles, le nom exact du fichier GGUF et son empreinte SHA‑256. Documenter le téléchargement initial et stocker les poids dans un emplacement local ignoré par Git.
- [ ] Préparer un exemple de configuration sans chemin personnel. Indiquer le chemin du GGUF, l’adresse locale du serveur, la taille du contexte et le nombre de couches chargées sur le GPU. Garder les réglages propres à la machine dans l’espace de travail local.
- [ ] Vérifier `pdm lock --check`, l’installation depuis le lockfile et les contrôles du projet. La CI utilise un fournisseur simulé et s’exécute sans GPU ni téléchargement de poids.

**Jalon atteint** quand l’environnement Python est reproductible depuis le lockfile et que la version documentée de `llama-server` charge les poids vérifiés et traduit une phrase fictive sans accès Internet.

### 2. Mesurer la faisabilité sur la RTX 500 Ada

- [ ] Exécuter Hy‑MT3 dans `llama-server` sur `127.0.0.1`, avec un fichier GGUF local, une requête à la fois et un contexte initial de 2 048 tokens, dont une partie réservée à la réponse.
- [ ] Consigner la version du moteur, le pilote, l’empreinte SHA‑256 des poids et les réglages. Mesurer le pic de VRAM en charge, le débit et les éventuelles troncatures.
- [ ] Rapporter le pic GPU total, la consommation au repos et la consommation du processus si elle est disponible. Pour le premier essai, appliquer le plafond à la VRAM attribuable à l’inférence, hors consommation du bureau, et indiquer les unités de mesure.

**Jalon atteint** quand un essai est reproductible sans accès Internet et permet de déterminer si la configuration respecte le plafond. En cas de dépassement, mesurer l’effet d’un contexte plus court ou d’un transfert d’une partie des couches vers le CPU.

### 3. Évaluer la première passe sur un extrait littéraire

- [ ] Sélectionner environ 30 passages déjà traduits de *L’Heure du Taureau*, dont des dialogues, de la narration, des passages riches en termes récurrents et quelques unités longues.
- [ ] Comparer les résultats à la source russe avec l’aide des traductions existantes. Relever les contresens, omissions et ajouts, la qualité du français, la cohérence du glossaire et le respect de la structure.
- [ ] Comparer Index‑Translate‑2B et OPUS‑MT ru‑fr si le premier essai laisse une question ouverte sur la qualité, le débit ou le repli CPU. Garder les extraits et résultats dans un espace local ignoré par Git.

**Jalon atteint** quand un bilan permet de retenir une configuration de départ ou d’identifier la limite qui empêche son adoption.

### 4. Intégrer le fournisseur local

- [ ] Brancher le moteur retenu sur l’[interface de traduction existante](../../src/ruslit/translation/jobs.py). Confier au code Python les identifiants des unités et convertir les réponses en `Results` et `ProviderMetadata`.
- [ ] Ajouter une sélection explicite du fournisseur local dans la CLI, réutiliser les réglages de l’essai et fournir le glossaire de l’ouvrage comme contexte de traduction.
- [ ] Détecter les réponses vides ou tronquées et signaler les erreurs du moteur. Préserver les paragraphes terminés à la reprise, y compris après un manque de mémoire GPU. Vérifier la reprise avec un repli CPU si cette configuration est retenue.
- [ ] Tester sur des textes fictifs et un serveur simulé. Couvrir les correspondances par identifiant, la reprise et la protection des révisions approuvées.

**Jalon atteint** quand la CLI traduit et reprend un lot localement, sans clé API, et que les tests passent.

### 5. Valider la chaîne et documenter la recette

- [ ] Traduire un extrait complet en première passe avec le fournisseur local et produire un EPUB bilingue. Vérifier l’intégralité, l’alternance russe–français et la conformité EPUBCheck.
- [ ] Refaire les mesures sur un lot plus long. Documenter l’installation, les réglages validés, le préchargement des poids et l’exécution hors ligne.
- [ ] Reporter les exigences vérifiées dans la [matrice de traçabilité](../../docs/requirements_traceability.md) en conservant les identifiants existants. Lancer Ruff, mypy et pytest.

**Jalon atteint** quand la recette permet de reproduire un export local et indique les réglages et limites observés.

## Exigences à confirmer pendant les essais

| Identifiants proposés | Vérification prévue |
| --- | --- |
| `FR-LOC-001`, `FR-LOC-003` | Exécution hors ligne après installation, sans abonnement ni clé API |
| `FR-LOC-002`, `FR-LOC-009`, `FR-LOC-010` | Plafond de VRAM, mesures de performance et protocole reproductible |
| `FR-LOC-004`, `FR-LOC-005`, `FR-LOC-006`, `FR-LOC-012` | Sélection du modèle et de ses poids quantifiés, repli CPU configurable, versions et empreintes conservées |
| `FR-LOC-007`, `FR-LOC-008`, `FR-LOC-011` | Respect du glossaire, détection des troncatures et reprise après erreur de mémoire GPU |

La décision d’étendre le banc d’essai à 200–300 passages ou de spécialiser un modèle sera prise à partir du bilan littéraire et des mesures matérielles.
