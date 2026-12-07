# Traduction locale russe–français

Branche `feat/local-translation`, issue de `main` après la release `v0.1.0`.

L’objectif est de produire une première traduction littéraire du russe vers le français entièrement hors ligne après installation du moteur et téléchargement des poids. Le premier essai associe Hy‑MT3‑1.8B en GGUF `Q4_K_M` à llama.cpp avec CUDA, sur la RTX 500 Ada. Le plafond visé est de **2 500 Mo de VRAM**.

## Jalons

### 1. Mettre à jour les dépendances et préparer la configuration

Le mode de traduction locale dépendra de **llama.cpp avec CUDA** pour l’inférence et du **fichier GGUF Hy‑MT3‑1.8B `Q4_K_M`** pour la traduction. Le guide d’installation du projet couvrira ces deux dépendances d’exécution. PDM continuera de gérer l’environnement Python.

- [x] Vérifier les versions de Python, PDM et des dépendances du projet. Python 3.12.3 et PDM 2.29.4 ont réinstallé le projet depuis le lockfile existant.
- [x] Fixer llama.cpp `b12977` et les bibliothèques d’exécution CUDA 12.8. Vérifier la détection de la RTX 500 Ada avec le pilote NVIDIA 615.71.09.
- [x] Épingler la révision, le fichier GGUF et son SHA‑256 dans le [guide d’installation](../../docs/user_guide.md#installer-le-moteur-de-traduction-locale). Conserver les poids vérifiés dans `.ruslit-work/`.
- [x] Ajouter la [configuration d’exemple](llama-server.env.example) pour le chemin du modèle, l’adresse locale et les réglages du serveur.
- [x] Vérifier `pdm lock --check`, `pdm sync -G dev`, Ruff, mypy et pytest. La CI utilise un fournisseur simulé et s’exécute sans GPU ni téléchargement de poids.

**Jalon atteint** quand l’environnement Python est reproductible depuis le lockfile et que la version documentée de `llama-server` charge les poids vérifiés et traduit une phrase fictive sans accès Internet.

Vérifié le 7 décembre 2026 avec `llama-server --offline`. Hy‑MT3 a traduit la phrase fictive avec un arrêt normal. Pytest a terminé avec 30 tests réussis et le test OCR ignoré faute de Tesseract.

### 2. Mesurer la faisabilité sur la RTX 500 Ada

- [x] Exécuter Hy‑MT3 dans `llama-server` sur `127.0.0.1`, avec le GGUF local, une requête à la fois, un contexte de 2 048 tokens et des réponses limitées à 512 tokens.
- [x] Mesurer le débit et les troncatures sur cinq passages fictifs, avec trois répétitions, sur le moteur et le pilote du premier jalon.
- [x] Rapporter les pics VRAM du processus et du GPU entier ainsi que la mesure au repos. Appliquer le plafond à la VRAM du processus d’inférence.

**Jalon atteint** quand un essai est reproductible sans accès Internet et permet de déterminer si la configuration respecte le plafond. En cas de dépassement, mesurer l’effet d’un contexte plus court ou d’un transfert d’une partie des couches vers le CPU.

Le 7 décembre 2026, les 33 couches ont été chargées sur la RTX 500 Ada. Le pic observé de `llama-server` était de **1 520 Mio**, soit **1 594 Mo**. La carte entière a atteint **2 984 Mio**, contre **1 448 Mio** avant le démarrage. `nvidia-smi` a échantillonné toutes les 100 ms. Le débit médian était de **66 tokens générés par seconde** et les quinze réponses se sont terminées normalement. Le passage le plus long comptait 529 tokens en entrée et 457 en sortie.

Pour reproduire le test, démarrer les deux mesures avant de lancer le serveur selon le [guide](../../docs/user_guide.md#installer-le-moteur-de-traduction-locale). Utiliser le PID du serveur pour lire le pic dans la mesure par processus.

```bash
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv -lms 100
nvidia-smi --query-compute-apps=pid,used_gpu_memory --format=csv -lms 100
```

Avec le serveur en fonctionnement, exécuter trois fois la commande en changeant le nom du rapport.

```bash
pdm run python benchmarks/local_translation.py benchmarks/fixtures/ru-fr.json \
  .ruslit-work/local-translation/mesure-1.jsonl
```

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
