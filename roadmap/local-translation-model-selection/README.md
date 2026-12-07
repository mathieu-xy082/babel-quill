# Choix automatique du modèle de traduction locale

Branche `feat/local-translation-model-selection`, issue de `main` à la version `v0.2.0`.

Le mode automatique privilégie **Hy‑MT3‑7B en `Q4_K_M`** lorsque la machine peut le faire tourner dans les limites configurées. **Hy‑MT3‑1.8B en `Q4_K_M`** prend le relais lorsque les ressources sont plus serrées. llama.cpp répartit les couches entre GPU et CPU selon la VRAM et la RAM disponibles. Le choix reste explicable et l’exécution se fait hors ligne avec les poids installés localement.

Sur FLORES‑200 à 33 langues, Tencent rapporte un score TransRubric de 90,45 pour le 7B et de 81,16 pour le 1.8B à quantification identique. Ce résultat motive la priorité donnée au 7B. Le gain de fidélité et le coût de l’exécution hybride seront mesurés sur les mêmes passages d’Efremov. Le 1.8B constitue la référence locale déjà mesurée. [Résultats de Tencent](https://arxiv.org/html/2611.27673v2#S3.SS9) · [Mesures locales sur Efremov](../local-translation/README.md)

Chaque jalon donne lieu à au moins un commit. Découper les changements selon ce qui peut être relu et vérifié séparément.

## Jalons

### 1. Préparer les profils et mesurer la faisabilité du 7B

- [x] Déclarer les profils 7B et 1.8B avec leurs fichiers GGUF, versions et empreintes SHA‑256. Réutiliser la configuration existante de llama.cpp et documenter l’installation locale des poids. Déclarer dans PDM les dépendances Python éventuellement nécessaires.
- [x] Tester le 7B sur la RTX 500 Ada avec plusieurs nombres de couches GPU et le reste sur CPU. Partir d’un seul créneau de 3 072 tokens et d’une limite de sortie de 1 200 tokens.
- [x] Mesurer la mémoire au chargement et pendant la génération, le débit et les éventuelles troncatures sur des passages courts et longs. Distinguer les poids, le cache de contexte et les buffers. Respecter le plafond de départ de 2 500 Mo pour le processus GPU.

Sur la RTX 500 Ada, le 7B a terminé les deux passages à 11 couches GPU avec un pic de 2 222 Mio. Le 1.8B entièrement sur GPU a atteint 1 582 Mio. [Profils et tableau de mesures](measurements.md)

### 2. Détecter les ressources et expliquer le choix

- [x] Détecter la RAM disponible sur Linux, les limites mémoire du cgroup v2 et la VRAM disponible sur les GPU NVIDIA visibles. Traiter le cas où le GPU ou sa mesure est indisponible.
- [x] Estimer l’enveloppe de chaque profil à partir des poids, du contexte et du nombre de créneaux. Garder une marge en RAM et en VRAM pour les autres applications et respecter le plafond configuré. Calibrer les marges sur les mesures du premier jalon.
- [x] Afficher le modèle et la répartition proposés, les ressources détectées et la raison du choix. Donner un aperçu avec `translate-local --dry-run` et conserver la configuration explicite d’un serveur lancé manuellement.

Le jalon est validé quand des configurations fictives avec GPU disponible, VRAM occupée, RAM limitée ou CPU seul donnent des choix vérifiables.

### 3. Faire appliquer la répartition par llama.cpp

- [x] Lancer une instance locale avec le fichier, le contexte et le nombre de couches GPU retenus. Utiliser les capacités de placement de llama.cpp et vérifier le profil effectivement chargé.
- [x] Essayer d’abord une répartition compatible pour le 7B. Si aucun profil 7B valide ne tient dans l’enveloppe, essayer le 1.8B. Quand les deux profils sont indisponibles, expliquer la contrainte ou le fichier local manquant.
- [x] En cas d’échec de chargement, libérer les ressources du serveur lancé par l’outil et essayer le profil compatible suivant. Fonder les budgets sur les pics observés et conserver une marge.

Le jalon est validé quand le mode automatique charge le modèle prévu sur des hôtes représentatifs, avec un repli vérifié après un échec simulé.

### 4. Intégrer le mode automatique à la traduction

- [x] Donner accès au mode automatique depuis `translate-local` et `run --local-config`. Les fichiers qui sélectionnent un modèle précis continuent de fonctionner.
- [x] Enregistrer le modèle, la quantification, les poids et la configuration effective dans les métadonnées des révisions. Associer les points de reprise au profil qui les a produits et tracer tout changement de modèle en cours d’ouvrage.
- [x] Tester le démarrage sans GPU, la reprise après interruption, les poids absents ou invalides et le changement de mémoire disponible. Actualiser le guide d’utilisation et la matrice de traçabilité.

La chaîne a exporté un EPUB d’essai sur un texte fictif avec le 7B à 11 couches sur la RTX. Une seconde recette a produit un EPUB avec le 1.8B en mode CPU, avec un budget GPU de zéro et le 7B absent du répertoire des poids. La reprise et le repli après un échec de chargement sont vérifiés avec des fournisseurs simulés. [Configuration automatique](llama-auto.yaml) · [Guide utilisateur](../../docs/user_guide.md#choix-automatique-du-modèle-local)

### 5. Comparer les modèles et valider la règle finale

- [ ] Comparer les deux modèles sur les 1 808 unités du corpus de référence issu de `lot-010`, avec le même glossaire et des conditions comparables. Réutiliser les sorties 1.8B produites avec les mêmes réglages d’évaluation. Mesurer le chrF2 et le respect du glossaire sur le corpus complet, puis appliquer la grille de gravité sur un échantillon commun représentatif. [Protocole du corpus](../../dataset/README.md)
- [ ] Mesurer le débit, les pics RAM et VRAM et la couverture. Vérifier le choix sur plusieurs enveloppes de ressources, y compris avec GPU partiellement occupé et en mode CPU.
- [ ] Documenter les configurations où le 7B est privilégié et celles où le 1.8B prend le relais. Reporter les mesures et utiliser les seuils validés dans les profils livrés.

Le jalon est validé quand le choix automatique reflète les capacités de la machine et que le bilan chiffre le gain de qualité et le coût du 7B en mode hybride.

Sur le pilote de 27 unités, le 7B obtient 60,59 en chrF2 et le 1.8B obtient 57,33. Les deux terminent les 27 passages. Le débit médian du 7B hybride est de 7,9 tokens/s contre 67,4 pour le 1.8B sur GPU. La comparaison complète et la relecture bilingue restent ouvertes. [Protocole et résultats du pilote](measurements.md#pilote-comparatif-sur-27-unités)
