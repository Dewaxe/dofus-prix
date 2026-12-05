# Dofus Prix

Dofus Prix 0.06.01 est une application Windows pour comparer le prix d’achat d’un objet dans Dofus 3 avec le coût de sa fabrication.

## Comparaisons à afficher

| Comparaison | Prix fondé sur les offres en HDV | Prix fondé sur les prix moyens |
| --- | --- | --- |
| Achat de l’objet | Prix le plus bas connu pour l’objet en hôtel de vente (HDV) | Prix moyen de l’objet |
| Achat de chaque ingrédient | Prix le plus bas connu pour l’ingrédient en HDV | Prix moyen de l’ingrédient |
| Fabrication de l’objet | Coût des ingrédients de la recette à partir des offres en HDV | Coût des ingrédients de la recette à partir de leurs prix moyens |

Les prix de l’objet et de ses ingrédients sont lus directement dans le jeu lorsqu’ils sont visibles. L’application charge au démarrage le catalogue français de la version stable publiée par [Dofusdude](https://github.com/dofusdude/dofus3-main), avec toutes les recettes de l’export et les quantités d’ingrédients. Le premier lancement nécessite Internet. Les lancements suivants peuvent utiliser le catalogue enregistré localement. Les icônes du jeu proviennent du [service d’images de Dofusdude](https://docs.dofusdu.de/dofus3/v1/) et sont mises en cache à leur premier affichage. Les données et les illustrations du jeu appartiennent à Ankama.

Les deux coûts de fabrication utilisent les quantités de la recette. Pour l’achat en HDV, Dofus Prix cherche la combinaison de lots relevés la moins chère qui couvre le besoin. La colonne HDV indique la quantité réellement achetée si les lots imposent un surplus. Le calcul suppose qu’il est possible de racheter des lots au prix relevé. Le prix moyen est ramené à la quantité requise ou produite. L’économie correspond au prix d’achat en HDV moins le prix du craft. La ligne sélectionnée affiche les tailles de lots, les prix et les dates de relevé, regroupées lorsqu’elles sont à cinq minutes ou moins les unes des autres.

Dans **Comparaison**, **Ajuster les quantités** permet d’exclure des unités ou un ingrédient entier. Les prix de la fiche et l’économie utilisent alors les achats restants. Les exclusions sont conservées pour la recette et le serveur jusqu’à la fermeture de l’application. Le catalogue calcule toujours le prix des recettes complètes.

## Lancement sous Windows

Il faut Windows 10 ou 11 et Python 3.10 ou plus récent avec Tcl/Tk. Ajoutez le français (France) et l’option **Reconnaissance optique de caractères** dans les paramètres de langue de Windows si l’OCR français est absent.

Double-cliquez sur **Lancer Dofus Prix.cmd** ou exécutez la commande suivante depuis le dossier du projet.

```powershell
py -m dofus_prix
```

Au lancement, la fenêtre retrouve la position et les dimensions enregistrées à sa dernière fermeture. Si elle était maximisée, elle s’ouvre maximisée.

## Relever les prix

1. Placez les fenêtres de Dofus et de Dofus Prix côte à côte. Ouvrez les paramètres avec l’engrenage, choisissez votre serveur enregistré ou ajoutez-le, puis cliquez sur **Démarrer la lecture**.
2. Affichez une infobulle ou ouvrez le panneau **Recettes**. Le nom et le niveau identifient l’objet dans le catalogue. Le panneau de Dofus Prix affiche la recette et les icônes des ingrédients dès l’identification.
3. Survolez les ingrédients pour relever leur **prix moyen unitaire**, puis consultez leurs offres en HDV pour compléter la comparaison avec les prix par lot. L’objet fabriqué reste affiché pendant la lecture des ingrédients de sa recette. Laissez chaque information visible environ deux secondes pour que deux lectures concordent.
4. Cliquez sur **Arrêter la lecture** pour mettre fin aux captures. Les objets identifiés sont consultables dans l’onglet **Historique** du serveur sélectionné.

Le tutoriel est disponible dans les paramètres. Ce panneau permet aussi de sélectionner, d’ajouter ou de supprimer un serveur. La suppression d’un serveur avec des prix relevés demande une confirmation et efface ses relevés et son historique.

Les onglets **Catalogue** et **Historique** disposent d’une recherche par nom. Le catalogue liste tous les objets importés. Double-cliquez sur une ligne ou appuyez sur Entrée pour ouvrir la fiche. Le **Prix moyen** correspond à un objet. Le **Prix HDV** indique le prix du lot relevé le moins cher qui permet d’acheter au moins un objet, avec sa taille lorsque le lot en contient plusieurs. Le **Prix craft** couvre la quantité produite par une recette et utilise les offres HDV relevées pour les ingrédients. Les valeurs inconnues s’affichent sous la forme `- - -`. Un coût de fabrication incomplet porte la mention **Incomplet**.

Les prix moyens et les offres peuvent être relevés lors de lectures distinctes. Chaque nouveau prix reconnu actualise le champ correspondant. Pour chaque taille de lot, Dofus Prix retient le prix le plus bas lu dans le panneau HDV pendant sa consultation. Les prix proviennent des lignes visibles à l’écran et les dates figurent sous le tableau. Un coût de fabrication reste incomplet si le prix d’un ingrédient est inconnu.

L’application conserve l’historique dans `%LOCALAPPDATA%\Dofus Prix\historique.sqlite3`, le catalogue dans `catalogue.json` et les icônes dans le dossier `icones` du même emplacement. Les captures restent en mémoire pendant l’analyse.

## Périmètre

L’application observe l’affichage du jeu en lecture seule pendant une session. Elle analyse environ une image par seconde et suspend les relevés si la fenêtre de Dofus est réduite ou recouverte. Le joueur conserve la maîtrise de toutes les actions dans Dofus 3.

## Polices

[Montserrat](https://github.com/JulietaUla/Montserrat) et [Open Sans](https://github.com/googlefonts/opensans) sont fournies sous licence SIL Open Font License. Windows les charge uniquement pour le processus de Dofus Prix.
