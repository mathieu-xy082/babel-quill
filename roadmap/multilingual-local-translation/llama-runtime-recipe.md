# Recette llama.cpp et Hy‑MT3

La suite d’intégration lance un serveur HTTP de test sur la boucle locale avec le lanceur de production. Elle vérifie l’attente de `/health`, l’authentification de `/props` et de la génération, le délai de démarrage, le délai de requête et l’arrêt après un `SIGINT` envoyé au seul processus appelant. Après chaque scénario, elle vérifie que le serveur a disparu et que son port peut être réutilisé. Le test fait partie de la suite pytest exécutée en CI. [Test d’intégration](../../tests/integration/test_llama_runtime.py)

## Exécuter la recette avec les poids installés

Depuis la racine du dépôt, lancez la recette dans un nouveau dossier de résultats pour mesurer le démarrage et éviter de reprendre des réponses en cache. Le script contrôle d’abord l’éligibilité du modèle choisi et retourne le code 2 si les ressources sont insuffisantes. Il ouvre un seul serveur pour les trois ouvrages, puis valide chaque EPUB avec EPUBCheck. [Textes et critères de relecture](../../benchmarks/fixtures/hymt-epub-recipe.yaml)

```bash
export PATH="$PWD/.babel-quill-work/tools/bin:$PATH"
config=.babel-quill-work/local-translation/installed-auto.yaml

pdm run python benchmarks/hymt_epub_recipe.py --config "$config" \
  --model 7b --output .babel-quill-work/recette-7b

pdm run python benchmarks/hymt_epub_recipe.py --config "$config" \
  --model 1.8b --output .babel-quill-work/recette-1.8b
```

Le fichier `report.json` contient le placement effectif, la version de llama.cpp, l’empreinte des poids, les temps de chargement et de traduction, le maximum RSS des processus enfants et le texte de chaque passage avec ses critères de relecture. Le temps de chargement inclut la vérification des poids. Le temps de traduction inclut l’enregistrement des révisions et des réponses. EPUBCheck s’exécute après les mesures. Pour mesurer la VRAM du processus serveur, lancez en parallèle une collecte et relevez le maximum des échantillons du PID de `llama-server`.

```bash
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory \
  --format=csv,noheader,nounits --loop-ms=250
```

## Résultats sur l’Intel Core Ultra 7 165H et la RTX 500 Ada

Au premier prévol du 7B, la machine disposait de **4 042 Mio de RAM** et **2 357 Mio de VRAM** avant marges. La RAM utilisable était de **3 274 Mio**, sous les **5 700 Mio** nécessaires au profil hybride le plus léger. Avec la marge par défaut, ce profil demande au moins **6 468 Mio de RAM** disponibles.

### Point de comparaison 1.8B

Le 1.8B `Q4_K_M` a chargé ses **33 couches sur le GPU** avec llama.cpp `b12977-1579b0254`, huit fils, un contexte de 3 072 tokens et une limite de sortie de 1 200 tokens. Chargement en **1,96 s**, pic RSS enfant de **1 672 Mio** et pic de VRAM observé de **1 584 Mio** sur 37 échantillons à 250 ms.

| Direction | Passages traduits | Temps de traduction | Tokens générés | EPUBCheck |
| --- | ---: | ---: | ---: | --- |
| Russe → français | 5 | 3,33 s | 213 | 0 erreur, 0 avertissement |
| Japonais → anglais | 5 | 2,32 s | 149 | 0 erreur, 0 avertissement |
| Espagnol → chinois traditionnel | 5 | 2,64 s | 169 | 0 erreur, 0 avertissement |

### Relecture du 1.8B

- **Russe → français.** Les décomptes, la négation et le délai sont conservés. Le dialogue ajoute « traduit-il ». Dans le passage long, « sous la tasse » devient « dans la tasse » à la fin.
- **Japonais → anglais.** Le nom Mio, la négation, les nombres et l’ordre de remise des lettres sont conservés. Le dernier passage rend la limite de minuit par *by midnight*, une variation à vérifier selon le contexte.
- **Espagnol → chinois traditionnel.** Les caractères sont traditionnels. Le passage sur la pluie emploie du cantonais et le passage long attribue l’envoi de la première lettre à un facteur au lieu du gardien du phare.

### Relance du 7B en mode hybride

Avec **7 823 Mio de RAM** et **2 716 Mio de VRAM** disponibles au début de la recette, le 7B `Q4_K_M` a chargé **11 couches sur le GPU** et le reste sur CPU. La version de llama.cpp, le contexte, la limite de sortie et le nombre de fils étaient identiques à ceux du point de comparaison. Le chargement a pris **8,28 s**. Le pic RSS enfant est de **5 320 Mio**, et le pic de VRAM observé de **2 196 Mio** sur 292 échantillons à 250 ms.

| Direction | Passages traduits | Temps de traduction | Tokens générés | EPUBCheck |
| --- | ---: | ---: | ---: | --- |
| Russe → français | 5 | 28,05 s | 209 | 0 erreur, 0 avertissement |
| Japonais → anglais | 5 | 21,46 s | 158 | 0 erreur, 0 avertissement |
| Espagnol → chinois traditionnel | 5 | 20,74 s | 160 | 0 erreur, 0 avertissement |

Sur ces quinze passages, le 7B hybride a traduit en **70,25 s** à **7,5 tokens/s**. Le 1.8B chargé entièrement sur le GPU a traduit en **8,29 s** à **64,1 tokens/s**. Ces débits incluent l’enregistrement des réponses et correspondent aux placements indiqués.

### Relecture du 7B

- **Russe → français.** Le dialogue restitue l’attente de cinq minutes sans l’ajout « traduit-il ». Le passage long respecte l’ordre des lettres et leur remise. Sa dernière phrase interprète encore le secret de la tasse comme son devenir.
- **Japonais → anglais.** Le 7B préserve les nombres, la négation, le nom Mio et l’ordre des lettres, comme le 1.8B sur cet extrait.
- **Espagnol → chinois traditionnel.** Le 7B emploie le mandarin écrit en caractères traditionnels dans le passage sur la pluie et attribue correctement la première lettre au gardien du phare. Dans la phrase sur la fenêtre, il choisit le pronom masculin `他` pour un sujet laissé implicite en espagnol et qui renvoie à Inés dans le passage précédent.

La recette fournit une comparaison sur des passages courts. La validation EPUBCheck porte sur le fichier produit. La fidélité et le registre font l’objet de la relecture.
