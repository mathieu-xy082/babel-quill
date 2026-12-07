# Relecture automatique des traductions locales

Branche `feat/local-translation-review`, issue de `v0.2.0`.

L’objectif est de produire une édition bilingue avec une première traduction Hy‑MT3 et au plus deux relectures ciblées, entièrement hors ligne. La première passe traduit tous les passages et produit des alertes. Les deux suivantes traitent une fraction du livre. Les mesures de la branche précédente fixent la référence de départ. [Résultats de la traduction locale](../local-translation/README.md) · [Registre des problèmes observés](../local-translation/translation_issues.md)

| Passe | Périmètre | Résultat |
| --- | --- | --- |
| 1. Traduire et signaler | Tout l’ouvrage | Traduction Hy‑MT3 et alertes motivées par passage |
| 2. Corriger | Passages signalés | Corrections ciblées, décisions justifiées et alertes encore ouvertes |
| 3. Vérifier | Passages modifiés et alertes encore ouvertes | Contrôles rejoués, corrections validées et rapport des incertitudes résiduelles |

Chaque jalon donne lieu à au moins un commit. Découper les changements selon ce qui peut être relu et vérifié séparément.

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

- [ ] Figer un échantillon inédit avant de régler les alertes ou de choisir le modèle. Inclure des passages signalés et des passages sans alerte pour mesurer les erreurs qui échappent au filtre.
- [ ] Comparer la première passe, les corrections déterministes et le résultat des deux relectures sur les mêmes passages. Compter les erreurs majeures corrigées et introduites, les alertes pertinentes, les fausses alertes et les erreurs manquées.
- [ ] Mesurer la part des passages relus à chaque passe, les tokens, la durée et le pic de VRAM. Reporter les résultats et les cas qui restent difficiles dans la feuille de route.

Le jalon est validé quand le bilan permet de décider quelle stratégie améliore la fidélité tout en limitant le volume envoyé aux deux relectures.
