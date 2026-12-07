# Relecture automatique des traductions locales

Branche `feat/local-translation-review`, issue de `v0.2.0`.

L’objectif est de produire une édition bilingue avec une première traduction Hy‑MT3 et au plus deux relectures ciblées, entièrement hors ligne. La première passe traduit tous les passages et produit des alertes. Les deux suivantes traitent une fraction du livre. Les mesures de la branche précédente fixent la référence de départ. [Résultats de la traduction locale](../local-translation/README.md) · [Registre des problèmes observés](../local-translation/translation_issues.md)

| Passe | Périmètre | Résultat |
| --- | --- | --- |
| 1. Traduire et signaler | Tout l’ouvrage | Traduction Hy‑MT3 et alertes motivées par passage |
| 2. Corriger | Passages signalés | Corrections ciblées, décisions justifiées et alertes encore ouvertes |
| 3. Vérifier | Passages modifiés et alertes encore ouvertes | Contrôles rejoués, corrections validées et rapport des incertitudes résiduelles |

Chaque jalon donne lieu à au moins un commit. Découper les changements selon ce qui peut être relu et vérifié séparément.

## Mesure de départ sur le corpus de référence

La relecture bilingue élargie réutilise les sorties enregistrées au jalon 7 de la branche précédente. Le tirage a été figé avant relecture avec la graine `20261207` et une allocation proportionnelle par partie. L’assistant a comparé les sorties au russe, avec recours au contexte ou à la référence française pour lever les ambiguïtés.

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

- [ ] Intégrer à `translate-local` et à `run --local-config` le profil évalué avec Hy‑MT3 `Q4_K_M`, 3 072 tokens de contexte et une limite de sortie de 1 200 tokens.
- [ ] Centraliser la sélection des entrées du glossaire, de leurs formes fléchies et de leurs sigles. Vérifier que le banc d’essai et les commandes de traduction envoient les mêmes termes.
- [ ] Définir la configuration des passes locales et déclarer dans PDM les dépendances Python nécessaires. Conserver les versions et empreintes des modèles et du moteur utilisés. Mesurer la mémoire utilisée dans l’enveloppe de 2 500 Mo de VRAM du projet, en chargeant les modèles successivement si nécessaire.

Le jalon est validé quand la commande habituelle traite un passage long, réutilise ses points de reprise et applique les variantes déclarées dans le glossaire.

### 2. Construire un glossaire par ouvrage

- [ ] Repérer dans le texte source les noms propres, les sigles et les termes récurrents. Regrouper les variantes et conserver les occurrences qui justifient chaque proposition.
- [ ] Proposer les équivalents français à partir de plusieurs occurrences. Conserver les termes fournis dans les règles éditoriales et signaler les propositions ambiguës avant leur application à l’ensemble de l’ouvrage.
- [ ] Évaluer la couverture et les faux rapprochements sur des textes fictifs et sur le corpus local de référence. Conserver les glossaires d’ouvrages dans les espaces locaux ignorés par Git.

Le jalon est validé quand un ouvrage sans glossaire initial obtient un glossaire reproductible et que les termes ambigus restent identifiables.

### 3. Produire des alertes dès la première passe

- [ ] Comparer les quantités, fractions, pourcentages, ordinaux et dates du russe et du français, y compris les nombres écrits en lettres. Tester les formulations équivalentes et les confusions relevées dans le registre.
- [ ] Signaler les écarts de noms et de glossaire, les sorties anormalement courtes et les écarts de structure. Étudier des signaux ciblés pour les omissions et les inversions de relations à partir des cas documentés.
- [ ] Associer chaque alerte à l’identifiant du passage, à la révision examinée et aux fragments utiles. Préserver la distinction entre une erreur de génération et un doute sur le sens d’une sortie complète.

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

- [ ] Calibrer la grille sur un petit lot d’exemples, avec des cas limites. Figer un échantillon inédit avant de régler les alertes ou de choisir le modèle. Inclure des passages signalés et des passages sans alerte pour mesurer les erreurs qui échappent au filtre.
- [ ] Comparer la première passe, les corrections déterministes et le résultat des deux relectures sur les mêmes passages. Compter les erreurs majeures corrigées et introduites, les alertes pertinentes, les fausses alertes et les erreurs manquées.
- [ ] Mesurer la part des passages relus à chaque passe, les tokens, la durée et le pic de VRAM. Reporter les résultats et les cas qui restent difficiles dans la feuille de route.

Le jalon est validé quand le bilan permet de décider quelle stratégie améliore la fidélité tout en limitant le volume envoyé aux deux relectures.
