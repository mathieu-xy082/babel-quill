# Relecture automatique des traductions locales

Branche `feat/local-translation-review`, basée sur `main` à la version `v0.3.0`.

L’objectif est de produire une édition bilingue avec une première traduction Hy‑MT3 et au plus deux relectures automatiques ciblées, entièrement hors ligne. Le sélecteur livré en `v0.3.0` privilégie Hy‑MT3‑7B en `Q4_K_M` quand les ressources le permettent et utilise le 1.8B en repli. La première passe traduit tous les passages et produit des alertes. Les relectures traitent les passages signalés, les retouches et les alertes encore ouvertes. Elles utilisent des contrôles déterministes et font appel à un modèle local via llama.cpp lorsque le jugement bilingue le demande. [Mode automatique](../../docs/user_guide.md#choix-automatique-du-modèle-local) · [Registre des problèmes observés](../local-translation/translation_issues.md)

| Passe | Périmètre | Résultat |
| --- | --- | --- |
| 1. Traduire et signaler | Tout l’ouvrage | Traduction Hy‑MT3 avec profil enregistré et alertes motivées par passage |
| 2. Corriger | Passages signalés | Corrections ciblées, décisions justifiées et alertes encore ouvertes |
| 3. Vérifier | Passages modifiés et alertes encore ouvertes | Contrôles rejoués, corrections validées et rapport des incertitudes résiduelles |

Chaque jalon donne lieu à au moins un commit. Découper les changements selon ce qui peut être relu et vérifié séparément.

## Mesure de départ sur le corpus de référence

Le 7B est la référence principale pour mesurer l’apport des relectures. Sur les mêmes 72 unités relues à l’aveugle, avec un seul créneau par modèle, le 7B présente 6 passages avec au moins une erreur majeure, contre 18 pour le 1.8B. Les taux pondérés par partie et longueur sont de 8,3 % et 25,1 %. Une seule relecture assistée a produit ces annotations.

Sur les 1 808 unités du corpus, les deux modèles ont terminé toutes les générations. Le 7B obtient 61,94 en chrF2 et le 1.8B obtient 58,25. Le chrF2 mesure la proximité à la traduction française de référence. Les annotations bilingues mesurent les écarts de sens et de registre. Pour évaluer une correction, prendre comme point de départ la première traduction du même modèle et du même passage. [Bilan complet du 7B et du 1.8B](../local-translation-model-selection/measurements.md)

### Mesures historiques du 1.8B

La relecture bilingue élargie réutilise les sorties enregistrées au jalon 7 de la branche de traduction locale. Le tirage a été figé avant relecture avec la graine `20261207` et une allocation proportionnelle par partie. L’assistant a comparé les sorties au russe, avec recours au contexte ou à la référence française pour lever les ambiguïtés.

Le relevé historique retient les écarts jugés majeurs par l’assistant. Il compte un passage dès qu’il contient au moins un écart de ce type, puis dénombre séparément les erreurs qu’il contient. Les défauts mineurs de français, de style et de terminologie ont été relevés ponctuellement. Leur fréquence reste inconnue.

Le jugement portait sur l’écart de sens entre le russe et le français. Cinq véhicules devenant une quinzaine constitue une erreur majeure. L’accord fautif dans « un simple analyse » gêne la lecture, tout en laissant l’information compréhensible. L’hélicoptère rendu par le nom opaque « Vintolat » a été compté comme majeur, car le moyen de transport disparaît pour le lecteur francophone. Ce dernier exemple montre la part de jugement dans l’application du seuil.

| Population et profil | Passages relus | Passages relus avec une erreur majeure | Taux estimé dans la population | Intervalle d’échantillonnage à 95 % |
| --- | ---: | ---: | ---: | ---: |
| Corpus complet, Q4 avec glossaire enrichi | 96/1 808 | 27 | 28,0 % | 19,3–36,7 % |
| Sorties complètes du jeu réservé, Q4 initial | 95/238 | 38 | 37,0 % | 28,7–45,2 % |
| Sorties complètes du jeu réservé, Q4 avec glossaire enrichi | 95/238 | 38 | 37,0 % | 28,7–45,2 % |

Le tirage du corpus complet couvre neuf parties, 3 702 mots russes et 34 erreurs majeures observées, dont 32 erreurs d’exactitude et deux omissions. Après pondération par partie, cela correspond à 9,5 erreurs majeures pour 1 000 mots russes. Le jeu réservé a été traité avec un créneau de 2 048 tokens et 768 tokens de sortie. Le corpus complet a été traité avec trois créneaux de 3 072 tokens et 1 200 tokens de sortie. Les deux estimations décrivent chacune leur jeu et leur exécution.

Pour la comparaison sur le jeu réservé, la relecture couvre 72 des 215 unités complètes à requête identique et toutes les 23 paires complètes à requête modifiée. Les annotations des 23 paires proviennent de la relecture précédente. Les poids restituent la proportion réelle de ces groupes dans les 238 sorties complètes. On estime 9,2 erreurs majeures pour 1 000 mots russes avec le réglage initial et 9,1 avec le glossaire enrichi. Deux passages tronqués figurent séparément dans le bilan de couverture.

Les intervalles approximatifs reflètent l’incertitude du tirage stratifié, avec correction de population finie. La notation provient d’une seule relecture assistée. Le recalcul de chrF2 retrouve 58,25 sur les 1 808 unités et, sur les 238 sorties complètes communes du jeu réservé, 59,31 pour Q4 initial et 59,21 avec le glossaire enrichi. Les identifiants tirés, les annotations et les résultats détaillés sont conservés dans `.ruslit-work/local-translation/representative-review-v1/`.

### Grille pour les prochaines évaluations

| Verdict | Critère de décision |
| --- | --- |
| Acceptable | Le sens et le registre sont préservés. Une autre formulation relèverait d’une préférence éditoriale. |
| Erreur mineure | Une retouche améliore le français, la cohérence terminologique ou un détail de sens. Le lecteur peut toujours comprendre correctement la scène et les faits qui comptent dans le passage. |
| Erreur majeure | La traduction induit une lecture erronée d’une information significative ou empêche de la retrouver dans le contexte. Évaluer notamment qui agit, sur qui, dans quel sens, en quelle quantité et pour quelle raison. |

Annoter chaque écart avec sa catégorie, sa gravité et les fragments russe et français qui motivent la décision. Marquer les cas indécis comme incertains pour les reprendre lors du calibrage. Compter les troncatures dans la couverture. Rapporter les erreurs mineures et majeures par 1 000 mots russes en complément de la proportion de passages touchés. [Grille de gravité du MQM Council](https://www.themqm.org/mqm-pillars/the-mqm-scoring-models/#22-error-annotation-values)

## Jalons

### 1. Préparer la configuration et le profil de traduction

- [x] Livré en `v0.3.0`. Lancer la première passe avec la sélection automatique via `translate-local` et `run --local-config`, avec un créneau de 3 072 tokens et une limite de 1 200 tokens de sortie. Réutiliser la provenance et les points de reprise du profil choisi.
- [x] Partager la sélection du glossaire et de ses formes russes entre la CLI et le banc d’essai. Déclarer les formes fléchies et les sigles dans le champ `forms`.
- [x] Définir la configuration locale des relectures. Vérifier le chargement du candidat bilingue et son budget VRAM sur une phrase fictive. Conserver les empreintes des poids et la version du moteur. La configuration utilise les dépendances Python existantes.

Le profil de relecture initial charge Qwen3‑4B en `Q4_K_M` via llama.cpp `b12977` avec 24 couches GPU. La vérification locale a produit une retouche structurée avec un pic de 2 112 Mio de VRAM sur une phrase fictive. Le choix du modèle de relecture dépend de l’évaluation du jalon 4. [Configuration du candidat](llama-review.yaml) · [Poids et révision officiels](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b)

### 2. Construire un glossaire par ouvrage

- [ ] Repérer dans le texte source les noms propres, les sigles et les termes récurrents. Regrouper les variantes et conserver les occurrences qui justifient chaque proposition.
- [ ] Proposer les équivalents français à partir de plusieurs occurrences. Conserver les termes fournis dans les règles éditoriales et signaler les propositions ambiguës avant leur application à l’ensemble de l’ouvrage.
- [ ] Évaluer la couverture et les faux rapprochements sur des textes fictifs et sur le corpus local de référence. Conserver les glossaires d’ouvrages dans les espaces locaux ignorés par Git.

Le jalon est validé quand un ouvrage sans glossaire initial obtient un glossaire reproductible et que les termes ambigus restent identifiables.

### 3. Produire des alertes dès la première passe

- [ ] Comparer les quantités, fractions, pourcentages, ordinaux et dates du russe et du français, y compris les nombres écrits en lettres. Tester les formulations équivalentes et les confusions relevées dans le registre.
- [ ] Signaler les écarts de noms et de glossaire, les sorties anormalement courtes et les écarts de structure. Utiliser les cas annotés des deux modèles pour tester des signaux d’omission et d’inversion des rôles dans une action.
- [ ] Associer chaque alerte à l’identifiant du passage, à la révision examinée et aux fragments utiles. Indiquer si elle porte sur un échec de génération ou sur un doute concernant le sens d’une sortie complète.

Le jalon est validé quand une première traduction produit un rapport structuré et une liste de passages à relire, avec des tests sur les erreurs détectées et sur les formulations correctes.

### 4. Corriger les passages signalés avec llama.cpp

- [ ] Implémenter les corrections déterministes lorsque l’écart et la retouche sont vérifiables. Utiliser une proposition locale pour les alertes qui exigent un jugement bilingue.
- [ ] Comparer, sur un échantillon de mise au point, Hy‑MT3 en retraduction ponctuelle et un modèle bilingue local capable de suivre des consignes de relecture. Évaluer les erreurs résolues, les erreurs introduites, les tokens, la durée et la VRAM avant de retenir un modèle.
- [ ] Valider les réponses structurées et appliquer des retouches limitées aux fragments concernés. Conserver le passage source, la proposition et la décision dans l’historique.

Le jalon est validé quand la deuxième lecture sait corriger, justifier une traduction acceptable ou laisser une alerte ouverte.

### 5. Vérifier les retouches et terminer la chaîne

- [ ] Rejouer les contrôles sur les versions modifiées et les alertes persistantes. Faire vérifier localement les cas qui exigent encore une décision.
- [ ] Conserver le rapport des alertes ouvertes à l’issue de cette dernière lecture. Vérifier la reprise après interruption, l’absence de révisions dupliquées et la protection des révisions approuvées.
- [ ] Enchaîner la traduction, les deux relectures et l’export EPUB depuis le point d’entrée habituel et vérifier l’intégrité du fichier exporté.

Le jalon est validé quand une exécution hors ligne produit un EPUB et un rapport de relecture, avec au plus deux relectures par passage.

### 6. Évaluer les gains de qualité et le coût réel

- [ ] Utiliser les 72 paires déjà annotées et leurs cas limites pour calibrer la grille et les alertes. Réserver un échantillon inédit avant les ajustements. À l’évaluation, relire des passages signalés et des passages sans alerte pour estimer les erreurs qui échappent au filtre.
- [ ] Pour chaque modèle de première passe, évaluer les mêmes passages avant correction, après les corrections déterministes et après chacune des deux relectures. Compter les erreurs majeures corrigées, introduites et manquées, ainsi que les alertes pertinentes et les fausses alertes. Appliquer la même grille de gravité à toutes les étapes.
- [ ] Mesurer le volume envoyé à chaque relecture, les tokens, la durée et les pics de RAM et de VRAM. Rapporter le coût de chaque passe en plus du coût de la première traduction et documenter les cas qui restent difficiles.

Le jalon est validé quand le bilan permet de décider quelle stratégie améliore la fidélité tout en limitant le volume envoyé aux deux relectures.
