# Feuille de route

## État au 6 décembre 2026

- **Chaîne locale opérationnelle.** Import PDF et TXT, OCR russe par page, provenance, corrections des sauts de page, traduction par lots avec reprise et export contrôlé par EPUBCheck. L’adaptateur OpenAI est disponible sur activation explicite et testé avec un transport simulé. Le plafond en USD s’applique aujourd’hui à une invocation et repose sur une estimation.
- **Format de lecture testé.** L’échantillon du *prologue de L’Heure du Taureau* alterne de courts groupes de sens russes avec leur traduction française en italique. L’espacement conserve les paragraphes d’origine. Un fond bleu très pâle a été essayé pour le français dans l’aperçu local. Le rendu du lot a été consulté dans Thorium.
- **Version pédagogique facultative.** L’export peut colorer des mots russes annotés à la main. La légende figure une seule fois à l’ouverture. La palette du pilote utilise notamment l’orange-rouge pour l’accusatif et le rose semi-gras pour l’instrumental. Le nominatif garde la couleur de lecture. L’aperçu navigateur dispose d’un bouton toujours visible pour masquer le marquage. Dans l’EPUB, la désactivation pendant la lecture dépend de l’application.
- **Traduction en cours.** L’ouverture du prologue et sa note sont traduites en première passe, soit **32 unités sur 3 972** dans le découpage actuel. Le lot 2 reprend au départ en train, à la page 15 du PDF. Avant de traduire l’exposé de Kimi, il faut rétablir l’ordre des blocs 13 et 14 de la page 16 et réunir les fragments de la prise de parole. Le suivi détaillé, les règles de cette édition et les traductions restent dans l’espace local `.ruslit-work/efremov/`.

## Prochains jalons

1. **Préparer et traduire le lot 2.** Vérifier les césures, l’ordre des blocs et les continuations sur les pages du lot. Intégrer la traduction sans refaire les unités déjà achevées, compléter le glossaire et contrôler l’alignement dans l’EPUB.
2. **Automatiser une première passe avec un budget par ouvrage.** Utiliser une clé configurée localement et proposer une estimation avant l’envoi. Enregistrer la consommation et les tentatives entre les relances. Reprendre au dernier lot enregistré et arrêter avant d’engager une requête qui dépasserait le plafond en USD. Vérifier ces comportements avec un fournisseur simulé avant un essai réel sur un petit lot, après activation explicite.
3. **Traduire et relire le roman par lots.** Poursuivre la première passe avec le glossaire, puis reprendre la révision littéraire, la comparaison avec le russe et l’harmonisation du vocabulaire. Vérifier l’intégralité avant l’export complet et contrôler sur les liseuses disponibles la navigation, les notes, le redimensionnement et la lecture en niveaux de gris.
4. **Étendre l’enrichissement après le pilote.** Tester l’annotation automatique des cas sur un passage relu et signaler les analyses ambiguës. Garder les annotations facultatives. Améliorer ensuite, selon les besoins du livre, la détection des notes, des citations, des emphases et des illustrations.

La prise en charge d’EPUB et FB2 en entrée, les accents toniques et les glossaires pédagogiques sont des extensions ultérieures. Voir le [guide utilisateur](user_guide.md) pour les commandes actuelles et la [matrice de traçabilité](requirements_traceability.md) pour les critères vérifiés.
