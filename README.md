# Dofus Prix

Dofus Prix est un projet d’application Windows pour comparer les prix dans Dofus 3. Dans une fenêtre à côté du jeu, le joueur appuie sur un bouton pour que l’application lise ce qui est affiché et présente les calculs en kamas.

## Comparaisons à afficher

| Comparaison | Prix fondé sur les offres en HDV | Prix fondé sur les moyennes estimées |
| --- | --- | --- |
| Achat de l’objet | Prix le plus bas connu pour l’objet en hôtel de vente (HDV) | Prix moyen estimé de l’objet |
| Achat de chaque ingrédient | Prix le plus bas connu pour l’ingrédient en HDV | Prix moyen estimé de l’ingrédient |
| Fabrication de l’objet | Coût des ingrédients de la recette à partir des offres en HDV | Coût des ingrédients de la recette à partir de leurs prix moyens estimés |

Les prix de l’objet et de ses ingrédients sont lus directement dans le jeu lorsqu’ils sont visibles. L’application peut consulter [DofusDB](https://dofusdb.fr) pour récupérer et actualiser les recettes de fabrication.

Les deux coûts de fabrication tiennent compte des quantités de la recette. Les prix de l’objet et les coûts de fabrication sont ramenés à la même quantité d’objets pour que la comparaison soit lisible.

## Utilisation prévue

1. Le joueur ouvre Dofus Prix à côté du jeu.
2. Il affiche un objet dans Dofus 3, puis appuie sur le bouton de Dofus Prix pour lancer une lecture ponctuelle de la fenêtre du jeu.
3. La fenêtre affiche les prix et les coûts disponibles. Le joueur peut afficher les données manquantes dans le jeu et lancer une nouvelle lecture. Une identification incertaine est signalée.
4. Les objets identifiés sont conservés dans un historique accessible après fermeture et réouverture de l’application.

## Périmètre

L’application observe l’affichage du jeu en lecture seule. La lecture se déclenche uniquement à l’appui du bouton afin d’économiser les ressources. Le joueur conserve la maîtrise de toutes les actions dans Dofus 3.
