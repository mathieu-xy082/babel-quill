# Feuille de route

Le [plan produit international](../roadmap/international-product/README.md) fixe les priorités. Les [plans par branche](../roadmap/README.md) conservent les jalons réalisés, les recettes et les résultats des essais.

## Socle livré

- **Édition bilingue multilingue.** Les versions 0.6.0 à 0.8.0 ont livré les profils linguistiques, l’import d’EPUB 3 adaptable sans chiffrement et la traduction hors ligne entre les langues et écritures du catalogue Hy‑MT3. La chaîne conserve la provenance, reprend les traductions et contrôle l’EPUB complet avec EPUBCheck. [Changelog](../CHANGELOG.md) · [Guide utilisateur](user_guide.md)
- **Traduction locale et relecture ciblée.** Le sélecteur local privilégie Hy‑MT3 7B lorsque les ressources et les poids présents le permettent, avec le 1.8B en repli. Le russe–français dispose d’alertes et de relectures locales facultatives. L’adaptateur OpenAI reste accessible par la CLI avec activation explicite et plafond par ouvrage. [Traduire et réviser](user_guide.md#traduire-et-réviser)
- **Édition pilote d’Efremov.** Le corpus de référence couvre **1 808 paires du prologue au chapitre VIII** de *L’Heure du Taureau*. Git conserve le manifeste et les empreintes. Les sources, les traductions et les EPUB restent dans les espaces locaux. [Corpus de référence](../dataset/README.md)

## Jalon en cours

Le concept B de l’interface de bureau est implémenté et la CI de bureau passe sur Ubuntu, Fedora, Windows x64 et macOS ARM64. Les archives de validation Ubuntu et Fedora ont produit un EPUB vérifié après une traduction réelle sur CPU. Les travaux encore ouverts sont suivis dans la [roadmap de l’interface graphique](../roadmap/graphical-interface/README.md#points-restants).

## Suite du plan produit

La [roadmap internationale](../roadmap/international-product/README.md#priorités-fonctionnelles) regroupe l’installation et la distribution, l’évaluation multilingue et les pistes de relecture, d’enrichissement pédagogique, d’alignement et d’intégration à Calibre.

La [roadmap Babel Quill Mobile](../roadmap/babel-quill-mobile/README.md) suit séparément le MVP Android hors ligne : traduction sur CPU ARM64 et export EPUB 3 bilingue. Le [premier jalon](decisions/003-android-mobile.md) fixe les choix techniques sans livrer d’application.
