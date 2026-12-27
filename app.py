# AI Insight — application d’analyse personnelle des usages de ChatGPT
import base64
import codecs
import json
import re
import zipfile
import zlib
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# 1. Configuration
st.set_page_config(page_title="AI Insight", page_icon="📊", layout="wide", initial_sidebar_state="expanded")

# 2. Fonctions d’importation et de préparation issues du notebook
categories = {
    "Programmation et Data": [
        "python", "sql", "programmation", "data",
        "streamlit", "github", "power bi", "code"
    ],
    "Études et Formation": [
        "cours", "examen", "révision", "exercice",
        "économétrie", "statistique", "master"
    ],
    "Emploi et Carrière": [
        "stage", "emploi", "candidature", "cv",
        "entretien", "recrutement", "alternance"
    ],
    "Intelligence artificielle": [
        "copilot", "llm", "rag", "agent ia",
        "chatgpt", "intelligence artificielle"
    ],
    "Administration": [
        "préfecture", "titre de séjour", "crous",
        "impôt", "administratif", "dossier"
    ],
    "Communication et Rédaction": [
        "correction", "reformulation", "traduction",
        "rédaction", "message", "orthographe"
    ],
    "Vie quotidienne": [
        "voyage", "cuisine", "sport", "shopping",
        "restaurant", "santé", "transport"
    ]
}

def classifier_theme(titre):
    titre = str(titre).lower()

    for categorie, mots_cles in categories.items():
        for mot in mots_cles:
            if mot in titre:
                return categorie

    return "Autres"

# Lecture de l'export en mémoire. On ne décompresse rien sur le disque.
MIO = 1024 * 1024
NOM_JSON = re.compile(r"conversations(?:[-_]\d+)?\.json", re.I)


class ErreurImport(ValueError):
    """Message à afficher sans contenu du fichier."""


def lire_liste(flux):
    """Décoder la liste par conversation pour limiter le pic de mémoire."""
    decodeur = json.JSONDecoder()
    lecteur = codecs.getreader("utf-8-sig")(flux)
    tampon = ""
    fin = False

    def avancer():
        nonlocal tampon, fin
        suite = lecteur.read(128 * 1024)
        fin = not suite
        tampon += suite

    def suivant():
        nonlocal tampon
        tampon = tampon.lstrip()
        while not tampon and not fin:
            avancer()
            tampon = tampon.lstrip()
        return tampon[:1]

    if suivant() != "[":
        raise ErreurImport("Choisis un fichier de conversations ChatGPT au format JSON.")
    tampon = tampon[1:]
    if suivant() != "]":
        while True:
            if suivant() != "{":
                raise ErreurImport("Le fichier de conversations est incomplet ou invalide.")
            while True:
                try:
                    objet, position = decodeur.raw_decode(tampon)
                    break
                except json.JSONDecodeError:
                    if fin:
                        raise
                    if len(tampon) > 24 * MIO:
                        raise ErreurImport("Une conversation est trop volumineuse ou illisible.")
                    avancer()
            yield objet
            del objet
            tampon = tampon[position:]
            if suivant() == "]":
                break
            if suivant() != ",":
                raise ErreurImport("Le JSON semble incomplet. Vérifie ton export.")
            tampon = tampon[1:]
    tampon = tampon[1:]
    if suivant():
        raise ErreurImport("Le fichier contient des données inattendues après la liste.")


def lire_export(fichiers):
    if not fichiers or sum(f.size for f in fichiers) > 2048 * MIO:
        raise ErreurImport("Sélectionne au maximum 2 Gio au total.")
    for fichier in fichiers:
        fichier.seek(0)
    if any(f.name.lower().endswith(".zip") for f in fichiers):
        if len(fichiers) != 1:
            raise ErreurImport("Sélectionne un seul ZIP ou plusieurs JSON séparés.")
        with zipfile.ZipFile(fichiers[0]) as archive:
            parties = [p for p in archive.infolist()
                       if not p.is_dir() and NOM_JSON.fullmatch(Path(p.filename).name)]
            if not parties:
                raise ErreurImport("Aucun fichier conversations.json ou conversations-000.json dans ce ZIP.")
            if sum(p.file_size for p in parties) > 2048 * MIO:
                raise ErreurImport("Le ZIP dépasse 2 Gio de JSON décompressés.")
            for partie in parties:
                if partie.flag_bits & 1 or partie.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ErreurImport("Extrais les JSON de ce ZIP sur ton ordinateur, puis importe-les ensemble.")
                with archive.open(partie) as flux:
                    yield from lire_liste(flux)
    else:
        for fichier in fichiers:
            if not fichier.name.lower().endswith(".json"):
                raise ErreurImport("Ce format n’est pas pris en charge. Choisis des JSON ou un ZIP.")
            yield from lire_liste(fichier)


def horodatage(valeur):
    if isinstance(valeur, (int, float)) and 0 < valeur < 4102444800:
        return float(valeur)
    return None


def fil_visible(conv):
    """Suivre le chemin de la dernière réponse pour exclure les variantes régénérées."""
    noeuds = conv["mapping"]
    cle = conv.get("current_node")
    chemin = []
    vus = set()
    while isinstance(cle, str) and cle in noeuds and cle not in vus:
        vus.add(cle)
        noeud = noeuds[cle]
        if not isinstance(noeud, dict):
            break
        chemin.append(noeud)
        cle = noeud.get("parent")
    chemin.reverse()
    if not chemin:
        # Certains exports ne décrivent pas de branche active.
        chemin = [n for n in noeuds.values() if isinstance(n, dict)]
        def date_noeud(n):
            msg = n.get("message")
            return (horodatage(msg.get("create_time")) or 0) if isinstance(msg, dict) else 0
        chemin.sort(key=date_noeud)

    fil = []
    for noeud in chemin:
        msg = noeud.get("message")
        if not isinstance(msg, dict):
            continue
        auteur = msg.get("author")
        role = auteur.get("role") if isinstance(auteur, dict) else None
        meta = msg.get("metadata")
        if role not in ("user", "assistant") or (isinstance(meta, dict) and meta.get("is_visually_hidden_from_conversation")):
            continue
        if msg.get("recipient") not in (None, "all") or msg.get("channel") in ("analysis", "commentary"):
            continue
        contenu = msg.get("content")
        if not isinstance(contenu, dict):
            continue
        genre = contenu.get("content_type", "text")
        if genre not in ("text", "multimodal_text", "code", "image_asset_pointer", "audio_transcription"):
            continue
        morceaux = []
        parties = contenu.get("parts")
        if isinstance(parties, list):
            for partie in parties:
                if isinstance(partie, str):
                    morceaux.append(partie)
                elif isinstance(partie, dict):
                    if partie.get("content_type") in ("text", "audio_transcription") and isinstance(partie.get("text"), str):
                        morceaux.append(partie["text"])
                    else:
                        morceaux.append("[Pièce jointe non reproduite]")
        if not morceaux and isinstance(contenu.get("text"), str):
            morceaux.append(contenu["text"])
        if not morceaux and genre=="image_asset_pointer":
            morceaux.append("[Image non reproduite]")
        texte = "\n".join(morceaux).strip()
        if texte:
            fil.append((role, horodatage(msg.get("create_time")), texte))
    return fil


def preparer_donnees(conversations_importees):
    # Conserver les fils pour la session, séparément des statistiques.
    archives = {}
    taille_fils = 0
    themes = {}
    lignes = []
    caracteres = 0
    for conv in conversations_importees:
        cid = conv.get("conversation_id") or conv.get("id")
        noeuds = conv.get("mapping")
        if not isinstance(cid, str) or not cid or not isinstance(noeuds, dict):
            raise ErreurImport("Format non reconnu. Sélectionne uniquement les JSON de conversations ChatGPT.")
        titre = conv.get("title")
        titre = " ".join(titre.split())[:400] if isinstance(titre, str) else ""
        themes[cid] = classifier_theme(titre)
        fil = fil_visible(conv)
        taille_fils += sum(len(texte) for _,_,texte in fil)
        if taille_fils > 80 * MIO:
            raise ErreurImport("Trop de texte pour cette session. Sélectionne moins de fichiers JSON.")
        if cid not in archives or len(fil) > len(archives[cid][2]):
            archives[cid] = (titre or "Sans titre", horodatage(conv.get("create_time")), fil)
        if len(themes) > 30000:
            raise ErreurImport("Import trop volumineux. Utilise moins de fichiers JSON.")
        for cle, noeud in noeuds.items():
            message = noeud.get("message") if isinstance(noeud, dict) else None
            if not isinstance(message, dict):
                continue
            auteur = message.get("author")
            role = auteur.get("role") if isinstance(auteur, dict) else None
            if role not in ("user", "assistant"):
                continue
            date = message.get("create_time")
            if not isinstance(date, (float, int)) or not 0 < date < 4102444800:
                continue
            contenu = message.get("content")
            texte = ""
            if role == "user" and isinstance(contenu, dict):
                parties = contenu.get("parts")
                if isinstance(parties, list):
                    texte = " ".join(p for p in parties if isinstance(p, str))
            caracteres += len(texte)
            if len(lignes) >= 150000 or caracteres > 25 * MIO:
                raise ErreurImport("Export trop volumineux pour l’application en ligne. Importe moins de JSON à la fois.")
            identifiant = message.get("id") or cle
            lignes.append((cid, str(identifiant), role, date, texte))
    if not lignes:
        raise ErreurImport("Aucun message daté à analyser. Vérifie les fichiers sélectionnés.")

    df_msg = pd.DataFrame(lignes, columns=["conversation_id", "message_id", "role", "create_time", "texte"])
    df_msg = df_msg.drop_duplicates(["conversation_id", "message_id"]).copy()
    df_msg["create_time"] = pd.to_datetime(df_msg["create_time"], unit="s", utc=True)
    df_msg["date"] = df_msg["create_time"].dt.date
    df_msg["heure"] = df_msg["create_time"].dt.hour
    # Les signes de ponctuation isolés ne comptent pas comme des mots.
    motif = re.compile(r"[^\W_]+(?:[’'-][^\W_]+)*")
    df_msg["nombre_mots"] = df_msg["texte"].map(lambda texte: sum(1 for _ in motif.finditer(texte)))
    df_msg["categorie"] = df_msg["conversation_id"].map(themes)
    df_conv = df_msg[["conversation_id", "categorie"]].drop_duplicates()
    df_conv = df_conv.copy()
    for i, colonne in enumerate(["titre", "creation", "fil"]):
        df_conv[colonne] = df_conv["conversation_id"].map(lambda cid: archives[cid][i])
    return df_conv, df_msg


# 3. Identité visuelle commune
VIOLET = "#A78BFA"
BLEU = "#60A5FA"
CYAN = "#22D3EE"
INDIGO = "#818CF8"
PALETTE = ["#A78BFA", "#22D3EE", "#60A5FA", "#818CF8", "#C084FC", "#34D399", "#F59E0B", "#64748B"]

st.html('''
<style>
.stApp {
    background: radial-gradient(ellipse at 98% 0%, #312061 0%, transparent 32%),
                radial-gradient(ellipse at 60% 100%, #17254b 0%, transparent 45%), #10192c;
    color: #f1f5ff;
    font-family: "Segoe UI Variable", "Segoe UI", Arial, sans-serif;
}
[data-testid="stHeader"] { background: transparent; height: 2.55rem; }
[data-testid="stMainBlockContainer"] {
    max-width: 1650px; padding: 2.25rem 1.65rem 1.5rem;
}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: .85rem; }
[data-testid="stSidebar"] {
    background: linear-gradient(160deg, #17223b 0%, #101a2e 46%, #111c30 100%);
    border-right: 1px solid #293852;
}
[data-testid="stSidebarContent"] {padding: 0 12px !important; gap: 5px !important;}
[data-testid="stSidebarHeader"] {padding: .1rem .25rem; height:36px !important; min-height:36px !important; margin:0 !important;}
[data-testid="stSidebarUserContent"] {padding: .1rem .3rem .6rem !important; margin-top:0 !important;}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: .48rem; }
[data-testid="stSidebar"] hr { margin: .55rem 0; border-color: #35435c; }
.sidebar-heading {font-size: 19px; font-weight: 720; letter-spacing: -.5px; margin: 0 0 .45rem; color:#f4f6ff;}
.sidebar-version {font-size: 11px; color:#aab8d2; font-weight: 500; margin: 0 0 .45rem;}
.sidebar-section {display:flex; align-items:center; gap:9px; font-weight:650; font-size:15px; color:#edf1ff; margin: .15rem 0 .1rem;}
[data-testid="stSidebar"] [data-testid="stButton"] button {
    min-height: 41px; border-radius: 9px; color:#e7edff; width:100%;
    border: 1px solid #34445f; background: #19263c;
    transition: background .15s, border-color .15s;
}
[data-testid="stSidebar"] [class*="st-key-nav_"] button {
    justify-content: flex-start; padding: .55rem .7rem; gap:.7rem;
    border-color: transparent; background:transparent;
}
[data-testid="stSidebar"] [class*="st-key-nav_"] button > div {justify-content:flex-start; gap:.65rem;}
[data-testid="stSidebar"] [class*="st-key-nav_"] button p {font-size:14px; font-weight:600; color:inherit;}
[data-testid="stSidebar"] [class*="st-key-nav_"] button:hover {background:#22334e;border-color:#5168a0;}
[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"],
[data-testid="stSidebar"] [class*="st-key-nav_"] [data-testid="stBaseButton-primary"] {
    color: white; border: 1px solid #9a7cff;
    background: linear-gradient(115deg,#8b5cf6,#6357ef 60%,#4f46e5);
    box-shadow:0 4px 14px #6951db44;
}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {font-size: 12.5px; color:#d5def0;}
[data-testid="stSidebar"] [data-baseweb="select"] > div,
[data-testid="stSidebar"] [data-baseweb="input"] { background:#1b2941; border-color:#40516c; border-radius:9px; }
[data-testid="stSidebar"] [data-baseweb="tag"] { background:#6356de; color:white; border-radius:6px; }
/* Le bandeau suit la largeur réellement disponible, même avec la barre latérale ouverte. */
.ai-entete {container-type:inline-size; width:100%;}
.ai-bandeau {
    display:flex; align-items:center; justify-content:space-between;
    position:relative; isolation:isolate; overflow:hidden; gap:20px;
    padding:clamp(20px,2.4cqw,35px) clamp(20px,2.9cqw,44px);
    border-radius:clamp(14px,1.7cqw,24px); color:#fafbff;
    background:radial-gradient(ellipse 42% 175% at 36% 115%,#332281a6,transparent 83%),
               linear-gradient(110deg,#0c1026,#17183e 49%,#0b142d);
    box-shadow:inset 0 0 0 1px #b8b8ff25, 0 5px 16px #07092124;
    line-height:1.25; text-align:left; overflow-wrap:anywhere;
}
.ai-bandeau::after {content:"";position:absolute;inset:auto 0 0;height:4px;
    background:linear-gradient(95deg,#5832b0,#ac65ff 35%,#703dff 60%,#338bff);}
.ai-bandeau img.ai-vagues {position:absolute;inset:0;width:100%;height:100%;object-fit:fill;
    z-index:-1;pointer-events:none;}
.ai-marque,.ai-campus {display:flex;align-items:center;min-width:0;}
.ai-marque {gap:clamp(13px,1.7cqw,26px);}
.ai-marque img {width:clamp(50px,6.45cqw,94px);height:auto;flex:none;}
.ai-nom {font-size:clamp(30px,4cqw,56px);font-weight:800;line-height:1.1;letter-spacing:-.04em;}
.ai-nom span {color:#bfa6ff;}
@supports (background-clip:text) {
    .ai-nom span {background:linear-gradient(100deg,#ce99ff,#9973ff 42%,#52d7ff);
        background-clip:text;color:transparent;}
}
.ai-legende {font-size:clamp(14px,1.63cqw,23px);line-height:1.35;margin-top:3px;color:#eff1ff;}
.ai-campus {gap:clamp(9px,1.1cqw,16px);font-size:clamp(16px,1.93cqw,28px);
    letter-spacing:-.02em;font-weight:650;}
.ai-campus img {width:clamp(30px,4.2cqw,60px);height:auto;flex:none;}
@container (max-width: 700px) {
    .ai-bandeau {flex-direction:column;align-items:flex-start;gap:14px;padding:18px 20px 20px;}
    .ai-campus {font-size:14px;gap:8px;color:#e3defc;}
    .ai-campus img {width:22px;}
    .ai-bandeau img.ai-vagues {opacity:.45;}
}
@container (max-width: 430px) {
    .ai-marque {display:grid;grid-template-columns:40px 1fr;gap:9px 11px;}
    .ai-marque img {width:40px;}
    .ai-identite {display:contents;}
    .ai-legende {grid-column:1 / -1;margin:0;}
    .ai-nom {font-size:clamp(22px,8cqw,30px);}
    .ai-bandeau {padding-inline:16px;}
}
@media (forced-colors:active) {.ai-nom span {color:CanvasText;}}
.section-head {display:flex; align-items:flex-start; gap:12px; margin-top:1px;}
.section-head::before {content:""; flex:0 0 5px;height:34px;background:linear-gradient(#c084fc,#7663ef); border-radius:6px; margin-top:3px;}
.section-name {font-size:clamp(22px,2.4vw,32px);font-weight:750;line-height:1.15;letter-spacing:-.7px;color:#f7f8ff;}
.section-period {font-size:13px;color:#adbbd4;margin-top:5px;}
.kpi-grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;}
.kpi-card {position:relative;overflow:hidden;min-width:0;min-height:110px;display:flex;align-items:center;gap:12px;border:1px solid #465774;border-radius:15px;padding:17px 13px 19px;background:linear-gradient(155deg,#1c2943,#17243b 65%,#20274c);box-shadow:0 5px 16px #00000030;}
.kpi-card::after {content:"";position:absolute;bottom:0;left:0;right:0;height:4px;background:var(--accent);box-shadow:0 -6px 23px var(--accent);}
.kpi-icon {flex:0 0 44px;width:44px;height:44px;display:grid;place-items:center;border-radius:12px;background:linear-gradient(145deg,var(--accent),var(--deep));box-shadow:inset 0 1px 5px #ffffff38,0 5px 13px #00000022;}
.kpi-text {min-width:0;}
.kpi-label {color:#d5def2;font-size:clamp(11px,1vw,14px);line-height:1.25;font-weight:500;}
.kpi-value {color:#f7faff;font-size:clamp(23px,2.4vw,35px);font-weight:750;letter-spacing:-.7px;line-height:1.2;font-variant-numeric:tabular-nums;margin-top:5px;white-space:nowrap;}
[class*="st-key-chart_"] [data-testid="stVerticalBlockBorderWrapper"],
[class*="st-key-chart_"][data-testid="stVerticalBlockBorderWrapper"] {background:linear-gradient(150deg,#1b2840,#152136);border:1px solid #40516b;border-radius:16px;box-shadow:0 6px 16px #00000026;}
/* Le conteneur à clé est aussi stylé directement selon la version de Streamlit. */
[data-testid="stVerticalBlock"][class*="st-key-chart_"] {background:linear-gradient(150deg,#1b2840,#152136);border:1px solid #40516b;border-radius:16px;box-shadow:0 6px 16px #00000026;}
.chart-heading {display:flex;gap:9px;align-items:center;font-size:clamp(15px,1.55vw,20px);font-weight:720;color:#f1f4ff;letter-spacing:-.35px;line-height:1.25;}
.chart-heading img {width:24px;height:24px;flex:none;}
@media (max-width:1150px) {
    [data-testid="stMainBlockContainer"] {padding-left:1rem;padding-right:1rem;}
    .kpi-grid {gap:9px;}
    .kpi-card {gap:8px;padding:13px 9px 16px;}
    .kpi-icon {width:36px;height:36px;flex-basis:36px;}
}
@media (max-width:900px) {.kpi-grid {grid-template-columns:repeat(2,minmax(0,1fr));}}
@media (max-width:450px) {.kpi-grid {grid-template-columns:1fr;}}

/* Proposition de section d’insights, dans la continuité du tableau de bord. */
.insights-title {display:flex;align-items:center;gap:10px;font-size:21px;font-weight:720;color:#f4f6ff;letter-spacing:-.3px;}
.insights-title img {width:23px;height:23px;}
.insights-header {display:flex;align-items:center;justify-content:space-between;margin:9px 0 12px;gap:12px;}
.insights-filter {font-size:12px;color:#aab8d2;}
.insight-grid {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;}
.insight-card {min-width:0;background:linear-gradient(145deg,#1b2840,#17223a);border:1px solid #40516b;border-radius:14px;padding:15px 17px 14px;box-shadow:0 6px 16px #00000026;}
.insight-top {display:flex;align-items:center;gap:9px;font-size:13px;font-weight:650;color:#c7d2e8;}
.insight-ico {display:grid;place-items:center;flex:0 0 31px;width:31px;height:31px;border-radius:8px;background:color-mix(in srgb,var(--accent) 15%,#18243d);}
.insight-number {font-size:24px;color:#f6f7ff;font-weight:740;letter-spacing:-.5px;margin:9px 0 3px;}
.insight-copy {font-size:13px;color:#acbad5;line-height:1.55;}
.insight-copy b {color:#eef2ff;font-weight:650;}
.insight-note {font-size:11px;color:#96a6c1;margin-top:8px;}
@media (max-width:900px){.insight-grid{grid-template-columns:1fr;}.insights-header{flex-wrap:wrap;}}

.st-key-chart_tendance [role="radio"][aria-checked="true"],
.st-key-chart_tendance [role="radio"][aria-checked="true"] p {color:#E7DFFF !important;}
.th-liste {display:flex;flex-direction:column;gap:12px;padding:4px 5px;}
.th-ligne {display:grid;grid-template-columns:1fr auto 59px;gap:6px 12px;align-items:center;font-size:13px;color:#e3eaf9;font-variant-numeric:tabular-nums;}
.th-nom,.th-legende span {display:flex;align-items:center;gap:8px;line-height:1.2;}
.th-ligne span {text-align:right;color:#becde5;}
.th-nom i,.th-legende i {width:9px;height:9px;flex-shrink:0;border-radius:3px;background:var(--teinte);}
.th-piste {grid-column:1/-1;background:#2c3c56;border-radius:5px;height:5px;}
.th-piste div {background:var(--teinte);border-radius:5px;height:100%;}
.th-legende {display:flex;gap:8px 18px;font-size:12px;color:#c5d2e8;flex-wrap:wrap;}
.th-bilan {display:flex;align-items:center;gap:9px;border-top:1px solid #354560;padding:12px 0 0;color:#d4def2;font-size:13px;line-height:1.5;}
.th-bilan img {flex:none;}
.st-key-chart_distribution_prompts [role="radio"][aria-checked="true"] p,
.st-key-chart_vocabulaire [role="radio"][aria-checked="true"] p,
.st-key-chart_theme_parts [role="radio"][aria-checked="true"] p {color:#ebdfff !important;}
@media (max-width:620px){.th-ligne {font-size:12px;gap:5px 7px;}.th-liste {padding:0;}}

.tempo-stats {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;}
.tempo-stats .insight-card {border-top:2px solid var(--accent);padding:13px 15px 14px;}
.tempo-stats .insight-number {font-size:clamp(23px,2.1vw,30px);margin:7px 0 2px;line-height:1.15;}
.tempo-stats .insight-copy {font-size:12px;}
.tempo-head,.tempo-scale {display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.tempo-head {justify-content:space-between;}
.tempo-scale {font-size:12px;color:#cad6ee;gap:4px;}
.tempo-scale i {height:12px;width:18px;border-radius:3px;}
.tempo-note {font-size:13px;line-height:1.45;color:#c2d0e9;}
.tempo-note b {color:#58deed;}
@media (max-width:1070px){.tempo-stats {grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;}}
@media (max-width:550px){.tempo-stats .insight-card {padding:10px;}.tempo-stats .insight-ico {display:none;}.tempo-stats .insight-top {font-size:12px;}.tempo-stats .insight-copy {line-height:1.3;}}
</style>
''')

# Icônes vectorielles : aucune image ni police externe nécessaire.
ICONES = {
    "universite": '<path stroke-width="1.25" d="M1 7 12 2l11 5H1ZM2 9h20M4 10v8m5-8v8m6-8v8m5-8v8M2 19h20M1 21h22"/>',
    "conversations": '<path d="M20 11a7 7 0 0 1-7 7H7l-4 3v-6a7 7 0 0 1 4-13h6a7 7 0 0 1 7 7z"/><path d="M7 8h9M7 12h6"/>',
    "messages": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m3 7 9 6 9-6"/>',
    "moyenne": '<path d="m3 17 6-7 5 4 7-9"/><circle cx="3" cy="17" r="1.5"/><circle cx="9" cy="10" r="1.5"/><circle cx="14" cy="14" r="1.5"/><circle cx="21" cy="5" r="1.5"/>',
    "utilisateur": '<circle cx="12" cy="7" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2z"/>',
    "barres": '<rect x="3" y="13" width="4" height="8" rx="1" fill="currentColor" stroke="none"/><rect x="10" y="8" width="4" height="13" rx="1" fill="currentColor" stroke="none"/><rect x="17" y="3" width="4" height="18" rx="1" fill="currentColor" stroke="none"/>',
    "anneau": '<circle cx="12" cy="12" r="8" stroke-width="4" stroke-dasharray="33 17"/><path d="M12 2v10h10" stroke-width="2.5"/>',
    "source": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    "pic": '<path d="M3 19 9 13l4 4 8-11M15 6h6v6"/>',
    "horloge": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "calendrier": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4M17 3v4M3 10h18M8 14h2M14 14h2M8 17h2"/>',
    "ampoule": '<path d="M9 18h6M10 22h4M8 15a6 6 0 1 1 8 0l-1 2H9z"/>',
    "filtres": '<path d="M3 5h18M6 11h12M10 17h4"/>'
}

def image_icone(nom, couleur="#FFFFFF", taille=24):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" color="{couleur}" '
           f'stroke="{couleur}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{ICONES[nom]}</svg>')
    image = base64.b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{image}" width="{taille}" height="{taille}" alt="">'


def afficher_entete():
    logo = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
    <defs><linearGradient id="fond" x2="1" y2="1">
    <stop stop-color="#b58aff"/><stop offset=".48" stop-color="#8436ff"/>
    <stop offset="1" stop-color="#3022ce"/></linearGradient></defs>
    <rect width="64" height="64" rx="15" fill="url(#fond)"/>
    <path d="M17 46V37 M32 46V26 M47 46V16" stroke="white" stroke-width="9" stroke-linecap="round"/>
    </svg>"""
    # Courbes purement décoratives en arrière-plan, séparées des deux blocs de texte.
    courbes = "".join(
        f'<path d="M{159+i*27} -8 C465 {6-i*5} 420 {131-i*2} 600 {104-i} '
        f'S790 {152-i*5} 1020 {88-i*2.7}"/>' for i in range(10)
    )
    vagues = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 114" preserveAspectRatio="none">
    <defs><linearGradient id="trait"><stop stop-color="#7551ff" stop-opacity="0"/>
    <stop offset=".23" stop-color="#ac47ff" stop-opacity=".58"/>
    <stop offset=".42" stop-color="#5a49fa" stop-opacity=".08"/>
    <stop offset=".63" stop-color="#2aaaff" stop-opacity=".55"/>
    <stop offset=".84" stop-color="#974eff" stop-opacity=".78"/>
    <stop offset="1" stop-color="#11afff" stop-opacity=".6"/></linearGradient></defs>
    <g fill="none" stroke="url(#trait)" stroke-width=".58">{courbes}</g></svg>"""
    image = base64.b64encode(logo.encode()).decode()
    motif = base64.b64encode(vagues.encode()).decode()
    st.html(f"""
    <div class="ai-entete">
      <div class="ai-bandeau">
        <img class="ai-vagues" src="data:image/svg+xml;base64,{motif}" alt="">
        <div class="ai-marque">
          <img src="data:image/svg+xml;base64,{image}" alt="">
          <div class="ai-identite">
            <div class="ai-nom" translate="no" lang="en" role="heading" aria-level="1">AI <span>Insight</span></div>
            <div class="ai-legende">Analyse des usages de l’intelligence artificielle</div>
          </div>
        </div>
        <div class="ai-campus">{image_icone("universite", "#C1A4FF", 40)}<span>Université de Strasbourg</span></div>
      </div>
    </div>""")


def titre_section(titre, debut, fin):
    st.html(f'<div class="section-head"><div><div class="section-name">{titre}</div><div class="section-period">Activité importée · {debut:%d/%m/%Y} — {fin:%d/%m/%Y} · UTC</div></div></div>')


def nombre_fr(n):
    return f"{n:,}".replace(",", " ")


def carte_kpi(titre, valeur, icone, couleur, profonde):
    return f'''<div class="kpi-card" style="--accent:{couleur};--deep:{profonde}"><div class="kpi-icon">{image_icone(icone, taille=26)}</div><div class="kpi-text"><div class="kpi-label">{titre}</div><div class="kpi-value">{valeur}</div></div></div>'''


def afficher_indicateurs(conversations, messages, prompts):
    cartes = [
        carte_kpi("Conversations", nombre_fr(len(conversations)), "conversations", VIOLET, "#6841A6"),
        carte_kpi("Messages", nombre_fr(len(messages)), "messages", BLEU, "#1F5A96"),
        carte_kpi("Msg / conversation", f"{len(messages)/max(len(conversations),1):.1f}".replace(".", ","), "moyenne", CYAN, "#096B80"),
        carte_kpi("Part utilisateur", f"{100*len(prompts)/max(len(messages),1):.0f} %", "utilisateur", INDIGO, "#4840AA")
    ]
    st.html('<div class="kpi-grid">' + ''.join(cartes) + '</div>')

# 4. Navigation Streamlit native : pas de boutons radio dont le texte peut être masqué.
PAGES = {
    "Vue d’ensemble": ":material/dashboard:",
    "Analyse temporelle": ":material/schedule:",
    "Analyse thématique": ":material/sell:",
    "Analyse des prompts": ":material/chat_bubble_outline:",
    "Mes conversations": ":material/forum:"
}
# Ne pas reprendre un export chargé avec une ancienne version.
if "lot_actif" not in st.session_state:
    st.session_state.pop("analyse_importee", None)
    st.session_state.pop("conversation_active", None)
    st.session_state.pop("erreur_import", None)
    st.session_state.lot_actif = 0

importe = "analyse_importee" in st.session_state and st.session_state.lot_actif > 0
if not importe or "page" not in st.session_state or st.session_state.page not in PAGES:
    st.session_state.page = "Vue d’ensemble"

def ouvrir_page(nom):
    st.session_state.page = nom


with st.sidebar:
    st.html('<div class="sidebar-heading">Espace analytique</div><div class="sidebar-version">Version 1.8</div>')
    for i, (nom, icone) in enumerate(PAGES.items()):
        st.button(nom, icon=icone, key=f"nav_{i}", disabled=not importe, on_click=ouvrir_page, args=(nom,),
                  type="primary" if importe and st.session_state.page == nom else "secondary", width="stretch")
    st.divider()

page = st.session_state.page

# DESIGN FINAL AI INSIGHT
st.html('''
<style>
[data-testid="stMainBlockContainer"] {
    padding-top: 3.15rem !important;
}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
    gap: .38rem;
}
[data-testid="stSidebar"] [data-testid="stButton"] button {
    min-height: 36px;
}
[data-testid="stSidebar"] [class*="st-key-nav_"] button {
    padding-top: .42rem;
    padding-bottom: .42rem;
}
</style>
''')

# 5. Uniquement les fichiers importés dans cette session.
def reinitialiser_filtres():
    # Créer de nouveaux widgets afin de réinitialiser aussi les valeurs visibles.
    st.session_state.revision_filtres = st.session_state.get("revision_filtres", 0) + 1
    st.session_state.revision_temps = st.session_state.get("revision_temps", 0) + 1


def effacer_donnees():
    """Retirer ensemble les résultats, le fil actif et les critères de recherche."""
    for nom in ("analyse_importee", "conversation_active", "erreur_import", "recherche_version"):
        st.session_state.pop(nom, None)
    st.session_state.lot_actif = 0
    reinitialiser_filtres()
    st.session_state.numero_import = st.session_state.get("numero_import", 0) + 1


def traiter_import(cle):
    """Chaque sélection remplace le lot entier, sans mélange entre deux exports."""
    fichiers = st.session_state.get(cle, [])
    effacer_donnees()
    if not fichiers:
        return
    try:
        donnees = preparer_donnees(lire_export(fichiers))
    except ErreurImport as erreur:
        st.session_state.erreur_import = str(erreur)
    except (ValueError, TypeError, RecursionError, RuntimeError, EOFError, OSError,
            zipfile.BadZipFile, zlib.error, OverflowError, NotImplementedError):
        st.session_state.erreur_import = "Lecture impossible. Vérifiez le format des fichiers JSON ou ZIP."
    else:
        st.session_state.analyse_importee = donnees
        st.session_state.lot_actif = len(fichiers)


def selecteur_export():
    cle = f"import_v17_{st.session_state.get('numero_import', 0)}"
    st.file_uploader(
        "Un ZIP ou plusieurs JSON", type=["json", "zip"], accept_multiple_files=True,
        key=cle, on_change=traiter_import, args=(cle,)
    )
    st.caption("Déposez le ZIP original OpenAI ou tous les JSON ensemble. Analyse automatique de toutes les conversations. Maximum 2 Gio au total et 2 Gio de JSON décompressés.")



# Une fin normale de la vue libère les anciens widgets de la session.
def afficher_application():
    afficher_entete()
    if not importe:
        st.sidebar.caption("Aucun export chargé")
        st.sidebar.caption("Les cinq vues seront disponibles après l’import.")
        with st.container(horizontal_alignment="center"):
            with st.container(width=720, border=True, key="accueil_import"):
                st.subheader("Importer un export ChatGPT", anchor=False)
                st.write("Choisissez vos fichiers pour afficher vos statistiques et retrouver vos conversations. L’analyse démarre automatiquement.")
                if st.session_state.get("erreur_import"):
                    st.error(st.session_state.erreur_import + " Aucune donnée n’est affichée.")
                st.caption("Les fichiers sont envoyés au serveur Streamlit. Privilégiez les JSON anonymisés.")
                selecteur_export()
        return

    df_conversations, df_messages = st.session_state.analyse_importee
    with st.sidebar:
        n = st.session_state.lot_actif
        total = len(df_conversations)
        st.caption(f"Export actif · {n} fichier{'s' if n > 1 else ''} · {nombre_fr(total)} conversation{'s' if total > 1 else ''}")
        with st.expander("Remplacer l’export", icon=":material/upload_file:"):
            st.caption("La sélection est envoyée au serveur Streamlit et remplace les données actuelles, même en cas d’erreur.")
            selecteur_export()
        st.button("Effacer les données", key="effacer", on_click=effacer_donnees,
                  icon=":material/delete:", width="stretch")


    # PDF distinct du rapport statistique. Le contenu reste du texte, jamais du HTML exécuté.
    def unite(n, mot="message"):
        return f"{nombre_fr(int(n))} {mot}" + ("s" if n > 1 else "")


    def pdf_conversation(titre, fil, fuseau):
        from io import BytesIO
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.colors import HexColor
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from matplotlib import get_data_path

        polices = Path(get_data_path()) / "fonts" / "ttf"
        for nom, fichier in [("AIRegular", "DejaVuSans.ttf"), ("AIBold", "DejaVuSans-Bold.ttf")]:
            if nom not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(nom, str(polices / fichier)))
        symboles = pdfmetrics.getFont("AIRegular").face.charWidths
        def nettoyer(texte):
            # Rendre les caractères non couverts par la police sous forme de code Unicode.
            texte = texte.replace("\r\n","\n").replace("\r","\n").expandtabs(4)
            return "".join(c if c=="\n" or (ord(c) in symboles and ord(c)>=32)
                           else f"[U+{ord(c):04X}]" for c in texte if ord(c)>=32 or c=="\n")

        def couper(texte, largeur, police, taille):
            # Éviter la coupure des mots, sauf pour une URL ou un identifiant très long.
            largeurs = pdfmetrics.getFont(police).face.charWidths
            for ligne in nettoyer(texte).split("\n"):
                if not ligne.strip():
                    yield ""
                    continue
                debut = 0
                while debut < len(ligne):
                    largeur_ligne = 0
                    espace = debut
                    pos = debut
                    while pos < len(ligne):
                        largeur_ligne += largeurs.get(ord(ligne[pos]),1000)*taille/1000
                        if largeur_ligne > largeur:
                            break
                        if ligne[pos] == " ":
                            espace = pos+1
                        pos += 1
                    if pos < len(ligne) and espace > debut:
                        pos = espace
                    pos = max(pos, debut+1)
                    yield ligne[debut:pos].rstrip()
                    debut = pos

        sortie = BytesIO()
        largeur, hauteur = A4
        doc = Canvas(sortie, pagesize=A4, pageCompression=1)
        doc.setTitle("AI Insight · Conversation")
        doc.setAuthor("AI Insight")
        nuit, gris = "#17233B", "#53637E"
        def ecrire(x,y,texte,taille=10,couleur=nuit,gras=False,droite=False):
            doc.setFillColor(HexColor(couleur))
            doc.setFont("AIBold" if gras else "AIRegular",taille)
            (doc.drawRightString if droite else doc.drawString)(x,y,texte)

        def nouvelle_page():
            if doc.getPageNumber() > 800:
                raise ValueError("Conversation trop volumineuse")
            doc.setFillColor(HexColor(nuit))
            doc.rect(0, hauteur-67, largeur, 67, stroke=0, fill=1)
            ecrire(38,hauteur-42,"AI Insight",18,"#FFFFFF",True)
            ecrire(largeur-38,hauteur-40,"Conversation personnelle",10,"#DAD8FC",True,True)
            doc.setStrokeColor(HexColor("#D7DFF0"))
            doc.line(38,45,largeur-38,45)
            ecrire(38,27,"Échange extrait de ChatGPT  ·  "+fuseau,8,gris)
            ecrire(largeur-38,27,f"Page {doc.getPageNumber()}",8,gris,droite=True)
            return hauteur-94

        y = nouvelle_page()
        for ligne in couper(titre,largeur-76,"AIBold",15):
            if y < 84:
                doc.showPage()
                y = nouvelle_page()
            ecrire(38,y,ligne,15,nuit,True)
            y -= 20
        if y < 94:
            doc.showPage()
            y = nouvelle_page()
        ecrire(38,y-2,unite(len(fil))+"  ·  Texte du fil sélectionné  ·  Pièces jointes exclues",9,gris)
        y -= 28
        for role, instant, texte in fil:
            humain = role == "user"
            accent = "#6542BD" if humain else "#08768A"
            fond = "#F2EFFE" if humain else "#EDF7F9"
            auteur = "Vous" if humain else "Assistant"
            date = date_affichee(instant, fuseau)
            lignes = iter(couper(texte,largeur-108,"AIRegular",10))
            premiere = next(lignes, None)
            suite = False
            while premiere is not None:
                if y < 126:
                    doc.showPage()
                    y = nouvelle_page()
                capacite = max(1, int((y-60-38)/14))
                bloc = [premiere]
                for _ in range(capacite-1):
                    ligne = next(lignes,None)
                    if ligne is None:
                        break
                    bloc.append(ligne)
                bas = y - 35 - 14*len(bloc)
                doc.setFillColor(HexColor(fond))
                doc.roundRect(38,bas,largeur-76,y-bas,7,stroke=0,fill=1)
                doc.setFillColor(HexColor(accent))
                doc.roundRect(38,bas+5,3,y-bas-10,1.5,stroke=0,fill=1)
                ecrire(53,y-17,auteur + (" · suite" if suite else ""),10,accent,True)
                ecrire(largeur-53,y-17,date,8,gris,droite=True)
                for i, ligne in enumerate(bloc):
                    ecrire(53,y-34-i*14,ligne)
                y = bas-10
                suite = True
                premiere = next(lignes,None)
        doc.save()
        return sortie.getvalue()


    def date_affichee(instant, fuseau):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        if instant is None or pd.isna(instant):
            return "Date non précisée"
        return datetime.fromtimestamp(instant, ZoneInfo(fuseau)).strftime("%d/%m/%Y · %H:%M")


    def cle_recherche(texte):
        import unicodedata
        return "".join(c for c in unicodedata.normalize("NFD", texte.casefold())
                       if not unicodedata.combining(c))


    def retrouver_fils(conversations, du, au, recherche, fuseau):
        from datetime import datetime, time, timedelta
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(fuseau)
        debut = datetime.combine(du, time.min, tzinfo=zone).timestamp() if du else float("-inf")
        # Minuit local du lendemain inclut toute la dernière journée, même au changement d’heure.
        fin = (datetime.combine(au + timedelta(days=1), time.min, tzinfo=zone).timestamp()
               if au else float("inf"))
        terme = cle_recherche(recherche.strip())
        resultats = []
        for ligne in conversations.itertuples(index=False):
            if not ligne.fil or (terme and terme not in cle_recherche(ligne.titre)):
                continue
            dates = [d for _, d, _ in ligne.fil if d is not None]
            if pd.notna(ligne.creation):
                dates.append(ligne.creation)
            if du or au:
                dates = [d for d in dates if debut <= d < fin]
                if not dates:
                    continue
            resultats.append((max(dates,default=0), ligne))
        return sorted(resultats, key=lambda paire: paire[0], reverse=True)


    def mes_conversations(conversations):
        from html import escape
        from hashlib import sha256
        source = st.session_state.get("numero_import",0)
        version = st.session_state.get("recherche_version",0)
        prefixe = f"cherche_{source}_{version}"
        st.html(f'<div class="section-head"><div><div class="section-name">Mes conversations</div>'
                f'<div class="section-period">Export de la session · Le PDF contient le texte de la conversation choisie.</div></div></div>')
        with st.container(key="chart_recherche", border=True):
            st.html(f'<div class="chart-heading">{image_icone("calendrier", VIOLET)}Retrouver une conversation</div>')
            a, d, b, c = st.columns([1, 1, 1.4, 1.1], gap="medium")
            options_date = dict(value=None, format="DD/MM/YYYY",
                                min_value=pd.Timestamp("1970-01-01").date(),
                                max_value=pd.Timestamp("2100-01-01").date())
            du = a.date_input("Date de début", key=prefixe+"_du", **options_date)
            au = d.date_input("Date de fin", key=prefixe+"_au", **options_date)
            recherche = b.text_input("Mot du titre", placeholder="Ex. Python, entretien…", key=prefixe+"_mot", max_chars=120, type="search", live="300ms")
            fuseau = c.selectbox("Fuseau horaire", ["Europe/Paris","UTC"], key=prefixe+"_zone")
            def effacer_recherche():
                st.session_state.recherche_version = version + 1
                st.session_state.pop("conversation_active", None)
            st.caption("La liste inclut les conversations créées ou actives entre ces dates, "
                       "premier et dernier jours compris. Vous pouvez laisser une date vide.")
            if du or au or recherche:
                st.button("Effacer la recherche", icon=":material/restart_alt:", key=prefixe+"_reset",on_click=effacer_recherche)
            if du and au and du > au:
                st.warning("La date de fin doit être égale ou postérieure à la date de début.")
                return
            resultats = retrouver_fils(conversations, du, au, recherche, fuseau)
            if not resultats:
                st.session_state.pop("conversation_active", None)
                st.info("Aucune conversation ne correspond. Élargissez la période ou retirez le mot du titre.")
                return
            recherche_id = sha256(str((prefixe,du,au,recherche,fuseau)).encode()).hexdigest()[:16]
            def libelle(i):
                if i is None:
                    return ""
                date, ligne = resultats[i]
                return f"{date_affichee(date or None, fuseau)}  ·  {ligne.titre[:105]}  ·  {unite(len(ligne.fil))}  ·  n° {i+1}"
            # Préserver le même fil si une nouvelle recherche le contient encore.
            fil_actif = st.session_state.get("conversation_active")
            position = next((i for i, (_, ligne) in enumerate(resultats)
                             if ligne.conversation_id == fil_actif), None)
            choix = st.selectbox(unite(len(resultats),"conversation")+" trouvée"+("s" if len(resultats)>1 else ""),
                                 range(len(resultats)), index=position, format_func=libelle,
                                 placeholder="Choisir une conversation à prévisualiser", key="fil_"+recherche_id)
        if choix is None:
            st.session_state.pop("conversation_active", None)
            return
        _, ligne = resultats[choix]
        st.session_state.conversation_active = ligne.conversation_id
        fil = ligne.fil
        ident = f"{recherche_id}_{choix}"
        with st.container(key="chart_apercu_fil", border=True):
            entete, action = st.columns([1.7,1],vertical_alignment="center")
            entete.html(f'<div class="chart-heading">{image_icone("conversations", CYAN)}'
                        f'<div style="overflow-wrap:anywhere;min-width:0">{escape(ligne.titre)}</div></div>')
            entete.caption(f"{unite(len(fil))} · {fuseau} · Fil entier, toutes dates confondues")
            st.caption("Le PDF personnel inclut les messages visibles et les réponses textuelles. Les pièces jointes sont exclues.")
            if sum(len(t) for _,_,t in fil) <= 2000000 and len(fil)<=6000:
                try:
                    document = pdf_conversation(ligne.titre,fil,fuseau)
                except (ValueError, OverflowError, UnicodeError):
                    action.warning("Ce fil dépasse la capacité du PDF. La prévisualisation reste disponible.")
                else:
                    horodate = next((d for _,d,_ in fil if d is not None), None)
                    date_nom = date_affichee(horodate,fuseau)[:10].replace("/","-") if horodate else "sans-date"
                    action.download_button("Télécharger en PDF", data=document, mime="application/pdf",
                        file_name=f"AI-Insight-{date_nom}-{choix+1}.pdf",type="primary",icon=":material/download:",
                        key="pdf_fil_"+ident, on_click="ignore", width="stretch")
            else:
                action.warning("Fil trop volumineux pour un seul PDF. La prévisualisation reste disponible.")
            page_fil = 1
            if len(fil)>20:
                nombre_pages = (len(fil)+19)//20
                page_fil = st.number_input(f"Page de l’aperçu sur {nombre_pages} · 20 messages par page",
                    min_value=1, max_value=nombre_pages, step=1, key="page_fil_"+ident)
            for role, instant, texte in fil[(page_fil-1)*20:page_fil*20]:
                accent = VIOLET if role == "user" else CYAN
                auteur_fil = "Vous" if role == "user" else "Assistant"
                st.html(f'<div style="border-left:3px solid {accent};background:#101B3070;padding:13px 16px;border-radius:6px 12px 12px 6px">'
                        f'<div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap">'
                        f'<b style="color:{accent}">{auteur_fil}</b><span style="font-size:12px;color:#AFBED8">{date_affichee(instant,fuseau)}</span></div>'
                        f'<div style="white-space:pre-wrap;overflow-wrap:anywhere;color:#EEF3FC;font-size:15px;margin-top:8px;line-height:1.55">{escape(texte)}</div></div>')


    if page == "Mes conversations":
        if "fil" not in df_conversations.columns:
            st.info("Pour inclure les réponses dans les PDF, réimportez votre export avec cette version.")
            return
        # Conserver les filtres des analyses pendant la consultation du fil.
        for nom in ("debut", "fin", "themes", "auteurs", "conversations"):
            cle = f"{nom}_{st.session_state.get('revision_filtres',0)}"
            if cle in st.session_state:
                st.session_state[cle] = st.session_state[cle]
        mes_conversations(df_conversations)
        return


    # 6. Filtres dynamiques

    date_min = df_messages["create_time"].min().date()
    date_max = df_messages["create_time"].max().date()
    categories_disponibles = sorted(df_messages["categorie"].unique())
    revision = st.session_state.get("revision_filtres", 0)
    cle_debut, cle_fin = f"debut_{revision}", f"fin_{revision}"


    def ajuster_dates(modifiee, autre):
        # Garder un intervalle valide, y compris si l’on change d’année.
        if st.session_state[cle_debut] > st.session_state[cle_fin]:
            st.session_state[autre] = st.session_state[modifiee]


    with st.sidebar:
        st.divider()
        st.html(f'<div class="sidebar-section">{image_icone("filtres", taille=19)} Filtres</div>')
        debut = st.date_input("Du", date_min, min_value=date_min, max_value=date_max,
                              format="DD/MM/YYYY", key=cle_debut, required=True,
                              on_change=ajuster_dates, args=(cle_debut, cle_fin))
        fin = st.date_input("Au", date_max, min_value=date_min, max_value=date_max,
                            format="DD/MM/YYYY", key=cle_fin, required=True,
                            on_change=ajuster_dates, args=(cle_fin, cle_debut))
        dans_periode = df_messages["date"].between(debut, fin)
        ids_periode = df_messages.loc[dans_periode, "conversation_id"].unique()
        fils_periode = df_conversations[df_conversations["conversation_id"].isin(ids_periode)]
        titres = fils_periode.set_index("conversation_id")["titre"].to_dict()
        cle_selection = f"conversations_{revision}"
        if cle_selection in st.session_state:
            actifs = [cid for cid in st.session_state[cle_selection] if cid in titres]
            if actifs != st.session_state[cle_selection]:
                st.session_state[cle_selection] = actifs
        selection = st.multiselect(
            "Conversations", list(titres), placeholder="Toutes les conversations",
            format_func=lambda cid: f"{titres[cid]} · {cid[-8:]}",
            key=cle_selection,
            help="Laissez vide pour tout analyser ou recherchez un ou plusieurs titres."
        )
        themes_selectionnes = st.multiselect("Thématiques", categories_disponibles,
                                            placeholder="Toutes les thématiques", key=f"themes_{revision}")
        auteur = st.selectbox("Auteurs", ["Tous", "Utilisateur", "Assistant"], key=f"auteurs_{revision}")
        st.button("Réinitialiser les filtres", icon=":material/restart_alt:", key="reset", on_click=reinitialiser_filtres,
                  width="stretch")
        zone_exports = st.sidebar.expander("Exporter les résultats", expanded=False)

    messages = df_messages[dans_periode]
    if selection:
        messages = messages[messages["conversation_id"].isin(selection)]
    if themes_selectionnes:
        messages = messages[messages["categorie"].isin(themes_selectionnes)]
    if auteur != "Tous":
        messages = messages[messages["role"] == {"Utilisateur": "user", "Assistant": "assistant"}[auteur]]
    conversations = df_conversations[df_conversations["conversation_id"].isin(messages["conversation_id"])]
    prompts = messages[messages["role"] == "user"]

    titre_section(page, debut, fin)

    # 7. Fonctions réutilisables de visualisation

    def afficher_graphique(fig, colonne, titre, cle, icone="barres"):
        if fig is not None:
            fig.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font=dict(family="Segoe UI, Arial", size=12, color="#c6d1e8"),
                height=303, margin=dict(l=12, r=13, t=8, b=24),
                legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color="#e9edff", size=12)),
                hoverlabel=dict(bgcolor="#202d48", font_color="#f8fafc"),
                separators=", "
            )
            fig.update_xaxes(showgrid=False, zeroline=False, automargin=True, linecolor="#52627d")
            fig.update_yaxes(gridcolor="#34445f", zeroline=False, automargin=True)
        with colonne.container(key=f"chart_{cle}", border=True):
            st.html(f'<div class="chart-heading">{image_icone(icone, VIOLET)}{titre}</div>')
            if fig is None:
                st.info("Aucune donnée pour ce graphique avec les filtres actuels.")
            else:
                st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False, "responsive": True})


    def graphique_barres(x, y, horizontal=False):
        fig = go.Figure(go.Bar(x=list(x), y=list(y), orientation="h" if horizontal else "v",
                               marker=dict(color=VIOLET, line=dict(width=0)), hovertemplate="%{y} : %{x}<extra></extra>" if horizontal else "%{x} : %{y}<extra></extra>"))
        if horizontal:
            fig.update_yaxes(autorange="reversed", showgrid=False)
            fig.update_xaxes(rangemode="tozero")
        else:
            fig.update_yaxes(rangemode="tozero")
        return fig


    def graphique_evolution(prompts):
        if prompts.empty:
            return None
        # Nombre de prompts par mois ; les mois sans activité apparaissent à zéro.
        activite = prompts.set_index("create_time").resample("MS").size()
        fig = go.Figure(go.Scatter(x=activite.index, y=activite.values, mode="lines+markers" if len(activite) == 1 else "lines",
                                  line=dict(color="#B18AFF", width=3), fill="tozeroy", fillcolor="rgba(139,92,246,0.28)",
                                  hovertemplate="%{x|%m/%Y} : %{y} prompts<extra></extra>"))
        fig.update_xaxes(tickformat="%m/%Y", nticks=6)
        fig.update_yaxes(rangemode="tozero", title="Prompts")
        return fig


    def graphique_repartition(messages):
        repartition = messages["role"].value_counts().reindex(["assistant", "user"], fill_value=0)
        if repartition.sum() == 0:
            return None
        total = int(repartition.sum())
        roles_fr = {"assistant": "Assistant", "user": "Utilisateur"}
        roles = [role for role in repartition.index if repartition[role] > 0]
        labels = [f"{roles_fr[role]} · {100*repartition[role]/total:.0f} %" for role in roles]
        colors = ["#8B5CF6" if role == "assistant" else "#22D3EE" for role in roles]
        fig = go.Figure(go.Pie(labels=labels, values=[int(repartition[role]) for role in roles], hole=.64,
                               marker=dict(colors=colors, line=dict(color="#1b2840", width=1)), sort=False,
                               textinfo="percent", textposition="inside", textfont=dict(color="white", size=13),
                               domain=dict(x=[0,.65], y=[.02,.98]), hovertemplate="%{label}<br>%{value} messages<extra></extra>"))
        fig.update_layout(legend=dict(x=.68, y=.50, yanchor="middle", xanchor="left"))
        fig.add_annotation(text=f"<b>{nombre_fr(total)}</b><br><span style='font-size:12px;color:#b9c9e2'>Messages</span>",
                           x=.325, y=.5, xref="paper", yref="paper", xanchor="center", yanchor="middle", showarrow=False,
                           font=dict(size=21, color="#f8fafc"))
        return fig


    # Proposition : commentaires statistiques générés en Python.
    def afficher_insights(prompts):
        if prompts.empty:
            return
        mois = prompts.groupby(prompts["create_time"].dt.strftime("%Y-%m")).size()
        heures = prompts["heure"].value_counts()
        jours = prompts["create_time"].dt.dayofweek.value_counts()
        noms_mois = ["janvier","février","mars","avril","mai","juin","juillet","août","septembre","octobre","novembre","décembre"]
        noms_jours = ["Lundi","Mardi","Mercredi","Jeudi","Vendredi","Samedi","Dimanche"]
        pic = mois.idxmax(); y,m = map(int,pic.split("-")); h = int(heures.idxmax()); j = int(jours.idxmax())
        total = len(prompts)
        donnees = [
            ("Pic mensuel", f"{noms_mois[m-1].capitalize()} {y}", f"<b>{nombre_fr(int(mois.max()))} prompts</b> sur ce mois, soit {100*mois.max()/total:.1f} % des prompts de la période.".replace(".", ",", 1), "pic", VIOLET),
            ("Horaire le plus actif", f"{h:02d} h – {(h+1)%24:02d} h UTC", f"<b>{nombre_fr(int(heures.max()))} prompts</b> envoyés dans cette tranche horaire, toutes dates confondues.", "horloge", BLEU),
            ("Jour le plus actif", noms_jours[j], f"<b>{nombre_fr(int(jours.max()))} prompts</b>, soit {100*jours.max()/total:.1f} % de l’activité utilisateur.".replace(".", ",", 1), "calendrier", CYAN),
        ]
        cartes = ''.join(f'<div class="insight-card" style="--accent:{couleur}"><div class="insight-top"><span class="insight-ico">{image_icone(icone,couleur,19)}</span>{titre}</div><div class="insight-number">{valeur}</div><div class="insight-copy">{commentaire}</div></div>' for titre,valeur,commentaire,icone,couleur in donnees)
        st.html(f'<div class="insights-header"><div class="insights-title">{image_icone("ampoule",VIOLET)}Insights automatiques</div><div class="insights-filter">Calculés selon les filtres actifs</div></div><div class="insight-grid">{cartes}</div><div class="insight-note">Les indicateurs mesurent le volume de prompts et non la durée réelle d’utilisation.</div>')

    # 8. Activité dans le temps, en UTC, pour les auteurs sélectionnés
    JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
    MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


    def synthese_temps(messages, debut, fin):
        # Le calendrier complet distingue les jours sans message des jours actifs.
        calendrier = pd.date_range(debut, fin, freq="D", tz="UTC")
        dates = messages["create_time"]
        quotidien = dates.dt.normalize().value_counts().reindex(calendrier, fill_value=0)
        grille = pd.crosstab(dates.dt.dayofweek, dates.dt.hour).reindex(
            index=range(7), columns=range(24), fill_value=0
        )
        actifs = quotidien > 0
        # Une journée sans message interrompt la série.
        serie = int(actifs.groupby((~actifs).cumsum()).sum().max())
        return quotidien, grille, serie


    def regrouper(quotidien, pas):
        if pas == "Jour":
            return quotidien
        # La semaine va du lundi au dimanche. Les bords restent dans la période choisie.
        freq = "W-MON" if pas == "Semaine" else "MS"
        return quotidien.resample(freq, label="left", closed="left").sum()


    def intervalle(date, pas, debut, fin):
        if pas == "Semaine":
            dernier = date + pd.Timedelta(days=6)
        elif pas == "Mois":
            dernier = date + pd.offsets.MonthEnd(0)
        else:
            dernier = date
        a, b = max(debut, date.date()), min(fin, dernier.date())
        return f"{a:%d/%m/%Y}" if a == b else f"{a:%d/%m/%Y} – {b:%d/%m/%Y}"


    def resume_creneau(grille):
        maxi = int(grille.to_numpy().max())
        jour, heure = grille.stack().idxmax()
        egalites = int((grille == maxi).sum().sum())
        if egalites > 1:
            return f"{egalites} créneaux à égalité avec {unite(maxi)} chacun."
        return (f"Le {JOURS[jour].lower()} de {heure} h à {heure+1} h UTC est le créneau "
                f"le plus actif avec {unite(maxi)} sur la période.")


    def tracer_analyse(fig, cle, hauteur):
        fig.update_layout(
            template="plotly_dark", height=hauteur, margin=dict(l=4, r=8, t=9, b=4),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Segoe UI, Arial", size=12, color="#C4D0E8"),
            hoverlabel=dict(bgcolor="#16233B", font_color="#FFFFFF", bordercolor="#6476A0"),
            separators=", ", showlegend=False
        )
        fig.update_xaxes(showgrid=False, zeroline=False, automargin=True, fixedrange=True)
        fig.update_yaxes(automargin=True, zeroline=False, gridcolor="#31405A", fixedrange=True)
        st.plotly_chart(fig, key=cle, width="stretch", theme=None,
                        config={"displayModeBar": False, "responsive": True})


    def afficher_cartes_analyse(stats):
        cartes = "".join(
            f'<div class="insight-card" style="--accent:{couleur}"><div class="insight-top">'
            f'<span class="insight-ico">{image_icone(icone,couleur,18)}</span>{label}</div>'
            f'<div class="insight-number">{valeur}</div><div class="insight-copy">{note}</div></div>'
            for label, valeur, note, icone, couleur in stats
        )
        st.html(f'<div class="tempo-stats">{cartes}</div>')


    def afficher_temps(messages, debut, fin, auteur):
        if messages.empty:
            st.info("Aucun message pour cette sélection. Élargissez la période ou réinitialisez les filtres.")
            return
        quotidien, grille, serie = synthese_temps(messages, debut, fin)
        total = len(messages)
        actifs = int((quotidien > 0).sum())
        moyenne = f"{total/actifs:.1f}".replace(".", ",")
        qui = {"Tous": "Utilisateur et assistant", "Assistant": "Assistant", "Utilisateur": "Utilisateur"}[auteur]
        stats = [
            ("Messages", nombre_fr(total), qui, "messages", VIOLET),
            ("Jours actifs", nombre_fr(actifs), f"Sur {unite(len(quotidien), 'jour')} sélectionné{'s' if len(quotidien)>1 else ''}", "calendrier", CYAN),
            ("Messages / jour actif", moyenne, "Jours sans message exclus", "moyenne", BLEU),
            ("Plus longue série", unite(serie, "jour"), "Activité sans interruption", "pic", "#5EE2BC")
        ]
        afficher_cartes_analyse(stats)

        with st.container(key="chart_tendance", border=True):
            titre, choix = st.columns([1.3,1], vertical_alignment="center")
            titre.html(f'<div class="chart-heading">{image_icone("pic", VIOLET)}Évolution des messages</div>')
            defaut = "Jour" if len(quotidien) <= 45 else ("Semaine" if len(quotidien) <= 550 else "Mois")
            cle_pas = f"pas_temps_{st.session_state.get('revision_temps', 0)}"
            pas = choix.segmented_control("Regrouper par", ["Jour", "Semaine", "Mois"],
                                         default=defaut, key=cle_pas, required=True, label_visibility="collapsed",
                                         width="stretch")
            if pas is None:
                st.session_state.revision_temps = st.session_state.get("revision_temps", 0) + 1
                st.rerun()
            volumes = regrouper(quotidien, pas)
            labels = [intervalle(d, pas, debut, fin) for d in volumes.index]
            ticks = [f"{MOIS[d.month-1]} {d.year}" if pas == "Mois" else
                     max(d.date(),debut).strftime("%d/%m/%y" if debut.year != fin.year else "%d/%m")
                     for d in volumes.index]
            marques = sorted({round(k*(len(volumes)-1)/6) for k in range(7)})
            fig = go.Figure(go.Scatter(
                x=list(range(len(volumes))), y=volumes.to_list(), text=labels,
                mode="lines+markers" if len(volumes)<=65 else "lines",
                line=dict(color="#B499FF", width=2.6), marker=dict(size=5, color="#C6A7FF"),
                fill="tozeroy", fillcolor="rgba(145,102,255,0.18)",
                hovertemplate="<b>%{text}</b><br>Messages · %{y:,d}<extra></extra>"
            ))
            pic = int(volumes.argmax())
            fig.add_scatter(x=[pic], y=[int(volumes.max())], mode="markers",
                            marker=dict(size=11, color=CYAN, line=dict(width=2, color="#19273F")),
                            hoverinfo="skip")
            fig.update_xaxes(tickvals=marques, ticktext=[ticks[i] for i in marques],
                             range=[-.25,len(volumes)-.75] if len(volumes)>1 else [-1,1])
            fig.update_yaxes(rangemode="tozero", tickformat=",d", nticks=5,
                             dtick=1 if volumes.max()<5 else None)
            fig.update_layout(hovermode="x")
            tracer_analyse(fig, "tendance", 225)
            nb_pics = int((volumes == volumes.max()).sum())
            precision = f" · {nb_pics} périodes à égalité" if nb_pics>1 else ""
            st.html(f'<div class="tempo-note"><b>Maximum</b> · {labels[pic]} · {unite(volumes.max())}{precision}</div>')

        with st.container(key="chart_creneaux", border=True):
            maximum = int(grille.to_numpy().max())
            palette = ["#26344F", "#474890", "#7658D9", "#A58BFF", "#64DFEE"]
            echelle = "".join(f'<i style="background:{c}"></i>' for c in palette)
            st.html(f'<div class="tempo-head"><div class="chart-heading">{image_icone("horloge",CYAN)}'
                    f'Activité par jour et par heure</div><div class="tempo-scale">0 {echelle} {unite(maximum)}</div></div>')
            carte = go.Figure(go.Heatmap(
                x=list(range(24)), y=[j[:3] for j in JOURS], z=grille.values.tolist(),
                colorscale=palette, zmin=0, zmax=maximum, showscale=False, xgap=3, ygap=3,
                customdata=[[f"{j} · {h:02d} h – {h+1:02d} h UTC" for h in range(24)] for j in JOURS],
                hovertemplate="<b>%{customdata}</b><br>Messages · %{z:,d}<extra></extra>"
            ))
            carte.update_xaxes(tickvals=list(range(0,24,3)), ticktext=[f"{h} h" for h in range(0,24,3)])
            carte.update_yaxes(autorange="reversed", showgrid=False)
            tracer_analyse(carte, "rythme", 222)
            st.html(f'<div class="tempo-note">{resume_creneau(grille)}</div>')

        # Conserver les deux répartitions marginales de la version initiale.
        gauche, droite = st.columns(2)
        for col, valeurs, noms, titre, cle, teinte in [
            (gauche, grille.sum(axis=0), [f"{h} h" for h in range(24)], "Messages par heure (UTC)", "heures", VIOLET),
            (droite, grille.sum(axis=1), [j[:3] for j in JOURS], "Messages par jour de semaine", "jours", BLEU)
        ]:
            fig = graphique_barres(noms, valeurs)
            fig.update_traces(marker_color=[CYAN if v==valeurs.max() else teinte for v in valeurs],
                              hovertemplate="%{x} · %{y:,d} messages<extra></extra>")
            fig.update_yaxes(title="Messages", dtick=1 if valeurs.max()<5 else None)
            fig.update_xaxes(type="category", tickmode="linear", dtick=3 if cle=="heures" else 1)
            afficher_graphique(fig, col, titre, cle)


    # Analyse thématique : réutiliser les catégories du notebook.
    COULEURS_THEMES = dict(zip([*categories, "Autres"], [
        "#A88BFA", "#35D3E5", "#609FF7", "#F5AB55",
        "#F2779E", "#51D6A3", "#DF8BFA", "#94A3B8"
    ]))


    def synthese_themes(messages):
        tableau = messages.groupby("categorie").agg(
            Conversations=("conversation_id", "nunique"),
            Messages=("role", "size"),
            Jours=("date", "nunique")
        )
        tableau["Moyenne"] = tableau["Messages"] / tableau["Conversations"]
        return tableau.sort_values("Conversations", ascending=False, kind="stable")


    def pourcentage(valeur, total):
        return f"{100 * valeur / total:.1f} %".replace(".", ",")


    def dominants(serie):
        noms = serie.index[serie == serie.max()]
        return noms[0] if len(noms) == 1 else f"{len(noms)} thèmes à égalité"


    def evolution_themes(messages, debut, fin, mesure):
        # Chaque conversation est affectée au premier message de la sélection.
        if mesure == "Conversations":
            dates = messages.groupby(["categorie", "conversation_id"])["create_time"].min().reset_index()
        else:
            dates = messages[["categorie", "create_time"]]
        duree = (fin - debut).days + 1
        freq, periode = ("D", "jour") if duree <= 45 else (("M", "mois") if duree <= 1096 else ("Y", "an"))
        calendrier = pd.period_range(debut, fin, freq=freq)
        index = dates["create_time"].dt.tz_localize(None).dt.to_period(freq)
        volumes = pd.crosstab(index, dates["categorie"]).reindex(calendrier, fill_value=0)
        if freq == "D":
            labels = [d.strftime("%d/%m") for d in calendrier]
        elif freq == "M":
            labels = [f"{MOIS[d.month-1]} {d.year}" for d in calendrier]
        else:
            labels = [str(d.year) for d in calendrier]
        return volumes, labels, periode


    def commentaire_theme(tableau):
        parts = tableau["Messages"]/tableau["Messages"].sum() - tableau["Conversations"]/tableau["Conversations"].sum()
        theme = parts.idxmax()
        if len(tableau) == 1:
            return "Un seul thème est présent dans cette sélection."
        if parts.max() < .0005:
            return "Les messages et les conversations se répartissent dans les mêmes proportions entre les thèmes."
        p_msg = pourcentage(tableau.at[theme,"Messages"], tableau["Messages"].sum())
        p_conv = pourcentage(tableau.at[theme,"Conversations"], tableau["Conversations"].sum())
        return f"« {theme} » représente {p_msg} des messages pour {p_conv} des conversations. Les échanges y comptent plus de messages que la moyenne."


    def afficher_themes(messages, debut, fin):
        if messages.empty:
            st.info("Aucun message pour cette sélection. Élargissez la période ou réinitialisez les filtres.")
            return
        tableau = synthese_themes(messages)
        conv, msg = tableau["Conversations"], tableau["Messages"]
        stats = [
            ("Thèmes présents", str(len(tableau)), unite(conv.sum(), "conversation"), "source", VIOLET),
            ("Top conversations", pourcentage(conv.max(), conv.sum()), dominants(conv), "conversations", CYAN),
            ("Top messages", pourcentage(msg.max(), msg.sum()), dominants(msg), "messages", BLEU),
            ("Messages / conversation", f"{len(messages)/conv.sum():.1f}".replace(".", ","), unite(len(messages)), "moyenne", "#5EE2BC")
        ]
        afficher_cartes_analyse(stats)
        with st.container(key="chart_theme_parts", border=True):
            titre, choix = st.columns([1.2, 1], vertical_alignment="center")
            titre.html(f'<div class="chart-heading">{image_icone("anneau", VIOLET)}Répartition par thème</div>')
            mesure = choix.segmented_control("Mesure des graphiques", ["Conversations", "Messages"],
                                            default="Conversations", required=True, key=f"mesure_theme_{revision}_{st.session_state.get('mode_theme',0)}",
                                            label_visibility="collapsed", width="stretch")
            if mesure is None:
                st.session_state.mode_theme = st.session_state.get("mode_theme", 0) + 1
                st.rerun()
            volumes = tableau[mesure].sort_values(ascending=False, kind="stable")
            total = int(volumes.sum())
            couleurs = [COULEURS_THEMES[t] for t in volumes.index]
            gauche, droite = st.columns([1, 1.65], vertical_alignment="center", gap="medium")
            with gauche:
                anneau = go.Figure(go.Pie(
                    labels=volumes.index.tolist(), values=volumes.tolist(), hole=.73,
                    textinfo="none", sort=False, direction="clockwise",
                    marker=dict(colors=couleurs, line=dict(color="#18263E", width=3)),
                    hovertemplate="<b>%{label}</b><br>%{value:,d} "+mesure.lower()+" · %{percent:.1%}<extra></extra>"
                ))
                anneau.add_annotation(x=.5, y=.5, xref="paper", yref="paper", showarrow=False,
                    text=f"<b>{nombre_fr(total)}</b><br><span style='font-size:13px;color:#BECBE4'>{mesure}</span>",
                    font=dict(size=29, color="#F6FAFF"))
                tracer_analyse(anneau, "anneau_themes", 242)
            with droite:
                lignes = []
                for (nom, val), couleur in zip(volumes.items(), couleurs):
                    lignes.append(f'<div class="th-ligne" style="--teinte:{couleur}">'
                        f'<div class="th-nom"><i></i>{nom}</div><b>{nombre_fr(int(val))}</b>'
                        f'<span>{pourcentage(val,total)}</span><div class="th-piste">'
                        f'<div style="width:{100*val/volumes.max():.4f}%"></div></div></div>')
                st.html('<div class="th-liste">' + ''.join(lignes) + '</div>')
            st.html(f'<div class="th-bilan">{image_icone("ampoule", CYAN, 18)}<div>{commentaire_theme(tableau)}</div></div>')

        evolution, noms, periode = evolution_themes(messages, debut, fin, mesure)
        with st.container(key="chart_theme_temps", border=True):
            st.html(f'<div class="chart-heading">{image_icone("barres", CYAN)}{mesure} par {periode} et par thème</div>')
            fig = go.Figure()
            for theme in volumes.index:
                fig.add_bar(name=theme, x=list(range(len(noms))), y=evolution[theme].tolist(),
                            marker_color=COULEURS_THEMES[theme], customdata=noms,
                            hovertemplate="<b>%{customdata}</b><br>"+theme+" · %{y:,d}<extra></extra>")
            idx = sorted({round(k*(len(noms)-1)/6) for k in range(7)})
            fig.update_xaxes(tickvals=idx, ticktext=[noms[i] for i in idx])
            fig.update_yaxes(rangemode="tozero", tickformat=",d", nticks=6,
                             dtick=1 if evolution.sum(axis=1).max()<5 else None)
            fig.update_layout(barmode="stack", bargap=.2 if len(noms)>2 else .65)
            tracer_analyse(fig, "evolution_themes", 235)
            legende = ''.join(f'<span><i style="background:{COULEURS_THEMES[t]}"></i>{t}</span>' for t in volumes.index)
            st.html(f'<div class="th-legende">{legende}</div>')
            if mesure == "Conversations":
                st.caption("Chaque conversation est comptée une fois, à la date de son premier message dans la sélection.")
        with st.container(key="chart_theme_detail", border=True):
            st.html(f'<div class="chart-heading">{image_icone("source", VIOLET)}Détail des échanges</div>')
            detail = tableau.loc[volumes.index].reset_index()
            detail.columns = ["Thème", "Conversations", "Messages", "Jours actifs", "Msg / conversation"]
            detail["Msg / conversation"] = detail["Msg / conversation"].map(lambda v: f"{v:.1f}".replace(".", ","))
            st.dataframe(detail, hide_index=True, width="stretch")
            st.caption("Le premier mot-clé trouvé dans le titre détermine le thème selon l’ordre des catégories. « Autres » regroupe les titres sans correspondance. Ce classement est approximatif.")


    # Analyse des prompts. Le texte des réponses n'entre jamais dans ces statistiques.
    def distribution_prompts(tailles):
        bornes = [0, 5, 10, 15, 25, 50, 100, float("inf")]
        noms = ["1–5", "6–10", "11–15", "16–25", "26–50", "51–100", "101+"]
        classes = pd.cut(tailles, bins=bornes, labels=noms)
        return classes.value_counts(sort=False)


    def mots_frequents(textes, mesure):
        from collections import Counter
        import unicodedata
        exclus = set(("les des une dans pour avec est que qui sur pas plus mon mes son ses vous nous moi toi "
                      "cette cela mais donc tout comme être the and for you with this that are from have not "
                      "can your par sont votre ces aux peut fait non elle lui ils elles leur leurs aussi autre "
                      "quel quelle quels quelles comment pourquoi quand entre chaque peux veut veux faire "
                      "sans sous chez dont ici tous deux très bien dans aussi alors faut autre ainsi car "
                      "how what why when where there please may could would should about into was has").split())
        compteur = Counter()
        for texte in textes:
            normalise = unicodedata.normalize("NFC", texte).casefold()
            termes = (m.group() for m in re.finditer(r"[^\W\d_]+", normalise))
            utiles = (mot for mot in termes if (3 <= len(mot) <= 45 or mot in {"ia","ai"}) and mot not in exclus)
            compteur.update(set(utiles) if mesure == "Prompts" else utiles)
        return sorted(compteur.items(), key=lambda paire: (-paire[1], paire[0]))[:15]


    def tendance_prompts(textuels, debut, fin):
        jours = (fin-debut).days + 1
        freq, periode = ("D", "jour") if jours <= 45 else (("M", "mois") if jours <= 1096 else ("Y", "an"))
        index = textuels["create_time"].dt.tz_localize(None).dt.to_period(freq)
        calendrier = pd.period_range(debut, fin, freq=freq)
        suivi = textuels.groupby(index)["nombre_mots"].agg(["mean", "median", "size"]).reindex(calendrier)
        if freq == "D":
            noms = [d.strftime("%d/%m") for d in calendrier]
        elif freq == "M":
            noms = [f"{MOIS[d.month-1]} {d.year}" for d in calendrier]
        else:
            noms = [str(d.year) for d in calendrier]
        return suivi, noms, periode


    def bilan_prompts(tailles):
        dix = int((tailles <= 10).sum())
        if len(tailles) == 1:
            return f"Le seul prompt textuel de la sélection contient {unite(tailles.iloc[0], 'mot')}."
        return (f"{pourcentage(dix, len(tailles))} des prompts comptent 10 mots ou moins. "
                f"Le plus long contient {unite(tailles.max(), 'mot')}.")


    def afficher_prompts(prompts, debut, fin, auteur):
        if auteur == "Assistant":
            st.info("Les prompts sont les messages de l’utilisateur. Choisissez « Utilisateur » ou « Tous » dans le filtre Auteurs.")
            return
        textes = prompts[prompts["nombre_mots"] > 0]
        tailles = textes["nombre_mots"]
        if textes.empty:
            st.info("Aucun prompt contenant des mots dans la sélection. Essayez une autre période ou un autre thème.")
            return
        moyenne = f"{tailles.mean():,.1f}".replace(",", " ").replace(".", ",")
        mediane = f"{tailles.median():,.1f}".replace(",", " ").replace(".", ",").removesuffix(",0")
        stats = [
            ("Prompts textuels", nombre_fr(len(tailles)), unite(textes["conversation_id"].nunique(),"conversation"), "conversations", VIOLET),
            ("Mots au total", nombre_fr(int(tailles.sum())), "Messages utilisateur", "messages", CYAN),
            ("Longueur moyenne", moyenne, "Mots par prompt", "moyenne", BLEU),
            ("Longueur médiane", mediane, "Mots par prompt", "barres", "#5EE2BC")
        ]
        afficher_cartes_analyse(stats)
        ignores = len(prompts)-len(textes)
        if ignores:
            st.caption(f"Messages utilisateur sans mot exploitable exclus du calcul · {nombre_fr(ignores)}")

        gauche, droite = st.columns(2, gap="medium")
        with gauche.container(key="chart_distribution_prompts", border=True):
            st.html(f'<div class="chart-heading">{image_icone("barres", VIOLET)}Longueur des prompts</div>')
            mode = st.segmented_control("Unité de la distribution", ["Nombre", "Pourcentage"],
                default="Nombre", label_visibility="collapsed", width="stretch", key=f"hist_{revision}", required=True)
            mode = mode or "Nombre"
            effectifs = distribution_prompts(tailles)
            valeurs = effectifs if mode == "Nombre" else 100 * effectifs / len(tailles)
            info = [f"{unite(n,'prompt')} · {pourcentage(n,len(tailles))}" for n in effectifs]
            legende = [nombre_fr(n) if mode=="Nombre" else pourcentage(n,len(tailles)) for n in effectifs]
            fig = go.Figure(go.Bar(x=effectifs.index.tolist(), y=valeurs.tolist(),
                marker_color=[CYAN if n==effectifs.max() else "#9F80F7" for n in effectifs],
                customdata=info, hovertemplate="<b>%{x} mots</b><br>%{customdata}<extra></extra>",
                text=[t if n else "" for n,t in zip(effectifs,legende)], textposition="outside",
                textfont=dict(size=11, color="#E5ECFA"), cliponaxis=False))
            fig.update_layout(bargap=.28)
            fig.update_xaxes(type="category", title="Mots par prompt", tickfont_size=11)
            fig.update_yaxes(range=[0, float(valeurs.max())*1.22], nticks=5, ticksuffix=" %" if mode!="Nombre" else "",
                             dtick=1 if mode=="Nombre" and valeurs.max()<5 else None)
            tracer_analyse(fig, "tailles_prompts", 342)
            st.html(f'<div class="th-bilan">{image_icone("ampoule",CYAN,18)}<div>{bilan_prompts(tailles)}</div></div>')

        with droite.container(key="chart_vocabulaire", border=True):
            st.html(f'<div class="chart-heading">{image_icone("filtres",CYAN)}Mots les plus fréquents</div>')
            visible = st.toggle("Afficher les mots de mon export", value=False,
                                                key=f"lexique_{revision}")
            if not visible:
                st.caption("Certains mots peuvent révéler des noms ou des sujets privés. Activez ce classement uniquement si vous souhaitez afficher ces mots à l’écran.")
            else:
                unite_mots = st.segmented_control("Compter les mots par", ["Occurrences", "Prompts"],
                    default="Occurrences", label_visibility="collapsed", width="stretch",
                    key=f"mots_{revision}", required=True)
                unite_mots = unite_mots or "Occurrences"
                top = mots_frequents(textes["texte"], unite_mots)
                if not top:
                    st.info("Aucun mot à classer après exclusion des mots courants.")
                else:
                    mots, nombres = zip(*top)
                    fig = go.Figure(go.Bar(y=list(range(len(top))), x=list(nombres), orientation="h",
                        marker_color=[CYAN]+["#7196F8"]*(len(top)-1), customdata=list(mots),
                        text=[nombre_fr(n) for n in nombres], textposition="outside",
                        textfont=dict(color="#EEF3FF",size=11), cliponaxis=False,
                        hovertemplate="<b>%{customdata}</b><br>"+unite_mots+" · %{x:,d}<extra></extra>"))
                    fig.update_layout(bargap=.32 if len(top)>=5 else .65)
                    fig.update_yaxes(tickvals=list(range(len(top))), autorange="reversed", showgrid=False,
                                    ticktext=[mot if len(mot)<=17 else mot[:16]+"…" for mot in mots])
                    fig.update_xaxes(range=[0,max(nombres)*1.28], showticklabels=False)
                    tracer_analyse(fig, "classement_mots", 342)
                    explication = ("Chaque répétition est comptée." if unite_mots=="Occurrences"
                                   else "Un mot est compté une seule fois par prompt.")
                    st.html(f'<div class="th-bilan">{image_icone("ampoule", CYAN,18)}<div>{explication} Jusqu’à 15 mots, hors mots courants.</div></div>')

        suivi, noms, periode = tendance_prompts(textes, debut, fin)
        with st.container(key="chart_courbe_prompts", border=True):
            st.html(f'<div class="tempo-head"><div class="chart-heading">{image_icone("pic", VIOLET)}'
                    f'Longueur par {periode}</div><div class="th-legende">'
                    f'<span><i style="background:{VIOLET}"></i>Moyenne</span>'
                    f'<span><i style="background:{CYAN}"></i>Médiane</span></div></div>')
            fig = go.Figure()
            for champ, label, teinte, trait in [("mean","Moyenne",VIOLET,"solid"),("median","Médiane",CYAN,"dash")]:
                fig.add_scatter(x=list(range(len(noms))), y=[float(v) if pd.notna(v) else None for v in suivi[champ]],
                    name=label, mode="lines+markers", connectgaps=False, marker=dict(size=6 if champ=="mean" else 4),
                    line=dict(color=teinte,width=2.5,dash=trait),
                    customdata=[[n,int(nb)] for n,nb in zip(noms,suivi["size"].fillna(0))],
                    hovertemplate="<b>%{customdata[0]}</b> · %{customdata[1]} prompts<br>"+label+" · %{y:.1f} mots<extra></extra>")
            idx = sorted({round(k*(len(noms)-1)/6) for k in range(7)})
            fig.update_xaxes(tickvals=idx,ticktext=[noms[i] for i in idx])
            fig.update_yaxes(title="Mots par prompt",rangemode="tozero",nticks=6)
            fig.update_layout(hovermode="x")
            tracer_analyse(fig, "longueur_temps", 223)
            if suivi["size"].isna().any():
                st.caption("Les interruptions correspondent aux périodes sans prompt textuel.")
        with st.container(key="chart_detail_prompts", border=True):
            st.html(f'<div class="chart-heading">{image_icone("source", VIOLET)}Longueur par thème</div>')
            detail = textes.groupby("categorie")["nombre_mots"].agg(["size","sum","mean","median","max"])
            detail = detail.sort_values("size", ascending=False, kind="stable").reset_index()
            detail.columns = ["Thème","Prompts","Mots","Moyenne","Médiane","Maximum"]
            st.dataframe(detail, hide_index=True, width="stretch", column_config={
                col:st.column_config.NumberColumn(format="%.1f") for col in ["Moyenne","Médiane"]})
            st.caption("Longueurs en mots. La longueur seule ne permet pas de juger la qualité d’une demande.")


    # 9. Navigation entre les quatre analyses

    if page == "Vue d’ensemble":
        afficher_indicateurs(conversations, messages, prompts)
        if messages.empty:
            st.warning("Aucun résultat. Modifiez ou réinitialisez les filtres.")
        else:
            g1, g2 = st.columns([1.08, 1], gap="medium")
            afficher_graphique(graphique_evolution(prompts), g1, "Évolution mensuelle", "evolution")
            afficher_graphique(graphique_repartition(messages), g2, "Répartition des messages", "repartition", "anneau")
            afficher_insights(prompts)

    elif page == "Analyse temporelle":
        afficher_temps(messages, debut, fin, auteur)

    elif page == "Analyse thématique":
        afficher_themes(messages, debut, fin)

    elif page == "Analyse des prompts":
        afficher_prompts(prompts, debut, fin, auteur)

    from hashlib import sha256
    cle_export = sha256(repr((revision, st.session_state.get("numero_import",0), debut, fin,
                              tuple(sorted(themes_selectionnes)), auteur)).encode()).hexdigest()[:16]
    with st.sidebar:
        st.divider()
        synthese = messages.groupby(["date", "categorie", "role"]).agg(
            conversations=("conversation_id", "nunique"), messages=("message_id", "size")
        ).reset_index()
        synthese["role"] = synthese["role"].replace({"user":"Utilisateur", "assistant":"Assistant"})
        synthese.columns = ["Date UTC", "Thématique", "Auteur", "Conversations distinctes", "Messages"]
        zone_exports.download_button("Export CSV", key="csv_"+cle_export, data=synthese.to_csv(index=False, sep=";").encode("utf-8-sig"),
            file_name="AI_Insight_export.csv", mime="text/csv", on_click="ignore", icon=":material/download:")

    # DEBUT RAPPORT PDF AI INSIGHT
    def generer_rapport_pdf(conversations, messages, prompts, debut, fin):
        """Génère un rapport PDF à partir de la sélection courante."""
        from io import BytesIO
        from textwrap import fill
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_pdf import PdfPages
        import matplotlib.dates as mdates
        import pandas as pd

        violet = "#7655DB"
        bleu = "#1FABC5"
        fonce = "#17233B"
        gris = "#475569"
        mois_fr = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
                   "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]

        def nb(n):
            return f"{n:,}".replace(",", " ")

        def decimal(n):
            return f"{n:.1f}".replace(".", ",")

        def page(titre, numero):
            fig = Figure(figsize=(8.27, 11.69), facecolor="white")
            bande = fig.add_axes([0, .88, 1, .12])
            bande.set_facecolor(fonce)
            bande.set_xticks([])
            bande.set_yticks([])
            for bord in bande.spines.values():
                bord.set_visible(False)
            bande.text(.07, .72, "AI Insight", fontsize=24,
                       color="white", weight="bold", va="center")
            bande.text(.07, .28, "Rapport d’analyse", fontsize=12,
                       color="#C4B5FD", va="center")
            fig.text(.07, .84, titre, fontsize=19, weight="bold", color=fonce)
            fig.text(.07, .81, f"Période sélectionnée : {debut:%d/%m/%Y} – {fin:%d/%m/%Y} · UTC",
                     fontsize=9, color=gris)
            fig.text(.07, .035, "AI Insight  •  Export importé", fontsize=8, color=gris)
            fig.text(.93, .035, f"{numero} / 4", ha="right", fontsize=8, color=gris)
            return fig

        def axe(fig, position, titre):
            ax = fig.add_axes(position)
            ax.set_title(titre, loc="left", fontsize=12, weight="bold", color=fonce, pad=10)
            ax.tick_params(labelsize=8, colors=gris)
            ax.spines[["top", "right"]].set_visible(False)
            ax.spines[["left", "bottom"]].set_color("#CBD5E1")
            ax.set_axisbelow(True)
            ax.grid(axis="y", color="#E2E8F0", linewidth=.7)
            return ax

        def sans_donnees(ax):
            ax.set_xticks([])
            ax.set_yticks([])
            ax.text(.5, .5, "Aucune donnée pour les filtres actifs.",
                    transform=ax.transAxes, ha="center", color=gris, fontsize=10)

        def note(fig, titre, texte, y=.22):
            fig.text(.07, y, titre, fontsize=12, color=violet, weight="bold", va="top")
            fig.text(.07, y-.028, fill(texte, width=97), fontsize=10,
                     color=fonce, va="top", linespacing=1.5)

        # Calcul des indicateurs de la sélection courante
        n_conv, n_msg, n_prompts = len(conversations), len(messages), len(prompts)
        part = 100 * n_prompts / n_msg if n_msg else 0
        moyenne = n_msg / n_conv if n_conv else 0
        dates = pd.to_datetime(prompts["create_time"], utc=True, errors="coerce").dropna()
        mensuel = dates.dt.strftime("%Y-%m").value_counts().sort_index()
        roles = messages["role"].value_counts().reindex(["user", "assistant"], fill_value=0)
        tailles = pd.to_numeric(prompts["nombre_mots"], errors="coerce").dropna()
        tailles = tailles[tailles > 0]

        memoire = BytesIO()
        with PdfPages(memoire, metadata={"Title": "AI Insight – Rapport d’analyse",
                                         "Author": "AI Insight"}) as pdf:

            # PAGE 1 : Synthèse générale
            fig = page("01  Synthèse générale", 1)
            for i, (titre, valeur) in enumerate([
                ("Conversations", nb(n_conv)), ("Messages", nb(n_msg)),
                ("Messages / conversation", decimal(moyenne)), ("Part utilisateur", decimal(part) + " %")
            ]):
                x = .07 + i * .225
                fig.text(x, .765, titre, fontsize=8.5, color=gris)
                fig.text(x, .724, valeur, fontsize=21, color=violet, weight="bold")
            ax = axe(fig, [.12, .43, .82, .22], "Évolution mensuelle des prompts")
            if mensuel.empty:
                sans_donnees(ax)
                pic = "Aucun prompt daté dans la sélection."
            else:
                index = pd.to_datetime(mensuel.index, format="%Y-%m")
                calendrier = pd.date_range(index.min(), index.max(), freq="MS")
                serie = pd.Series(mensuel.to_numpy(), index=index).reindex(calendrier, fill_value=0)
                ax.plot(serie.index, serie.values, color=violet, linewidth=2)
                ax.fill_between(serie.index, serie.values, color=violet, alpha=.19)
                ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=2, maxticks=6))
                ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%Y"))
                ax.set_ylabel("Prompts")
                ax.set_ylim(bottom=0)
                premier = mensuel.idxmax()
                an, mois = map(int, premier.split("-"))
                pic = (f"Votre pic mensuel correspond à {mois_fr[mois-1]} {an}, "
                       f"avec {nb(int(mensuel.max()))} prompts, soit "
                       f"{decimal(100 * mensuel.max() / len(dates))} % des prompts datés de la sélection.")
            ax = axe(fig, [.12, .22, .82, .135], "Répartition des messages par auteur")
            if roles.sum():
                ax.barh(["Utilisateur", "Assistant"], roles.values, color=[bleu, violet], height=.5)
                ax.set_xlabel("Nombre de messages", fontsize=9)
            else:
                sans_donnees(ax)
            note(fig, "Ce que révèlent vos données",
                 f"La sélection contient {nb(n_conv)} conversations et {nb(n_msg)} messages. "
                 f"{pic}", .155)
            pdf.savefig(fig)

            # PAGE 2 : mêmes messages, calendrier et créneaux que dans la vue temporelle.
            fig = page("02  Analyse temporelle", 2)
            if messages.empty:
                note(fig, "Aucune activité", "Aucun message ne correspond aux filtres choisis.", .74)
            else:
                from matplotlib.colors import LinearSegmentedColormap
                quotidien, grille, serie = synthese_temps(messages, debut, fin)
                actifs = int((quotidien > 0).sum())
                profils = {"user": "Utilisateur", "assistant": "Assistant"}
                source = " et ".join(profils[r] for r in profils if r in messages["role"].values)
                fig.text(.07, .778, f"Messages analysés · {source}", fontsize=10, color=fonce)
                for i, (titre, valeur) in enumerate([
                    ("Messages", nb(n_msg)), ("Jours actifs", nb(actifs)),
                    ("Msg / jour actif", decimal(n_msg/actifs)), ("Plus longue série", unite(serie, "jour"))
                ]):
                    x = .07 + i * .225
                    fig.text(x, .737, titre, fontsize=9, color=gris)
                    fig.text(x, .702, valeur, fontsize=17, weight="bold", color=violet)
                ax = axe(fig, [.12, .48, .82, .15], "Messages par jour et par heure (UTC)")
                couleurs = LinearSegmentedColormap.from_list("heures", ["#EDF1FC","#B2AFF4","#7952D8","#312173"])
                maximum = int(grille.to_numpy().max())
                ax.grid(False)
                ax.pcolormesh(grille.to_numpy(), cmap=couleurs, vmin=0, vmax=maximum,
                              edgecolors="white", linewidth=.65)
                ax.set_ylim(7, 0)
                ax.set_yticks([i+.5 for i in range(7)], [j[:3] for j in JOURS])
                ax.set_xticks([h+.5 for h in range(0,24,3)], [f"{h} h" for h in range(0,24,3)])
                ax.tick_params(length=0)
                ax.spines[:].set_visible(False)
                fig.text(.12, .438, f"Du plus clair au plus foncé · de 0 à {unite(maximum)} par créneau.", fontsize=9, color=gris)
                for x, titre, valeurs, noms, couleur in [
                    (.115, "Messages par heure", grille.sum(axis=0), [str(h) for h in range(24)], violet),
                    (.565, "Messages par jour", grille.sum(axis=1), [j[:3] for j in JOURS], bleu)
                ]:
                    ax = axe(fig, [x, .235, .37, .135], titre)
                    ax.bar(noms, valeurs.to_numpy(), color=couleur, width=.76)
                    if len(noms)>7:
                        ax.set_xticks(range(0,24,4))
                    ax.yaxis.get_major_locator().set_params(integer=True)
                pic = quotidien.idxmax()
                note(fig, "Rythme d’activité", resume_creneau(grille) +
                     f" Le maximum journalier atteint {unite(quotidien.max())} le {pic:%d/%m/%Y}. "
                     "Ces volumes ne mesurent pas la durée d’utilisation.", .17)
            pdf.savefig(fig)

            # PAGE 3 : tous les thèmes affichés, y compris « Autres ».
            fig = page("03  Analyse thématique", 3)
            if messages.empty:
                note(fig, "Aucune activité", "Aucun message ne correspond aux filtres choisis.", .74)
            else:
                bilan = synthese_themes(messages)
                fig.text(.07, .769, f"{unite(len(bilan), 'thème')}   •   {unite(n_conv, 'conversation')}   •   {unite(n_msg)}",
                         fontsize=11, weight="bold", color=violet)
                ax = axe(fig, [.37, .49, .55, .221], "Part des conversations et des messages")
                positions = list(range(len(bilan)))
                for serie, couleur, decalage in [("Conversations", violet, -.18), ("Messages", bleu, .18)]:
                    proportions = 100*bilan[serie]/bilan[serie].sum()
                    rects = ax.barh([i+decalage for i in positions], proportions, height=.32, color=couleur, label=serie)
                    ax.bar_label(rects, labels=[f"{v:.1f} %".replace(".", ",") for v in proportions],
                                 padding=3, fontsize=7, color=fonce)
                ax.grid(False)
                ax.set_yticks(positions, bilan.index, fontsize=8)
                ax.set_xlim(0, max(100*bilan["Conversations"].max()/n_conv,100*bilan["Messages"].max()/n_msg)*1.23)
                ax.set_ylim(len(bilan)-.5,-.5)
                ax.set_xticks([])
                ax.spines[:].set_visible(False)
                ax.legend(loc="upper center", bbox_to_anchor=(.43,-.02), ncol=2, fontsize=8, frameon=False)
                tableau_pdf = fig.add_axes([.065, .228, .87, .181])
                tableau_pdf.axis("off")
                lignes = [[nom, nb(int(ligne.Conversations)), nb(int(ligne.Messages)),
                           str(int(ligne.Jours)), decimal(ligne.Moyenne)] for nom, ligne in bilan.iterrows()]
                grille_pdf = tableau_pdf.table(cellText=lignes, colLabels=["Thème","Conversations","Messages","Jours actifs","Msg / conv."],
                             colWidths=[.39,.18,.14,.15,.14], bbox=[0,0,1,1], cellLoc="right", colLoc="right")
                grille_pdf.auto_set_font_size(False)
                grille_pdf.set_fontsize(8)
                for (i,j), cell in grille_pdf.get_celld().items():
                    cell.set_edgecolor("white")
                    cell.set_facecolor(fonce if i==0 else ("#EEF2FC" if i%2 else "#F7F9FD"))
                    cell.set_text_props(color="white" if i==0 else fonce, ha="left" if j==0 else "right")
                    cell.PAD = .045
                note(fig, "Lecture des résultats", commentaire_theme(bilan) +
                     " Le classement repose sur les mots-clés des titres. Les conversations sans correspondance sont classées dans « Autres ».", .19)
            pdf.savefig(fig)


            # PAGE 4 : les mots privés ne sont jamais repris dans le rapport.
            fig = page("04  Analyse des prompts", 4)
            if tailles.empty:
                note(fig, "Aucun prompt textuel", "La sélection ne contient aucun message utilisateur avec des mots exploitables. Vérifiez les filtres de période, de thème et d’auteur.", .74)
            else:
                for i, (titre, valeur) in enumerate([
                    ("Prompts textuels", nb(len(tailles))), ("Mots au total", nb(int(tailles.sum()))),
                    ("Moyenne en mots", decimal(tailles.mean())), ("Médiane en mots", decimal(tailles.median()))
                ]):
                    x = .07 + i * .225
                    fig.text(x, .765, titre, fontsize=8.5, color=gris)
                    fig.text(x, .726, valeur, fontsize=16, color=violet, weight="bold")
                ax = axe(fig, [.12, .493, .82, .17], "Nombre de prompts par tranche de longueur")
                effectifs = distribution_prompts(tailles)
                rects = ax.bar(effectifs.index.tolist(), effectifs.values,
                               color=[bleu if v==effectifs.max() else violet for v in effectifs])
                ax.bar_label(rects,labels=[nb(int(v)) if v else "" for v in effectifs], fontsize=8, padding=3)
                ax.set_xlabel("Mots par prompt", fontsize=9)
                ax.set_ylim(0, effectifs.max()*1.23)
                ax.yaxis.get_major_locator().set_params(integer=True)
                suivi, noms, periode = tendance_prompts(prompts[prompts["nombre_mots"]>0],debut,fin)
                ax = axe(fig, [.12, .235, .82, .145], f"Longueur par {periode} en mots")
                ax.plot(range(len(noms)),suivi["mean"],color=violet,label="Moyenne",marker="o",markersize=4,lw=2)
                ax.plot(range(len(noms)),suivi["median"],color=bleu,label="Médiane",ls="--",marker="o",markersize=2,lw=1.6)
                idx = sorted({round(k*(len(noms)-1)/5) for k in range(6)})
                ax.set_xticks(idx, [noms[i] for i in idx])
                ax.set_ylim(bottom=0, top=max(suivi["mean"].max(),suivi["median"].max())*1.15)
                ax.legend(loc="lower right",bbox_to_anchor=(1,1.01),ncol=2,fontsize=8,frameon=False)
                note(fig,"Lecture des résultats",bilan_prompts(tailles) +
                     " Seuls les messages utilisateur contenant des mots sont analysés. La longueur ne mesure pas la qualité. Les mots fréquents et les textes des prompts ne figurent pas dans ce rapport.", .177)
            pdf.savefig(fig)


        return memoire.getvalue()


    # À chaque changement, le lien correspond à la sélection affichée. La génération
    # elle-même s'exécute au téléchargement pour ne pas bloquer les autres interactions.
    @st.cache_resource
    def verrou_rapport():
        from threading import Lock
        return Lock()


    def preparer_telechargement(conversations, messages, debut, fin):
        verrou = verrou_rapport()
        # Seules les colonnes statistiques sont nécessaires au rapport.
        conv = conversations[["conversation_id", "categorie"]].copy()
        donnees = messages.drop(columns=["texte"]).copy()
        demandes = donnees[donnees["role"] == "user"]

        def produire():
            with verrou:
                return generer_rapport_pdf(conv, donnees, demandes, debut, fin)
        return produire


    zone_exports.download_button(
        "Télécharger le rapport PDF",
        data=preparer_telechargement(conversations, messages, debut, fin),
        file_name="AI_Insight_Rapport.pdf", mime="application/pdf",
        key="rapport_"+cle_export, on_click="ignore", icon=":material/picture_as_pdf:", width="stretch"
    )
    # FIN RAPPORT PDF AI INSIGHT

    st.sidebar.caption("Projet étudiant · Université de Strasbourg")


afficher_application()
