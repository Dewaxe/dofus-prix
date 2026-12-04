# Consignes du projet

Consulter le [README](README.md) pour le périmètre et les comparaisons attendues.

## GitHub et gestion des versions

- À chaque modification de l’application, publier le commit correspondant sur la branche `main` du dépôt GitHub distant.
- Pour une nouvelle fonctionnalité, incrémenter `XX` et utiliser le format `0.XX`. Par exemple, après `0.03.02`, publier `0.04`.
- Pour une correction de bug, une optimisation ou une modification d’une fonctionnalité existante, conserver `XX` et incrémenter `YY` au format `0.XX.YY`. Par exemple, passer de `0.03` à `0.03.01`, puis à `0.03.02`.

## Interaction avec Dofus 3

- Garder l’application Windows dans une fenêtre distincte, utilisable à côté du jeu.
- Déclencher une lecture ponctuelle de la fenêtre du jeu uniquement lorsque le joueur appuie sur le bouton dans l’application. Éviter la capture continue et les lectures en arrière-plan pour économiser les ressources.
- Identifier l’objet en lisant visuellement les pixels affichés. L’accès à la mémoire du client, l’injection de code et l’interception du trafic du jeu sont hors périmètre.
- Conserver un historique des objets déjà identifiés et le rendre accessible après redémarrage de l’application.
- Ne déclencher aucune action dans le jeu. Les clics, frappes, déplacements, recherches en HDV, achats, ventes et crafts restent manuels.

## Calcul et affichage des prix

- Lire directement dans le jeu et afficher le prix moyen estimé et le prix le plus bas en HDV pour l’objet et pour chacun des ingrédients nécessaires à sa fabrication.
- L’application peut utiliser [DofusDB](https://dofusdb.fr) pour récupérer et actualiser les recettes et les quantités d’ingrédients.
- Comparer les prix sur un même serveur et préciser à quelle quantité ils correspondent. Tenir compte des tailles de lots en HDV et des quantités de la recette.
- Distinguer une offre observée d’une moyenne estimée. Si une donnée indispensable manque, signaler le calcul comme incomplet. Une donnée absente ne vaut pas zéro.
- Signaler une identification incertaine avant d’afficher des prix associés. Traiter séparément les objets sans recette et les recettes dont il manque des données.
