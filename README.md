# AI Insight

Projet réalisé par **Romuald Madouka** et **Leila-Gratia** en Master 1 DS2E.

Projet étudiant de Programmation 1 à l’Université de Strasbourg. Ce tableau de bord analyse les usages de l’IA uniquement à partir des fichiers importés dans la session. Au démarrage, aucune conversation ni statistique n’est affichée.

## Actualisation automatique
Les changements de période, thème, auteur et mode de graphique se répercutent dès la sélection. Si les dates se croisent, la seconde borne rejoint celle que vous venez de choisir. Les filtres des analyses restent indépendants de la recherche d’un fil entier. Un import valide actualise les cinq vues et réinitialise les filtres. Si la lecture du nouvel export échoue, l’écran d’import réapparaît sans les résultats précédents.

Dans **Mes conversations**, la recherche par titre se met à jour après une pause de 300 ms. Une conversation personnelle doit être choisie avant que son texte apparaisse. Si elle reste dans les résultats après un changement, la sélection est conservée. Le rapport statistique et le CSV suivent les filtres actifs. Un seul clic sur **Télécharger le rapport PDF** génère et télécharge la sélection en cours.

## Analyser un export ChatGPT
Sur l’écran d’accueil, choisir le ZIP ou sélectionner ensemble les JSON de conversations. L’analyse démarre à la fin du transfert. Le filtre Conversations vide inclut tous les fils. Sélectionnez des titres pour limiter les statistiques. Le nombre de fichiers et de conversations de l’export actif figure dans la barre latérale.

Pour actualiser les données, ouvrir **Remplacer l’export** puis choisir un nouvel export complet. Cette action remplace le lot précédent dès que la sélection est transmise à l’application. **Effacer les données** ramène à l’écran d’accueil et retire les analyses, recherches et téléchargements de la session. Les fichiers d’origine et les PDF déjà téléchargés restent sur votre appareil. L’application ne se synchronise pas avec votre compte ChatGPT.

Dès la sélection, Streamlit reçoit les fichiers sur son serveur. Préférer des JSON anonymisés au ZIP complet, qui peut aussi contenir des pièces jointes. Le code ne sauvegarde aucun fichier importé sur disque ou dans GitHub. Les conversations ne sont jamais mises dans le cache partagé. Les mots fréquents peuvent révéler des informations privées à l’écran. Pour des données sensibles, exécuter le projet sur son ordinateur.

L’application lit les listes JSON ChatGPT comportant un identifiant et un champ `mapping`. Elle compte les messages utilisateur et assistant datés, toutes branches incluses, en dédupliquant les identifiants. Les éléments sans date exploitable sont ignorés. Dans le ZIP, seuls `conversations.json` et les fichiers de conversations numérotés sont analysés. Les limites sont de 2 Gio envoyés, 2 Gio de JSON décompressés, 30 000 conversations et 150 000 messages avant déduplication. Les très longues conversations et les textes dépassant 25 millions de caractères au total peuvent nécessiter un traitement local par lots.

## Mes conversations
Un export peut être exploré par date de création ou d’activité et par mot du titre, sans distinction de casse ou d’accents. Les dates de début et de fin sont incluses. Renseigner une seule borne pour chercher à partir de cette date ou jusqu’à cette date. Laisser les deux vides pour afficher tous les jours. Dans les analyses, la liste des conversations suit la période sélectionnée. Le fuseau Europe/Paris est proposé par défaut, avec l’option UTC. Les quatre vues statistiques restent en UTC. Les filtres des statistiques ne coupent pas la conversation.

Choisir un résultat pour prévisualiser le fil, puis **Télécharger en PDF**. L’aperçu présente 20 messages par page. Le PDF individuel reprend le titre, les dates, les questions et les réponses textuelles sur l’ensemble de la discussion. Il est distinct du rapport statistique. Les messages techniques, les pièces jointes et les anciennes variantes hors branche active ne sont pas reproduits. En l’absence de branche active identifiable, les messages visibles sont triés chronologiquement et peuvent inclure des variantes. Le texte est rendu sans exécuter le HTML, le code ni les liens. Les caractères absents de la police PDF sont signalés par leur code Unicode.

Les titres et textes sont transmis au serveur Streamlit et utilisés en mémoire dans la session. Choisir une conversation prépare un fichier personnel qui peut contenir des informations sensibles. Ne pas partager le lien de téléchargement ni le PDF sans en vérifier le contenu. Préférer un lancement local pour les échanges confidentiels. Le texte de la session est limité à 80 Mio de caractères pour les fils. Le PDF individuel est limité à 2 millions de caractères, 6 000 messages et 800 pages.

## Lancer l’application en local
Avec Python 3.12, depuis le dossier contenant le fichier app.py, exécuter les deux commandes suivantes.
```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Démonstration avec des données fictives

Dans l’application, importer [conversations.json](exemples/conversations.json). Ce fichier contient **12 conversations entièrement fictives et 24 messages**, dont 12 prompts. La part utilisateur est de 50 %. On peut ensuite filtrer les graphiques, rechercher un titre dans « Mes conversations » ou télécharger le rapport statistique. Le fichier d’exemple est public. Ne jamais le remplacer par un export personnel.

## Démarche dans le notebook

Le [notebook d’exploration](notebooks/01_exploration_donnees.ipynb) présente les étapes de traitement et les premières versions de l’interface. Le fichier [app.py](app.py) contient l’application finale à cinq pages. Les modules du dossier `src/` illustrent les fonctions de traitement et d’import développées pendant le projet. L’application finale intègre ses propres fonctions.

Pour reproduire l’analyse sans données personnelles, partir d’une copie neuve du projet, sans dossier `data/`. Exécuter ces commandes depuis la racine du projet dans un environnement Python 3.12 dédié.

```bash
python -m pip install -r requirements-notebook.txt
python -c "import shutil; shutil.copytree('exemples', 'data/demo')"
python -m jupyter notebook
```

Ouvrir le notebook dans le dossier `notebooks/`. Le répertoire de travail du noyau doit être ce dossier, car les premières cellules lisent `../data/`. Après l’installation des dépendances, on peut passer la première cellule de commandes `%pip`. Les données de démonstration donnent 12 conversations et 24 messages. La partie 7 crée ses propres fichiers temporaires. En lançant ses deux cellules à la suite après les définitions de fonctions, le nombre de conversations passe de **12 à 13**. Ce test illustre la détection d’un nouveau fichier. Dans l’application en ligne, on actualise les résultats en important un export complet.

Pour une analyse personnelle, demander un export de ses données ChatGPT puis travailler en local, dans une copie séparée. Le notebook explore le premier sous-dossier de `data/`. N’y laisser qu’un seul export décompressé à la fois. Ne jamais publier les données, les résultats personnels ni une copie du notebook qui contient des sorties privées. Vérifier les fichiers suivis par Git avant chaque publication.

Les thèmes reposent sur des mots-clés dans les titres. Une correspondance partielle peut produire une erreur de classement. Le notebook et l’application traitent aussi certains formats incomplets différemment. Par exemple, l’application refuse un import contenant une conversation sans identifiant alors que l’étape d’extraction du notebook ignore cette conversation.

## Tests Streamlit

Depuis la racine du projet, avec les dépendances de l’application installées, exécuter les deux scripts séparément.

```bash
python test_import_openai.py
python test_periode.py
```

Le premier teste l’import d’une archive fictive, les doublons, les graphiques et l’effacement. Le second contrôle la recherche par dates, les bornes inclusives et le changement d’heure.

## Déployer sur Streamlit Community Cloud
1. Décompresser l’archive et envoyer les fichiers à la racine d’un dépôt GitHub. Conserver le dossier .streamlit pour le thème sombre.
2. Sur https://share.streamlit.io/, relier GitHub et choisir « Create app » puis « Yup, I have an app ».
3. Choisir le dépôt et la branche qui contient les fichiers. Utiliser app.py comme point d’entrée et Python 3.12 dans les paramètres avancés. Cliquer sur « Deploy ».
4. Vérifier les cinq pages et les exports, puis ouvrir le lien dans une fenêtre privée pour tester l’accès du destinataire.

## Lire les résultats
Les dates et heures sont en UTC. Les indicateurs reposent sur les messages filtrés. Un prompt est un message utilisateur. Le filtre Assistant seul donne donc zéro prompt. Les thèmes sont classés par mots-clés dans les titres. Le CSV compte les conversations distinctes par jour, thème et auteur. Une même conversation peut figurer dans plusieurs groupes. Le rapport PDF présente les totaux de la sélection.

## Analyse temporelle
La courbe et la carte horaire comptent les messages des auteurs sélectionnés. Choisir **Utilisateur** pour étudier uniquement les prompts, **Assistant** pour les réponses ou **Tous** pour les deux. Les graphiques et la page 2 du rapport utilisent les mêmes dates, auteurs et thématiques.

Le calendrier UTC inclut les jours sans message. Un jour actif compte au moins un message. La moyenne par jour actif exclut les jours vides. La plus longue série compte les jours actifs consécutifs dans la période. Les semaines commencent le lundi et les périodes partielles sont limitées aux dates choisies. La carte additionne les messages de chaque créneau sur toute la sélection. Les couleurs indiquent les volumes, jamais une durée de connexion.

## Analyse thématique
Le classement, l’anneau et le graphique d’évolution suivent le choix **Conversations** ou **Messages**. Les couleurs restent identiques d’un graphique à l’autre. Chaque conversation apparaît une seule fois, à la date de son premier message dans la sélection. Chaque message est daté séparément. Le graphique regroupe les résultats par jour jusqu’à 45 jours, puis par mois jusqu’à 1 096 jours, puis par année.

Les pourcentages utilisent comme dénominateur le total des conversations ou le total des messages filtrés. Les jours actifs correspondent aux dates distinctes de chaque thème et ne doivent pas être additionnés entre thèmes. La page 3 du PDF compare les deux répartitions. Les catégories sont attribuées par ordre de priorité à partir du titre, sans analyse sémantique du contenu. « Autres » désigne les titres sans correspondance.

## Analyse des prompts
Seuls les messages utilisateur contenant au moins un mot sont retenus pour cette vue et la page 4 du rapport. Le filtre Assistant seul ne fournit donc aucun prompt. Les longueurs comptent les suites de lettres ou de chiffres, en conservant les apostrophes et traits d’union internes. La ponctuation isolée est exclue.

Le premier graphique affiche les effectifs ou la part des prompts de chaque tranche. Le classement du vocabulaire compte les répétitions en mode **Occurrences**, ou une présence par demande en mode **Prompts**. Il retient jusqu’à 15 termes alphabétiques, sans distinction de casse, après exclusion de mots courants et des termes de moins de 3 ou plus de 45 lettres, sauf IA et AI. Les apostrophes et traits d’union séparent ici les termes. Sur un export personnel, le classement est masqué par défaut. Les mots et textes privés ne figurent pas dans le rapport statistique ni le CSV.

La courbe compare moyenne et médiane par jour jusqu’à 45 jours, puis par mois jusqu’à 1 096 jours, puis par année. Les périodes sans texte restent vides. Les écarts de longueur ne mesurent pas la qualité des demandes.
