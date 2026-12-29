# Importation des bibliothèques

import json
import pandas as pd
from pathlib import Path


# Chargement des fichiers de conversations du dossier choisi

def charger_conversations(dossier):

    dossier = Path(dossier)

    fichiers = sorted(dossier.glob("conversations*.json"))

    toutes_conversations = []

    for fichier in fichiers:

        with open(fichier, "r", encoding="utf-8") as f:

            conversations = json.load(f)

            toutes_conversations.extend(conversations)

    return toutes_conversations


# Création des tableaux de conversations et de messages

def extraire_donnees(toutes_conversations):

    conversations = []
    messages = []

    for conv in toutes_conversations:

        conversation_id = conv.get("conversation_id") or conv.get("id")

        if not conversation_id:
            continue

        conversations.append({
            "conversation_id": conversation_id,
            "title": conv.get("title"),
            "create_time": conv.get("create_time"),
            "update_time": conv.get("update_time"),
            "model": conv.get("default_model_slug"),
            "is_archived": conv.get("is_archived"),
            "is_starred": conv.get("is_starred"),
            "is_study_mode": conv.get("is_study_mode")
        })

        mapping = conv.get("mapping") or {}

        for cle, node in mapping.items():

            message = node.get("message")

            if message is not None:

                role = message.get("author", {}).get("role")

                if role in ["user", "assistant"]:

                    messages.append({
                        "message_id": message.get("id") or cle,
                        "conversation_id": conversation_id,
                        "role": role,
                        "create_time": message.get("create_time"),
                        "content": message.get("content")
                    })

    df_conversations = pd.DataFrame(conversations)
    df_messages = pd.DataFrame(messages)

    return df_conversations, df_messages



# Extraction des parties du message qui contiennent du texte

def extraire_texte(contenu):

    if not isinstance(contenu, dict):
        return ""

    parties = contenu.get("parts", [])

    textes = []

    for partie in parties:

        if isinstance(partie, str):

            textes.append(partie)

    return " ".join(textes)


# Nettoyage et préparation des deux tableaux

def nettoyer_donnees(df_conversations, df_messages):

    # Suppression des doublons

    df_conversations = df_conversations.drop_duplicates(
        subset=["conversation_id"]
    ).copy()

    df_messages = df_messages.drop_duplicates(
        subset=["conversation_id", "message_id"]
    ).copy()

    # Traitement des valeurs manquantes

    df_conversations["model"] = df_conversations["model"].fillna(
        "Non renseigné"
    )

    df_conversations["title"] = df_conversations["title"].fillna(
        "Sans titre"
    )

    # Conversion des dates

    df_conversations["create_time"] = pd.to_datetime(
        df_conversations["create_time"],
        unit="s",
        utc=True,
        errors="coerce"
    )

    df_conversations["update_time"] = pd.to_datetime(
        df_conversations["update_time"],
        unit="s",
        utc=True,
        errors="coerce"
    )

    df_messages["create_time"] = pd.to_datetime(
        df_messages["create_time"],
        unit="s",
        utc=True,
        errors="coerce"
    )

    df_messages = df_messages.dropna(subset=["create_time"]).copy()
    df_conversations = df_conversations[
        df_conversations["conversation_id"].isin(df_messages["conversation_id"])
    ].copy()

    # Extraction du texte

    df_messages["texte"] = df_messages["content"].apply(
        extraire_texte
    )

    # Création des variables temporelles

    df_messages["annee"] = df_messages["create_time"].dt.year

    df_messages["mois"] = df_messages["create_time"].dt.month

    df_messages["date"] = df_messages["create_time"].dt.date

    df_messages["jour"] = df_messages["create_time"].dt.day_name()

    df_messages["heure"] = df_messages["create_time"].dt.hour

    # Analyse de la longueur des messages

    df_messages["nombre_caracteres"] = df_messages["texte"].str.len()

    df_messages["nombre_mots"] = (
        df_messages["texte"].str.split().str.len()
    )

    return df_conversations, df_messages