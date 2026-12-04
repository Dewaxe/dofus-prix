# Dofus Prix

Dofus Prix 0.01 est une application Windows pour comparer le prix d’achat d’un objet dans Dofus 3 avec le coût de sa fabrication.

## Comparaisons à afficher

| Comparaison | Prix fondé sur les offres en HDV | Prix fondé sur les moyennes estimées |
| --- | --- | --- |
| Achat de l’objet | Prix le plus bas connu pour l’objet en hôtel de vente (HDV) | Prix moyen estimé de l’objet |
| Achat de chaque ingrédient | Prix le plus bas connu pour l’ingrédient en HDV | Prix moyen estimé de l’ingrédient |
| Fabrication de l’objet | Coût des ingrédients de la recette à partir des offres en HDV | Coût des ingrédients de la recette à partir de leurs prix moyens estimés |

Les prix de l’objet et de ses ingrédients sont lus directement dans le jeu lorsqu’ils sont visibles. Les recettes sont saisies à partir du jeu dans cette version.

Les deux coûts de fabrication utilisent les quantités de la recette. Pour l’achat en HDV, Dofus Prix cherche la combinaison de lots relevés la moins chère qui couvre le besoin. La colonne HDV indique la quantité réellement achetée si le lot impose un surplus. Le calcul suppose qu’il est possible de racheter des lots au prix relevé. La moyenne estimée est ramenée à la quantité requise ou produite. La ligne sélectionnée affiche les tailles de lots, les prix et les dates de relevé.

## Lancement sous Windows

Il faut Windows 10 ou 11 et Python 3.10 ou plus récent avec Tcl/Tk. Ajoutez le français (France) et l’option **Reconnaissance optique de caractères** dans les paramètres de langue de Windows si l’OCR français est absent.

Double-cliquez sur **Lancer Dofus Prix.cmd** ou exécutez la commande suivante depuis le dossier du projet.

```powershell
py -m dofus_prix
```

## Relever les prix

1. Laissez la fenêtre Dofus entièrement visible sur le bureau. Affichez le nom de l’objet et le ou les prix recherchés. Saisissez le nom du serveur dans Dofus Prix, puis cliquez sur **Lire la fenêtre Dofus**. Cochez **Délai de 3 s** si vous devez maintenir le pointeur sur un élément du jeu pour afficher son infobulle.
2. Sur l’image figée, sélectionnez **Nom de l’objet** et encadrez le nom affiché. Faites de même pour chaque prix visible en encadrant uniquement le montant correspondant au champ. Pour les lots HDV, choisissez l’offre la moins chère affichée pour chaque taille visible. Les zones sont réutilisables pendant la session si la taille de la fenêtre reste identique.
3. Cliquez sur **Lire les zones**, puis vérifiez le nom et les montants proposés sur l’image. Pour la moyenne, indiquez la quantité à laquelle correspond le total affiché. Laissez vides les prix illisibles. Une fois l’objet identifié, cliquez sur **Confirmer et enregistrer**.
4. Ouvrez **Modifier la recette** pour saisir la quantité produite et les quantités d’ingrédients, ou indiquer qu’un objet est sans recette. Relevez les prix de chaque ingrédient comme pour l’objet, puis revenez à celui-ci depuis l’historique.

Les moyennes et les offres peuvent être relevées lors de lectures distinctes. Chaque nouveau prix confirmé actualise uniquement le champ correspondant. Cochez l’absence d’offre uniquement si le jeu indique qu’aucun lot n’est en vente pour cet objet, afin d’invalider les offres précédentes. Un coût de fabrication reste incomplet si le prix d’un ingrédient est inconnu.

L’historique et les recettes sont stockés sur la machine dans `%LOCALAPPDATA%\Dofus Prix\historique.sqlite3`. Les images de travail sont supprimées à la fermeture de la boîte de lecture.

## Périmètre

L’application observe l’affichage du jeu en lecture seule. La lecture se déclenche uniquement à l’appui du bouton afin d’économiser les ressources. Le joueur conserve la maîtrise de toutes les actions dans Dofus 3.

La [licence actuelle de DofusDB](https://api.dofusdb.fr/) exclut les projets générés majoritairement par IA. L’application fonctionne avec les recettes saisies localement.
