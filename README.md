# AI Insight
Projet étudiant de Programmation 1 à l’Université de Strasbourg. Ce tableau de bord analyse les usages de l’IA à partir de 240 conversations fictives générées en Python. Il ne contient aucun export personnel et ne demande aucun fichier au visiteur.

## Lancer la démonstration
Avec Python 3.12, depuis le dossier contenant le fichier app.py, exécuter les deux commandes suivantes.
```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Déployer sur Streamlit Community Cloud
1. Décompresser l’archive et envoyer les fichiers à la racine d’un dépôt GitHub. Conserver pege.jpg à côté de app.py et le dossier .streamlit pour le thème sombre.
2. Sur https://share.streamlit.io/, relier GitHub et choisir « Create app » puis « Yup, I have an app ».
3. Choisir le dépôt et la branche qui contient les fichiers. Utiliser app.py comme point d’entrée et Python 3.12 dans les paramètres avancés. Cliquer sur « Deploy ».
4. Vérifier les quatre pages et les exports, puis ouvrir le lien dans une fenêtre privée pour tester l’accès du destinataire.

## Lire les résultats
Les dates et heures sont en UTC. Les indicateurs reposent sur les messages filtrés. Un prompt est un message utilisateur. Le filtre Assistant seul donne donc zéro prompt. Les thèmes sont classés par mots-clés dans les titres. Le CSV compte les conversations distinctes par jour, thème et auteur. Une même conversation peut figurer dans plusieurs groupes. Le rapport PDF présente les totaux de la sélection.

## Photographie
[Absolute pege strasbourg 01.JPG](https://commons.wikimedia.org/wiki/File:Absolute_pege_strasbourg_01.JPG) de Jonathan M, mars 2008, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Le fichier original est conservé. Le cadrage et la luminosité de la bannière sont ajustés à l’affichage.
