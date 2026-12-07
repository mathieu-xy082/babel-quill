# Mesures des profils Hy‑MT3

## Profils de référence

Les deux profils utilisent les poids GGUF `Q4_K_M` publiés par Tencent et le serveur llama.cpp `b12977`. Le 1.8B est déjà couvert par le guide d’installation. Le 7B est téléchargé séparément, puis vérifié avant d’être renommé. Les poids et les sorties restent sous `.ruslit-work/`. [Installation du moteur et du 1.8B](../../docs/user_guide.md#installer-le-moteur-de-traduction-locale)

| Profil | Taille en octets | SHA‑256 |
| --- | ---: | --- |
| [Hy‑MT3‑7B à la révision 4447cb3](https://huggingface.co/tencent/Hy-MT3-7B-GGUF/blob/4447cb3fa166b0a9b7219fe942a7fa979ac46423/Hy-MT3-7B-Q4_K_M.gguf) | 5 145 531 232 | `e08a5098918c6615e1a84fbe714637237bfdc832e17761bdde4bb65878eb17c9` |
| [Hy‑MT3‑1.8B à la révision 0296962](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/blob/02969629feae5b30a9c084179517a5de188f8862/Hy-MT3-1.8B-Q4_K_M.gguf) | 1 348 432 160 | `bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942` |

```bash
(
  set -e
  ruslit_models=.ruslit-work/local-translation/models
  ruslit_gguf=Hy-MT3-7B-Q4_K_M.gguf
  mkdir -p "$ruslit_models"
  cd "$ruslit_models"
  curl --fail --location --continue-at - --output "$ruslit_gguf.part" \
    "https://huggingface.co/tencent/Hy-MT3-7B-GGUF/resolve/4447cb3fa166b0a9b7219fe942a7fa979ac46423/$ruslit_gguf"
  printf '%s  %s\n' e08a5098918c6615e1a84fbe714637237bfdc832e17761bdde4bb65878eb17c9 \
    "$ruslit_gguf.part" | sha256sum --check
  mv -n "$ruslit_gguf.part" "$ruslit_gguf"
)
```

Le moteur et les poids sont des dépendances d’exécution locales. La sélection des profils utilise la bibliothèque standard de Python et Pydantic, déjà déclaré dans PDM.

## Protocole sur la RTX 500 Ada

Essais le 8 décembre 2026 sur un Intel Core Ultra 7 165H et une RTX 500 Ada Laptop de 4 094 Mio, pilote NVIDIA 615.71.09. Un seul créneau de 3 072 tokens, 1 200 tokens de sortie au maximum, lots de calcul de 128 tokens et 8 fils CPU. Les mesures distinguent le chargement de la génération. `nvidia-smi` relève la VRAM du processus et `/proc/PID/status` donne sa mémoire résidente (RSS). La VRAM totale de la carte comprend aussi la session graphique.

Les essais utilisent un passage de 15 mots russes et le plus long du corpus de référence, de 354 mots russes. Les mêmes instructions et le même glossaire sont transmis aux deux modèles. Le banc d’essai accepte `--max-tokens 1200 --timeout 300`, car le délai historique de 120 s est trop court pour certains passages du 7B en mode hybride. Les journaux détaillés de mesure sont dans `.ruslit-work/local-translation/model-selection/`.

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

Le 7B gagne 3,26 points de chrF2 sur ce pilote. La mesure porte sur la proximité textuelle à la référence. La relecture bilingue sur une sélection représentative et la comparaison sur les 1 808 unités restent à faire pour évaluer la fidélité à l’échelle de l’ouvrage. Le pilote exclut les unités de plus de 69 mots. L’extrapolation par nombre de mots donne environ 6 h 30 pour le 7B sur cette machine, à débit comparable. Les rapports par unité et le bilan `pilot-comparison.json` restent dans `.ruslit-work/local-translation/model-selection/`. [Protocole du corpus](../../dataset/README.md)
