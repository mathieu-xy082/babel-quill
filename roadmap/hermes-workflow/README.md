# Développement planifié avec Hermes

Hermes traite une issue Babel Quill approuvée par cycle. L’issue décrit le résultat attendu, la branche `hermes/issue-<numéro>` conserve le travail et la PR indique la validation et la prochaine étape. Le mainteneur contrôle les issues qui entrent dans la file et garde la revue, le merge et les releases.

## Jalons

| Jalon | Critère de validation |
| --- | --- |
| M1 · Préparer le dépôt | Formulaire d’issue, skill versionné et lanceur validé sur un dépôt de test. |
| M2 · Tester la reprise sur le VPS | Deux cycles retrouvent la même issue, le même worktree et la même PR avec la CI déjà lancée. |

La recette locale de M1 a vérifié l’avance rapide de `main`, la file vide, le refus d’un clone modifié, le verrou entre deux lancements et sa libération à la fin du cycle. M2 utilise le profil et l’accès GitHub du VPS.

## Préparer le VPS

Utiliser un clone dédié de Babel Quill avec `main` comme branche de référence. Installer Git, GitHub CLI, Hermes, Bash, `flock`, `timeout` et les dépendances Python et système du projet. Les tests emploient des fixtures et un serveur simulé. Préparer PDM et EPUBCheck avec Java, puis vérifier les dépendances OCR et Qt dans le guide d’assurance qualité. [Assurance qualité](../../docs/quality_assurance.md) · [Dépendances du job Ubuntu](../../.github/workflows/ci.yml)

```bash
pdm lock --check
pdm sync -G dev -G gui
pdm run python -m babel_quill.installation epubcheck
hermes skills trust "$PWD"
```

Le lanceur transmet le dossier des outils natifs du clone de référence aux worktrees. Chaque worktree prépare son environnement Python à partir de `pdm.lock`.

Le lanceur charge le skill `babel-quill-development` du dépôt. Le skill utilise directement le CLI `gh` pour lire les issues, ouvrir les PR et suivre la CI. [Skill Babel Quill](../../.agents/skills/babel-quill-development/SKILL.md)

Le profil Hermes doit pouvoir lancer `git`, `gh` et les commandes de test dans les worktrees. Configurer une identité GitHub dédiée au dépôt. Une GitHub App peut disposer de l’écriture sur le contenu et les pull requests, et de la lecture des issues, des checks et des Actions. Fournir l’authentification Git et `gh` à ce profil sur le VPS. Les justificatifs restent dans son gestionnaire de secrets. [Authentification d’une GitHub App](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation) · [Skills locaux Hermes](https://hermesagent.com/docs/user-guide/features/skills#project-local-skills)

Le mainteneur peut protéger `main` et les tags `v*` avec des règles GitHub qui lui réservent les mises à jour. La CI générale fournit les checks de fusion. Le workflow `Package desktop` s’exécute pour les modifications pertinentes selon ses filtres. [Règles GitHub](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) · [Checks omis par les filtres](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)

## Configurer le cron dans Hermes

Après le merge, créer dans le dossier `scripts` du profil Hermes un fichier `babel-quill-cycle.sh` avec le chemin absolu du clone de référence.

```bash
#!/usr/bin/env bash
exec bash /chemin/vers/babel-quill/scripts/hermes-cycle.sh
```

Dans Telegram, demander à Hermes de planifier `babel-quill-cycle.sh` en mode script (`no_agent`) toutes les cinq heures et de livrer son résultat dans la conversation. Le lanceur appelle Hermes en mode non interactif sous un verrou et borne le cycle de développement à 30 minutes. Le clone de référence avance uniquement en avance rapide. Les modifications de l’agent restent dans le worktree de l’issue. Un cycle sans issue prête ou avec un verrou déjà pris se termine silencieusement. [Cron Hermes en mode script](https://hermesagent.com/docs/user-guide/features/cron#no-agent-mode-script-only-jobs)

## Recette du premier cycle

1. Ouvrir une petite issue avec le [formulaire Hermes](../../.github/ISSUE_TEMPLATE/hermes-task.yml), par exemple une correction documentaire dont le résultat est vérifiable. Appliquer le label `agent:ready` après avoir relu l’issue. Le formulaire devient disponible sur GitHub après le merge sur la branche par défaut.
2. Depuis le VPS, lancer une première fois `bash scripts/hermes-cycle.sh`. Vérifier le commit et la PR brouillon, puis noter le numéro de PR et le SHA.
3. Relancer le même script. Vérifier la réutilisation de la branche et de la PR, la lecture de la CI et le compte rendu. Retirer le label pour suspendre l’issue. Une CI annulée attend une décision du mainteneur.

Au besoin, créer le label depuis un compte mainteneur.

```bash
gh label create agent:ready --repo mathieu-xy082/babel-quill \
  --color 1D76DB --description "Tâche approuvée pour Hermes"
```
