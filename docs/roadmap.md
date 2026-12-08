# Feuille de route

Les jalons de chaque branche de travail figurent dans les [plans de travail par branche](../roadmap/README.md).

## État au 6 décembre 2026

- **Chaîne locale opérationnelle.** Import PDF et TXT, OCR russe par page, provenance, corrections des sauts de page, traduction par lots avec reprise et export contrôlé par EPUBCheck. L’adaptateur OpenAI est disponible sur activation explicite et testé avec un transport simulé. Le plafond en USD est enregistré par ouvrage. Les tentatives et les réponses réutilisables sont conservées entre les relances.
- **Format de lecture testé.** L’aperçu du *prologue et du chapitre I de L’Heure du Taureau* alterne de courts groupes de sens russes avec leur traduction française en italique sur fond bleu très pâle. L’espacement conserve les paragraphes d’origine. Le rendu de l’échantillon initial a été consulté dans Thorium.
- **Version pédagogique facultative.** L’export peut colorer des mots russes annotés à la main. La légende figure une seule fois à l’ouverture. La palette du pilote utilise notamment l’orange-rouge pour l’accusatif et le rose semi-gras pour l’instrumental. Le nominatif garde la couleur de lecture. L’aperçu navigateur dispose d’un bouton toujours visible pour masquer le marquage. Dans l’EPUB, la désactivation pendant la lecture dépend de l’application.
- **Traduction en cours.** Le prologue et le chapitre I sont traduits en première passe, soit **165 unités sur 3 949** dans le découpage actuel. Pour le prologue, l’exposé de Kimi a été reconstitué en réordonnant les blocs de la page 16. Les césures et les continuations de phrases ont été revues dans le chapitre I. La première moitié visée va jusqu’au chapitre VIII, à la page 261 du PDF. Le suivi, les règles de cette édition et les traductions restent dans l’espace local `.babel-quill-work/efremov/`.

## Prochains jalons

1. **Reprendre au chapitre II.** Examiner l’ordre des blocs, les césures et les continuations aux sauts de page. Compléter le glossaire et étendre l’aperçu bilingue à mesure que la traduction progresse.
2. **Faire un essai OpenAI borné.** Le prévol, le plafond par ouvrage et la reprise ont été vérifiés avec un fournisseur simulé. Faire un premier appel sur un lot relu après avoir configuré une clé, un modèle, ses tarifs standard et un plafond explicite. Comparer le journal local avec la consommation du fournisseur avant d’augmenter le volume.
3. **Traduire jusqu’à la fin du chapitre VIII.** Poursuivre la première passe par lots avec le glossaire, puis reprendre la révision littéraire, la comparaison avec le russe et l’harmonisation du vocabulaire. Continuer avec la seconde moitié du roman. Vérifier l’intégralité avant l’export complet et contrôler sur les liseuses disponibles la navigation, les notes, le redimensionnement et la lecture en niveaux de gris.
4. **Étendre l’enrichissement après le pilote.** Tester l’annotation automatique des cas sur un passage relu et signaler les analyses ambiguës. Garder les annotations facultatives. Améliorer ensuite, selon les besoins du livre, la détection des notes, des citations, des emphases et des illustrations.

La prise en charge d’EPUB et FB2 en entrée, les accents toniques et les glossaires pédagogiques sont des extensions ultérieures. Voir le [guide utilisateur](user_guide.md) pour les commandes actuelles et la [matrice de traçabilité](requirements_traceability.md) pour les critères vérifiés.
