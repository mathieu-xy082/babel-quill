# Évaluation des relectures locales

## Protocole

Le lot de validation de 48 passages a été figé avant la mise au point, avec la graine `2026120803`. Le tirage couvre 18 strates, une par partie et tranche de longueur, parmi 1 300 unités dont les sorties avaient déjà été produites pour les mesures automatiques. Les unités des anciens jeux de réglage, des pilotes ou des relectures recensées ont été exclues du tirage. Les 72 paires déjà annotées ont servi de base au calibrage. [Corpus de référence](../../dataset/README.md) · [Relecture comparée des premières traductions](../local-translation-model-selection/measurements.md#relecture-bilingue-appariée-de-72-unités)

Le 7B et le 1.8B ont chacun été comparés à leur propre sortie avant relecture. L’essai a utilisé Qwen3‑4B en `Q4_K_M` avec llama.cpp `b12977`, 24 couches GPU, un créneau de 4 096 tokens et 512 tokens au maximum par réponse. Le traducteur et le relecteur ont été chargés successivement. Les essais ont repris le glossaire enrichi des premières traductions. L’empreinte SHA‑256 des poids était `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. [Révision des poids utilisée pour l’essai](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b)

## Calibrage des alertes

Le premier essai automatisé a porté sur 30 traductions déjà annotées, dont 18 comportaient une erreur majeure. Une alerte sur un ordinal a provoqué une modification injustifiée de quantité. Le calibrage a ajouté la reconnaissance d’équivalences comme « second » et l’exigence qu’une retouche résolve un signal observable sans en créer un nouveau.

En rejouant les alertes après calibrage sur les 30 traductions, deux des 18 passages avec erreur majeure ont été signalés. Ces deux cas viennent du 1.8B. Les six passages du 7B comportant une erreur majeure passent sous le seuil des alertes. Le lot volontairement enrichi en erreurs donne un diagnostic de couverture pour ces cas.

## Résultats sur le lot réservé

Les contrôles ont signalé neuf passages pour chaque modèle. La relecture anonymisée a couvert les dix passages signalés par au moins un modèle et huit témoins sans alerte, tirés au hasard. Les versions identiques ont été relues une seule fois.

| Mesure sur les 48 passages | Première traduction 1.8B | Première traduction 7B |
| --- | ---: | ---: |
| Passages signalés | 9 | 9 |
| Appels à la passe de correction | 9 | 9 |
| Appels à la passe de vérification | 8 | 8 |
| Tokens de relecture, entrée et sortie | 12 560 | 13 281 |
| Durée du run de relecture, hors chargement | 133 s | 161 s |
| Pic de RSS du relecteur observé (Mio) | 1 843 | 1 839 |
| Pic de VRAM du relecteur observé (Mio) | 2 134 | 2 134 |
| Retouches conservées par le premier réglage | 0 | 1 |
| Erreurs majeures corrigées parmi les retouches | 0 | 0 |
| Erreurs majeures introduites parmi les retouches | 0 | 1 |

La retouche a transformé une demi-heure correctement traduite en une heure. La dernière relecture a contesté le changement, mais son remplacement a été refusé par le contrôle numérique du premier réglage. Le garde-fou final rétablit la version antérieure quand une retouche est contestée et qu’aucun remplacement vérifiable ne peut être appliqué. Le rejeu des décisions enregistrées avec ce garde-fou conserve les 96 traductions d’origine. Un test de non-régression couvre aussi la reconnaissance de la demi-heure, qui déclenchait une fausse alerte.

Dans les 18 passages relus, les alertes couvrent un des trois passages avec erreur majeure du 7B et un des six du 1.8B. Les erreurs manquées comprennent une confusion sur l’identité des personnes qui agissent et un contresens sur un objet. Ces effectifs décrivent le sous-échantillon relu.

Le gain mesuré avec le garde-fou final est nul. Le rappel des alertes limite le nombre d’erreurs que les deux relectures peuvent corriger. Les rapports par passage, les décisions anonymisées et les mesures brutes restent dans `.babel-quill-work/local-translation/review-v1/`.

## Essais complémentaires sur le lot de réglage

Une retraduction ponctuelle via Hy‑MT3‑1.8B avec le paragraphe précédent en contexte a corrigé une appellation de groupe sur deux passages signalés. Sur l’autre passage, les deux contresens relevés subsistent. Les deux appels totalisent 661 tokens en entrée et en sortie. Le relecteur Qwen3 n’a corrigé aucun des deux passages au premier essai. Cet essai sur des cas déjà étudiés donne une piste pour traiter certaines alertes, avec une mesure à faire sur un nouveau lot.

Le glossaire automatique a été testé sur huit candidats d’Efremov. Le premier prompt les a tous marqués incertains. Un prompt plus permissif a proposé huit équivalents, dont certains contenaient encore du cyrillique, ajoutaient un nom de famille ou confondaient un concept général avec un concept politique précis. Le constructeur filtre le cyrillique résiduel et les ajouts de mots dans les noms. Le profil déterministe utilise le glossaire disponible. La génération est accessible avec un modèle local explicitement configuré.
