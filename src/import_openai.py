"""Lecture progressive des exports ChatGPT, sans extraire les pièces jointes."""
import json
import re
from pathlib import Path
from zipfile import ZipFile

LIMITE = 2048 * 1024**2
NOM = re.compile(r"conversations(?:[-_]\d+)?\.json", re.I)


def copier_export(fichiers, dossier):
    restant = LIMITE
    nombre = 0

    def copier(source):
        nonlocal restant, nombre
        # N'utiliser aucun chemin fourni par l'archive.
        with (dossier / f"conversations-{nombre:06}.json").open("xb") as sortie:
            while bloc := source.read(1024**2):
                restant -= len(bloc)
                if restant < 0:
                    raise ValueError("Les JSON décompressés dépassent 2 Gio au total.")
                sortie.write(bloc)
        nombre += 1

    for fichier in fichiers:
        fichier.seek(0)
        if fichier.name.lower().endswith(".zip"):
            avant = nombre
            with ZipFile(fichier) as archive:
                for membre in archive.infolist():
                    chemin = membre.filename.replace("\\", "/").split("/")
                    if "__MACOSX" in chemin or not NOM.fullmatch(chemin[-1]):
                        continue
                    if membre.file_size > restant:
                        raise ValueError("Les JSON décompressés dépassent 2 Gio au total.")
                    with archive.open(membre) as source:
                        copier(source)
            if avant == nombre:
                raise ValueError("ZIP sans conversations.json ni fichier numéroté.")
        elif NOM.fullmatch(Path(fichier.name).name):
            copier(fichier)
        else:
            raise ValueError("Sélectionnez conversations.json ou ses parties numérotées.")
    return nombre


def lire_tableau(flux):
    """Décoder un tableau JSON objet par objet, même à cheval sur deux blocs."""
    decodeur = json.JSONDecoder()
    tampon = ""
    pos = 0

    def suivant():
        nonlocal tampon, pos
        while True:
            while pos < len(tampon) and tampon[pos] in " \n\t\r":
                pos += 1
            if pos < len(tampon):
                return tampon[pos]
            tampon = flux.read(256 * 1024)
            pos = 0
            if not tampon:
                return None

    if suivant() != "[":
        raise ValueError("Un tableau JSON de conversations est attendu.")
    pos += 1
    if suivant() != "]":
        while True:
            if suivant() != "{":
                raise ValueError("Conversation JSON invalide.")
            while True:
                try:
                    conv, pos = decodeur.raw_decode(tampon, pos)
                    break
                except json.JSONDecodeError:
                    bloc = flux.read(max(256 * 1024, len(tampon) - pos))
                    if not bloc:
                        raise ValueError("JSON incomplet ou invalide.") from None
                    tampon = tampon[pos:] + bloc
                    pos = 0
            if not isinstance(conv.get("mapping"), dict):
                raise ValueError("Structure de conversation incompatible.")
            yield conv
            if suivant() == "]":
                break
            if suivant() != ",":
                raise ValueError("Séparateur JSON invalide.")
            pos += 1
    pos += 1
    if suivant() is not None:
        raise ValueError("Données inattendues après le tableau JSON.")


def charger_conversations(dossier):
    for chemin in sorted(Path(dossier).iterdir()):
        if NOM.fullmatch(chemin.name) and chemin.is_file():
            with chemin.open(encoding="utf-8-sig") as flux:
                yield from lire_tableau(flux)
