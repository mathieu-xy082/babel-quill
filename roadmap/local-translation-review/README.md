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

Le profil expérimental charge Qwen3‑4B en `Q4_K_M` via llama.cpp `b12977` avec 24 couches GPU. La vérification locale a produit une retouche structurée avec un pic de 2 112 Mio de VRAM sur une phrase fictive. [Configuration du candidat](llama-review.yaml) · [Poids et révision officiels](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b)

### 2. Construire un glossaire par ouvrage

- [x] Repérer les noms, sigles et mots récurrents à partir de plusieurs passages. Conserver les formes observées et les occurrences qui motivent les propositions.
- [x] Proposer des équivalents avec le modèle local. Donner la priorité au glossaire éditorial et conserver les candidats incertains dans l’espace de travail.
- [x] Vérifier le regroupement sur des textes fictifs et examiner les propositions sur huit candidats d’Efremov.

La commande `glossary-local` produit le glossaire et son audit. L’essai réel a révélé des propositions fragiles. Le profil de relecture utilise par défaut le glossaire disponible. La génération peut être activée dans la configuration. [Essais sur le glossaire](evaluation.md#essais-complémentaires-sur-le-lot-de-réglage)

### 3. Produire des alertes dès la première passe

- [x] Comparer les quantités, fractions, pourcentages, ordinaux, durées et dates dans les formulations reconnues. Tester les équivalences et les écarts sur des textes fictifs.
- [x] Signaler les écarts du glossaire, les sorties courtes, les vers modifiés, les négations et certains changements d’ordre des noms. Mesurer la couverture de ces signaux sur les passages déjà annotés.
- [x] Écrire un rapport d’alertes associé aux identifiants des passages et aux révisions examinées. Rapporter les traductions indisponibles et les écarts à relire.

Le jalon est validé quand une première traduction produit un rapport structuré et une liste de passages à relire, avec des tests sur les erreurs détectées et sur les formulations correctes.

### 4. Corriger les passages signalés avec llama.cpp

- [x] Corriger les pourcentages imprimés quand le russe et le français ne présentent qu’un seul écart vérifiable de ce type. Soumettre les autres alertes au modèle local.
- [x] Essayer la retraduction Hy‑MT3 et la relecture Qwen3 sur des passages signalés déjà annotés. Mesurer le coût et examiner les changements. [Essais comparatifs](evaluation.md#essais-complémentaires-sur-le-lot-de-réglage)
- [x] Valider le schéma des réponses et l’ancrage des retouches. Conserver la proposition, sa justification et la provenance dans le rapport.

Le jalon est validé quand la deuxième lecture sait corriger, justifier une traduction acceptable ou laisser une alerte ouverte.

### 5. Vérifier les retouches et terminer la chaîne

- [x] Rejouer les contrôles sur les retouches et les alertes persistantes. Rétablir la première traduction quand le relecteur conteste une retouche sans fournir de changement vérifiable.
- [x] Conserver les décisions et les alertes ouvertes. Réutiliser les points de reprise et protéger les révisions approuvées.
- [x] Enchaîner traduction, relectures ciblées et export EPUB via `run --local-config … --local-review …`. Vérifier le parcours et la reprise avec des fournisseurs simulés.

Le jalon est validé quand une exécution hors ligne produit un EPUB et un rapport de relecture, avec au plus deux relectures par passage.

### 6. Évaluer les gains de qualité et le coût réel

- [x] Utiliser les annotations historiques pour le calibrage et figer un lot inédit de 48 passages avant les ajustements.
- [x] Comparer les versions de chaque modèle à sa première traduction. Relire à l’aveugle toutes les retouches et inclure des passages signalés et sans alerte.
- [x] Rapporter les erreurs corrigées, introduites et manquées, le nombre d’appels, les tokens, la durée et les pics mémoire.

Le premier dispositif a signalé 9 passages sur 48 pour chaque modèle. Le garde-fou a écarté la seule retouche qui aurait survécu au premier réglage. Le gain mesuré est nul sur ce lot. La couverture des erreurs de sens est la limite principale. [Bilan du jalon](evaluation.md)

## Suite après l’évaluation

Conserver le glossaire éditorial partagé, les alertes déterministes comme indices de relecture et les mécanismes de reprise, d’audit et de protection des révisions approuvées. Le 7B reste le modèle de première traduction privilégié, avec le 1.8B en repli.

Réserver Qwen3‑4B et le glossaire généré aux essais activés explicitement. Qwen a validé le fonctionnement technique des réponses structurées et a contesté la retouche qui dégradait une durée. Sur le lot réservé, ses deux passes ont apporté un gain net nul avec le garde-fou final. [Résultats et limites](evaluation.md)

### 7. Tester la retraduction ponctuelle avec le contexte précédent

- [ ] Figer un nouveau lot avant le réglage. Inclure des passages signalés et des témoins, avec des erreurs de sens et de terminologie dès que possible. Réserver les deux cas déjà étudiés pour le calibrage.
- [ ] Pour un même modèle Hy‑MT3, comparer la première traduction à une retraduction sans contexte et à une retraduction avec le paragraphe russe précédent du même chapitre. Fournir ce paragraphe comme contexte et traduire uniquement le passage cible. Garder le glossaire et les réglages identiques entre les deux retraductions.
- [ ] Relire les variantes à l’aveugle et relever les erreurs majeures corrigées ou introduites, les reprises accidentelles du paragraphe précédent et le coût par correction utile.
- [ ] Intégrer la variante si le lot réservé montre un gain net de fidélité. Limiter le nombre de relances, rejouer les contrôles sur chaque proposition et conserver la première traduction quand l’amélioration reste incertaine.
