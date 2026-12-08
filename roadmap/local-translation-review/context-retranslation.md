# Retraduction ponctuelle avec le paragraphe précédent

## Protocole

Sur le corpus Efremov v1, le tirage a écarté les anciens lots de réglage, les passages déjà relus et le lot de validation des deux relectures. Il a retenu les cibles de 8 à 85 mots dont le paragraphe précédent, dans la même partie, compte de 4 à 100 mots. Parmi les 985 unités éligibles, le tirage a retenu 12 passages avec une alerte de glossaire, 8 avec d’autres alertes et 12 sans alerte. La graine `2026120807` fixe le tirage. Les 32 cibles couvrent huit parties et 966 mots russes. Le contexte ajouté représente 1 104 mots russes. Les résultats décrivent ce lot à quotas, qui donne davantage de place aux alertes de glossaire.

La comparaison utilise la sortie d’origine du Hy‑MT3‑7B en `Q4_K_M`, une relance avec la requête d’origine et une relance avec le paragraphe russe précédent dans un bloc de contexte. Les deux relances ont la même graine de génération, les mêmes termes du glossaire, un créneau de 3 072 tokens et une limite de 1 200 tokens en sortie avec llama.cpp `b12977`. L’ordre des requêtes est tiré dans chaque paire. La première session a produit 18 paires à 11 couches GPU. À la reprise, la mémoire libre sur la RTX 500 Ada a conduit à utiliser huit couches pour chacune des deux relances des 14 paires restantes. [Protocole du corpus](../../dataset/README.md) · [Mesures de la première traduction 7B](../local-translation-model-selection/measurements.md)

Les variantes ont été anonymisées par passage. Les sorties identiques ont été relues une seule fois. La relecture vérifie la fidélité au russe selon la grille de gravité du projet et relève les informations reprises du paragraphe précédent. Les identifiants, les traductions, les annotations et les mesures brutes restent dans `.babel-quill-work/local-translation/review-v2-context/`. [Grille de relecture](README.md#grille-pour-les-prochaines-évaluations)

## Résultats

Une relecture a couvert les 62 sorties distinctes. Les trois variantes ont terminé les 32 générations. La relance à l’identique reproduit 28 sorties sur 32 caractère pour caractère et retrouve les quatre mêmes passages avec une erreur majeure. La relance contextuelle modifie 26 sorties par rapport à la première traduction.

| Mesure sur les 32 passages | Première traduction | Relance sans contexte | Relance avec contexte |
| --- | ---: | ---: | ---: |
| Passages avec au moins une erreur majeure | 4 | 4 | 4 |
| Erreurs majeures | 4 | 4 | 4 |
| Erreurs mineures | 22 | 21 | 15 |
| Reprises du paragraphe précédent | 0 | 0 | 1 |
| chrF2 sur les références communes | 60,36 | 60,34 | 59,85 |
| Tokens d’entrée | 4 391 | 4 391 | 8 947 |
| Tokens de sortie | 2 494 | 2 497 | 2 521 |

Par rapport à chacune des deux autres variantes, le contexte supprime une erreur majeure et en introduit une. Dans un passage à 11 couches GPU, le contexte fait retrouver l’atterrissage sur la côte, que les deux autres sorties rendent par un amarrage. Dans un passage à huit couches, il ajoute une réplique entière du paragraphe précédent avant la réponse du personnage. Le détecteur automatique de reprise fondé sur chrF2 n’a pas signalé cet ajout partiel. Les termes prescrits sont retrouvés au même taux dans les trois variantes, à raison de 39 occurrences sur 42.

Les appels sans contexte ont pris 370 s au total, contre 405 s avec contexte, soit environ 9 % de plus. Le contexte a un peu plus que doublé le nombre de tokens d’entrée. La relance contextuelle a utilisé 11 468 tokens au total pour une correction majeure et une régression majeure. Les mesures prises après chaque génération ont atteint 4 696 Mio de RAM résidente et 2 224 Mio de VRAM sur l’ensemble de la comparaison.

## Décision

Le gain net sur les erreurs majeures est nul sur ce lot. En simulant la règle qui accepte une sortie complète lorsqu’elle résout une alerte existante sans en créer, aucune relance contextuelle n’aurait été retenue. La correction d’amarrage en atterrissage passe sous le seuil des contrôles déterministes. La relance contextuelle reste disponible dans le banc d’essai.
