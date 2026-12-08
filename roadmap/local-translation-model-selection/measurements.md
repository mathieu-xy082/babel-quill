# Mesures des profils Hy‑MT3

## Profils de référence

Les deux profils utilisent les poids GGUF `Q4_K_M` publiés par Tencent et le serveur llama.cpp `b12977`. Le 1.8B est déjà couvert par le guide d’installation. Le 7B est téléchargé séparément, puis vérifié avant d’être renommé. Les poids et les sorties restent sous `.babel-quill-work/`. [Installation du moteur et du 1.8B](../../docs/user_guide.md#installer-le-moteur-de-traduction-locale)

| Profil | Taille en octets | SHA‑256 |
| --- | ---: | --- |
| [Hy‑MT3‑7B à la révision 4447cb3](https://huggingface.co/tencent/Hy-MT3-7B-GGUF/blob/4447cb3fa166b0a9b7219fe942a7fa979ac46423/Hy-MT3-7B-Q4_K_M.gguf) | 5 145 531 232 | `e08a5098918c6615e1a84fbe714637237bfdc832e17761bdde4bb65878eb17c9` |
| [Hy‑MT3‑1.8B à la révision 0296962](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/blob/02969629feae5b30a9c084179517a5de188f8862/Hy-MT3-1.8B-Q4_K_M.gguf) | 1 348 432 160 | `bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942` |

```bash
(
  set -e
  babel_quill_models=.babel-quill-work/local-translation/models
  babel_quill_gguf=Hy-MT3-7B-Q4_K_M.gguf
  mkdir -p "$babel_quill_models"
  cd "$babel_quill_models"
  curl --fail --location --continue-at - --output "$babel_quill_gguf.part" \
    "https://huggingface.co/tencent/Hy-MT3-7B-GGUF/resolve/4447cb3fa166b0a9b7219fe942a7fa979ac46423/$babel_quill_gguf"
  printf '%s  %s\n' e08a5098918c6615e1a84fbe714637237bfdc832e17761bdde4bb65878eb17c9 \
    "$babel_quill_gguf.part" | sha256sum --check
  mv -n "$babel_quill_gguf.part" "$babel_quill_gguf"
)
```

Le moteur et les poids sont des dépendances d’exécution locales. La sélection des profils utilise la bibliothèque standard de Python et Pydantic, déjà déclaré dans PDM.

## Protocole sur la RTX 500 Ada

Essais le 8 décembre 2026 sur un Intel Core Ultra 7 165H et une RTX 500 Ada Laptop de 4 094 Mio, pilote NVIDIA 615.71.09. Un seul créneau de 3 072 tokens, 1 200 tokens de sortie au maximum, lots de calcul de 128 tokens et 8 fils CPU. Les mesures distinguent le chargement de la génération. `nvidia-smi` relève la VRAM du processus et `/proc/PID/status` donne sa mémoire résidente (RSS). La VRAM totale de la carte comprend aussi la session graphique.

Les essais utilisent un passage de 15 mots russes et le plus long du corpus de référence, de 354 mots russes. Les mêmes instructions et le même glossaire sont transmis aux deux modèles. Le banc d’essai accepte `--max-tokens 1200 --timeout 300`, car le délai historique de 120 s est trop court pour certains passages du 7B en mode hybride. Les journaux détaillés de mesure sont dans `.babel-quill-work/local-translation/model-selection/`.

| Profil | Couches GPU | Pic RSS au chargement / en génération (Mio) | Pic VRAM au chargement / en génération (Mio) | Débit sur le passage court / long (tokens/s) | Fins normales |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1.8B | 33/33 | 1 672 / 720 | 1 576 / 1 582 | 64,4 / 63,6 | 2/2 |
| 1.8B | 0/33 | 1 876 / 1 947 | 98 / 106 | 21,6 / — | 1/1 |
| 7B | 0/33 | 5 710 / 5 779 | 152 / 160 | 6,3 / — | 1/1 |
| 7B | 8/33 | 5 320 / 4 776 | 1 740 / 1 774 | 8,0 / — | 1/2 |
| 7B | 11/33 | 5 321 / 4 347 | 2 194 / 2 222 | 8,7 / 6,9 | 2/2 |
| 7B | 12/33 | 5 321 / 4 191 | 2 350 / 2 380 | 7,5 / — | 1/2 |

Les variantes à 8 et 12 couches ont atteint le délai HTTP de 120 s sur le passage long. Ces essais renseignent les pics mémoire observés et le débit du passage court. La variante à 11 couches a terminé le passage long en 133 s avec 870 tokens générés, grâce au délai de 300 s. Les contrôles à zéro couche se limitent au passage court. Le moteur CUDA du banc d’essai réserve encore de la VRAM avec ce réglage. Le lancement automatique en mode CPU masque les périphériques CUDA et utilise `--device none`.

Pour le 7B à 11 couches, llama.cpp rapporte 1 911 Mio de poids, 120 Mio de cache de contexte et 76 Mio de buffers de calcul sur le GPU. Il rapporte aussi 3 521 Mio de poids mappés et 264 Mio de cache de contexte côté CPU. Les budgets du sélecteur partent du pic RSS au chargement et du pic VRAM en génération. Avec le plafond de 2 384 Mio, l’enveloppe retenue est de 2 340 Mio pour 11 couches. Le profil de 12 couches, à 2 450 Mio avec marge, s’applique seulement si le plafond est relevé et si cette mémoire est libre.

## Pilote comparatif sur 27 unités

L’échantillon couvre le prologue et les huit chapitres du corpus v1, soit 688 mots russes. Dans chacune des neuf parties, le tirage prend une unité de 4 à 15 mots, une de 16 à 37 mots et une de 38 à 69 mots. La graine est 42. Les deux modèles reçoivent les mêmes unités dans l’ordre canonique, le glossaire enrichi et les mêmes réglages de génération, avec un créneau par serveur.

| Mesure | 1.8B, 33 couches GPU | 7B, 11 couches GPU |
| --- | ---: | ---: |
| chrF2 sur les 27 références communes | 57,33 | 60,59 |
| Générations terminées normalement | 27/27 | 27/27 |
| Termes prescrits retrouvés automatiquement | 13/13 | 13/13 |
| Débit médian (tokens générés/s) | 67,4 | 7,9 |
| Temps total du pilote, chargement compris | 28 s | 243 s |
| Pic de RSS du processus (Mio) | 1 675 | 5 322 |
| Pic de VRAM du processus (Mio) | 1 584 | 2 222 |

Le 7B gagne 3,26 points de chrF2 sur ce pilote. Le pilote exclut les unités de plus de 69 mots. L’extrapolation initiale par nombre de mots donnait environ 6 h 30 pour le 7B sur cette machine. Les rapports par unité et le bilan `pilot-comparison.json` restent dans `.babel-quill-work/local-translation/model-selection/`. [Protocole du corpus](../../dataset/README.md)

## Comparaison sur les 1 808 unités

Le run 7B du 8 décembre 2026 a terminé en 5 h 32 min 24 s, chargement compris, à 11 couches GPU et un créneau de 3 072 tokens. Les sorties 1.8B du run antérieur utilisaient les mêmes entrées, le même glossaire enrichi et le même budget de 1 200 tokens en sortie. Ce run utilisait trois créneaux de 3 072 tokens. Le pilote à un seul créneau par modèle fournit la comparaison directe des débits.

| Mesure | 1.8B | 7B hybride |
| --- | ---: | ---: |
| Générations complètes | 1 808/1 808 | 1 808/1 808 |
| Troncatures, sorties vides, erreurs HTTP | 0 | 0 |
| chrF2 sur les références communes | 58,25 | 61,94 |
| Termes prescrits retrouvés automatiquement | 1 490/1 523 | 1 493/1 523 |
| Passages versifiés conservant le nombre de lignes | 5/5 | 5/5 |

Le 7B a généré 170 883 tokens, avec un débit médian de 9,5 tokens/s. Son pic a atteint 5 322 Mio de RSS au chargement et 2 230 Mio de VRAM en génération. Les sorties, les traces et le rapport de comparaison restent sous `.babel-quill-work/local-translation/model-selection/`.

## Relecture bilingue appariée de 72 unités

Le tirage couvre 2 404 mots russes, sur 42 dialogues et 30 paragraphes narratifs. Il répartit les 1 808 unités en 18 strates, une par partie et tranche de longueur, avec un seuil de 25 mots. La graine `20261208` et les effectifs, avec au moins deux unités par strate, ont été fixés avant la relecture. Le tirage n’inclut aucun vers, titre ou appel de note évalué séparément.

Les variantes ont été mélangées par passage et relues contre le russe, avec recours au voisinage et, ponctuellement, à la référence française. Le 1.8B a été régénéré sur les 72 unités avec un seul créneau, comme le 7B et avec les mêmes consignes, le même glossaire et les mêmes limites. Sur ces 72 passages, 24 sorties du 1.8B étaient identiques à celles du run à trois créneaux. La relecture porte sur les sorties à un créneau.

| Mesure | 1.8B | 7B hybride |
| --- | ---: | ---: |
| Passages avec au moins une erreur majeure | 18/72 | 6/72 |
| Erreurs majeures relevées | 24 | 8 |
| Erreurs mineures relevées | 67 | 34 |
| Taux estimé de passages avec erreur majeure, pondéré par strate | 25,1 % | 8,3 % |
| Erreurs majeures estimées pour 1 000 mots russes | 9,0 | 3,0 |
| Erreurs mineures estimées pour 1 000 mots russes | 25,3 | 13,1 |
| chrF2 sur les 72 unités relues | 57,40 | 60,86 |
| Débit médian en génération (tokens/s) | 67,4 | 9,5 |

Parmi les paires, 14 comportent une erreur majeure uniquement avec le 1.8B, deux uniquement avec le 7B, quatre avec les deux modèles et 52 avec aucun. L’écart pondéré est de −16,8 points pour le 7B, avec un intervalle d’échantillonnage approximatif à 95 % de −27,7 à −5,9 points. Cet intervalle intègre l’appariement et la correction de population finie. Il est calculé d’après les jugements d’une seule relecture assistée. Un point incertain a été relevé et écarté du décompte d’erreurs confirmées.

Le 7B préserve plusieurs éléments que le 1.8B altère, comme l’identité d’un membre de l’équipage et la distinction entre la réflexion et la réfraction d’un rayon. Une erreur propre au 7B donne à l’eau visible au loin le rôle de ce qui perçoit. Les deux modèles confondent aussi une concession que fait un personnage avec une victime. Les verdicts et leurs justifications sont conservés dans `.babel-quill-work/local-translation/model-selection/paired-review-v1/annotations.json`. Le tirage, les annotations avant levée de l’anonymat et le bilan complet se trouvent dans le même dossier.

La baisse des erreurs majeures soutient la priorité au 7B lorsque la RAM et la VRAM permettent un profil vérifié. Le modèle a couvert tout le corpus dans la limite de VRAM sur la RTX 500 Ada. Les essais CPU et les scénarios de ressources simulés couvrent le repli vers le 1.8B. [Configuration et seuils du sélecteur](llama-auto.yaml)
