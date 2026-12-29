# AI Insight

Projet de Programmation 1 du Master 1 DS2E à l’Université de Strasbourg. AI Insight analyse la fréquence des échanges ChatGPT, leurs thèmes et la longueur des demandes.

Projet réalisé par **Romuald Madouka** et **Leila-Gratia**.

## Lancement local

Depuis le dossier contenant `app.py`, dans un environnement virtuel Python (version testée 3.15), exécuter les commandes suivantes.

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address=127.0.0.1
```

Pour Streamlit, sélectionner `app.py` comme point d’entrée et conserver `src/import_openai.py` et `.streamlit/config.toml` avec le projet.

## Import et actualisation

1. Demander une exportation des données dans les paramètres de ChatGPT et récupérer l’archive.
2. Sélectionner le ZIP ou les fichiers `conversations.json`, `conversations-000.json`, etc. puis cliquer sur **Importer**. Limites de 2 Gio par fichier envoyé et de 2 Gio de JSON au total. La mémoire disponible peut limiter les volumes utilisables.
3. Pour remplacer les résultats de la session, importer un nouvel export complet. En cas d’échec, les résultats précédents peuvent rester affichés.

En usage privé sur son ordinateur, on peut aussi placer les JSON décompressés dans un sous-dossier de `data/` par export. Cliquer sur **Actualiser les données**, puis vérifier la source active. Le dossier est parcouru à chaque réexécution. Il n’y a pas de synchronisation avec le compte ChatGPT.

## Interpréter les résultats

Les quatre vues couvrent la synthèse, le calendrier d’activité, les thèmes et les prompts. Filtrer par conversation, période inclusive en UTC, thème et auteur. Le CSV et le rapport PDF suivent les filtres. Pour le PDF, cliquer sur **Préparer le rapport PDF** puis télécharger le document.

Les statistiques comptent les messages utilisateur et assistant datés de toutes les branches, dédupliqués par identifiants de conversation et de message. L’application utilise `conversation_id` ou, à défaut, `id`. Elle ignore les conversations sans identifiant et utilise la clé du nœud si le message n’a pas d’identifiant. Un prompt correspond à un message utilisateur. La longueur porte sur les prompts textuels et utilise les espaces comme séparateurs. Les thèmes dépendent du premier mot-clé reconnu dans le titre. Ces estimations ne mesurent ni la durée ni la qualité des échanges.

## Confidentialité

Utiliser des données fictives pour une démonstration publique. Sur une instance hébergée, les fichiers transitent par le serveur Streamlit, y compris les pièces jointes du ZIP. Les JSON sont copiés temporairement pendant l’import. Les données analysées restent dans la session. Privilégier une exécution locale pour les données privées. Les titres, mots fréquents et rapports peuvent révéler des informations personnelles.

Ne jamais placer de données privées dans le dossier `data/` d’un serveur partagé. Il est accessible à toutes ses sessions. Ne jamais publier les exports, les captures, les rapports ou les sorties de notebooks.

## Tests avec données fictives

Depuis la racine, exécuter `python -m unittest discover -p "test_*.py"`. Les tests isolent les exports personnels.
