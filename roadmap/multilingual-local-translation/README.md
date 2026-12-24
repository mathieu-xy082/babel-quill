# Traduction locale multilingue

Le dernier chantier du socle international P0 étend la première passe Hy‑MT3 à l’allemand–anglais et au japonais–anglais. Les deux directions utilisent les profils llama.cpp et les poids GGUF déjà installés. [Périmètre du jalon](../international-product/audit-m0.md#featmultilingual-local-translation)

## Jalons et critères de validation

1. **Transmettre les langues et le glossaire.** Le lot fournit les langues source et cible, le fournisseur contrôle la direction et envoie un prompt avec leurs noms complets. Les formes déclarées du glossaire peuvent être reconnues dans le texte japonais sans espaces. Une direction indisponible est signalée avant de lancer llama.cpp. [Exemples de consignes Tencent](https://huggingface.co/tencent/Hy-MT3-1.8B#hy-mt3-translation-task-instruction-examples-chinese-english-comparison)
2. **Vérifier la reprise et la compatibilité.** Les tests séparent les points de reprise des couples complets, y compris les variantes régionales qui donnent le même prompt. Après une génération tronquée, la reprise réutilise la réponse enregistrée et protège la correction approuvée. Le test de l’espace v0.5.0 réutilise la réponse russe–français d’origine.
3. **Traduire et exporter en local.** Exécuter le parcours complet sur trois extraits fictifs et vérifier les EPUB, les faits et les termes après traduction. Conserver les mesures et les écarts observés ci-dessous.

## Recette sur Hy‑MT3 1.8B

La commande `run SOURCE METADATA --local-config CONFIG` a été exécutée dans un espace distinct par couple. Le profil automatique utilisait llama.cpp `b12977-1579b0254`, quatre fils sur un Intel Core Ultra 7 165H et `vram_limit_mib: 0`. La sélection a chargé Hy‑MT3 1.8B `Q4_K_M` dans les trois cas. La RAM disponible était comprise entre 4 135 et 4 696 Mio avant marge. Le profil 7B a été écarté par le contrôle des ressources.

| Couple | Unités | Durée totale | Tokens générés | Tokens/s sur la durée totale | Pic RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| `de-DE` → `en-GB` | 3 | 11,60 s | 51 | 4,4 | 1 974 Mio |
| `ja-Jpan-JP` → `en-GB` | 3 | 10,30 s | 51 | 5,0 | 1 974 Mio |
| `ru` → `fr` | 3 | 11,45 s | 67 | 5,9 | 1 973 Mio |

La durée et le pic RSS proviennent de `/usr/bin/time -v`. La durée inclut la vérification des poids, le démarrage du serveur, la traduction et EPUBCheck. L’inférence utilisait zéro couche GPU. Pour ces trois exécutions, les appels réseau tracés avec `strace -f` ont utilisé uniquement l’adresse IP locale `127.0.0.1`. EPUBCheck a validé chaque livre complet sans erreur ni avertissement.

### Relecture bilingue

- **Allemand–anglais.** Le passage conserve l’arrivée de Mara à *Firbank*, le brouillard bas qui masque l’autre rive, l’impératif et le délai de trois minutes. Le toponyme fourni dans le glossaire est repris.
- **Japonais–anglais.** Le passage conserve l’arrêt de la pluie, le bruit de l’eau, le délai de cinq minutes et l’ordre de garder la lumière allumée. Le glossaire rend `月影` par *Moonshadow*. Le contexte ne fixe pas explicitement le point de vue du narrateur, et le modèle choisit la première personne. Le modèle a d’abord rendu `澪` par *Mori*. Une relance avec l’entrée `澪` → *Mio* a produit le prénom attendu.
- **Russe–français.** Les deux bateaux, la lumière encore allumée et l’attente de cinq minutes sont conservés. Le modèle traduit d’abord le nom de la baie par *golfe Rychoua*. L’ajout de la forme fléchie `Рыжую бухту` au glossaire a rétabli *baie Rousse*. Le modèle a alors traduit `фонарь` par *phare*, là où *lanterne* convenait au récit.

Ces extraits vérifient le parcours de bout en bout et illustrent les effets du glossaire. L’évaluation de la fidélité sur des passages littéraires plus longs et la mesure du 7B sur ces deux nouvelles directions restent à faire.

## Extension au catalogue GGUF

Le fournisseur génère les directions à partir des 102 langues et écritures publiées dans les deux fiches GGUF, plutôt que d’enregistrer chaque couple. La recette contrôle la résolution des deux rôles de chaque entrée et conserve les distinctions entre écritures du chinois, du kazakh et du mongol. [Catalogue du 7B](https://huggingface.co/tencent/Hy-MT3-7B-GGUF#supported-languages) · [Catalogue du 1.8B](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF#supported-languages)

Deux nouveaux extraits fictifs importés en TXT ont été traduits avec le 1.8B `Q4_K_M` sur CPU. Le 7B a été écarté par le contrôle de la RAM. L’espagnol `es-ES` vers `zh-Hant-TW` a produit du chinois traditionnel et conservé la lecture de la lettre après la tombée de la nuit ainsi que les trois bateaux. L’arabe `ar` vers le français a conservé l’arrivée de Layla après le coucher du soleil et les deux enfants près du bateau. L’export laisse le lecteur déduire le sens du texte pour chaque passage. EPUBCheck a validé les deux EPUB complets sans erreur ni avertissement.

La recette GPU sur quinze passages, le prévol du 7B et les tests de démarrage et d’arrêt de llama.cpp sont documentés dans le [protocole de validation du serveur](llama-runtime-recipe.md).
