# Consignes du projet

Consulter le [README](README.md) pour le périmètre et les comparaisons attendues.

## Interaction avec Dofus 3

- Garder l’application Windows dans une fenêtre distincte, utilisable à côté du jeu.
- Identifier l’objet en lisant visuellement les pixels affichés. L’accès à la mémoire du client, l’injection de code et l’interception du trafic du jeu sont hors périmètre.
- Ne déclencher aucune action dans le jeu. Les clics, frappes, déplacements, recherches en HDV, achats, ventes et crafts restent manuels.

## Calcul et affichage des prix

- Comparer les prix sur un même serveur et préciser à quelle quantité ils correspondent. Tenir compte des tailles de lots en HDV et des quantités de la recette.
- Distinguer une offre observée d’une moyenne estimée. Si une donnée indispensable manque, signaler le calcul comme incomplet. Une donnée absente ne vaut pas zéro.
- Signaler une identification incertaine avant d’afficher des prix associés. Traiter séparément les objets sans recette et les recettes dont il manque des données.
