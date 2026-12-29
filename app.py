
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from tempfile import TemporaryDirectory
from src.import_openai import charger_conversations, copier_export
import base64

from pathlib import Path

st.set_page_config(
    page_title="AI Insight",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Classification thématique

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


# Détection des exports RGPD

def detecter_exports(dossier):

    exports = []

    for fichier in Path(dossier).rglob("conversations*.json"):

        if fichier.parent not in exports:
            exports.append(fichier.parent)

    return sorted(exports)


# Extraction du texte

def extraire_texte(contenu):

    if not isinstance(contenu, dict):
        return ""

    return " ".join(
        partie
        for partie in contenu.get("parts", [])
        if isinstance(partie, str)
    )


# Préparation des données

def preparer_donnees(conversations_importees):

    conversations = []
    messages = []

    for conv in conversations_importees:

        conversation_id = (
            conv.get("conversation_id") or conv.get("id")
        )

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

        for cle, node in (conv.get("mapping") or {}).items():

            message = node.get("message")

            if message is not None:

                role = message.get("author", {}).get("role")

                if role in ["user", "assistant"]:

                    messages.append({
                        "message_id": message.get("id") or cle,
                        "conversation_id": conversation_id,
                        "role": role,
                        "create_time": message.get("create_time"),
                        "texte": extraire_texte(message.get("content"))
                    })

    df_conv = pd.DataFrame(conversations)
    df_msg = pd.DataFrame(messages)

    if df_conv.empty or df_msg.empty:
        raise ValueError("Aucune donnée exploitable.")

    # Suppression des doublons par identifiant

    df_conv = df_conv.dropna(
        subset=["conversation_id"]
    )

    df_conv = df_conv.drop_duplicates(
        subset=["conversation_id"]
    )

    df_msg = df_msg.drop_duplicates(
        subset=["conversation_id", "message_id"]
    )

    df_conv["model"] = df_conv["model"].fillna(
        "Non renseigné"
    )

    df_conv["title"] = df_conv["title"].fillna(
        "Sans titre"
    )

    # Conversion des dates

    for colonne in ["create_time", "update_time"]:

        df_conv[colonne] = pd.to_datetime(
            df_conv[colonne],
            unit="s",
            utc=True,
            errors="coerce"
        )

    df_msg["create_time"] = pd.to_datetime(
        df_msg["create_time"],
        unit="s",
        utc=True,
        errors="coerce"
    )

    # Année, mois, date, jour et heure des messages en UTC

    df_msg["annee"] = df_msg["create_time"].dt.year
    df_msg["mois"] = df_msg["create_time"].dt.month
    df_msg["date"] = df_msg["create_time"].dt.date
    df_msg["jour"] = df_msg["create_time"].dt.day_name()
    df_msg["heure"] = df_msg["create_time"].dt.hour

    df_msg["nombre_caracteres"] = (
        df_msg["texte"].str.len()
    )

    df_msg["nombre_mots"] = (
        df_msg["texte"].str.split().str.len()
    )

    # Classification thématique

    df_conv["categorie"] = df_conv["title"].apply(
        classifier_theme
    )

    df_msg = df_msg.merge(
        df_conv[["conversation_id", "categorie"]],
        on="conversation_id",
        how="left"
    )

    df_msg["categorie"] = df_msg["categorie"].fillna(
        "Autres"
    )

    return df_conv, df_msg



VIOLET = "#A78BFA"
BLEU = "#60A5FA"
CYAN = "#22D3EE"
INDIGO = "#818CF8"

PALETTE = [
    "#A78BFA", "#22D3EE", "#60A5FA",
    "#818CF8", "#C084FC", "#34D399",
    "#F59E0B", "#64748B"
]

st.html('''
<style>

.stApp {
    background:
        radial-gradient(
            ellipse at 98% 0%,
            #312061 0%,
            transparent 32%
        ),
        radial-gradient(
            ellipse at 60% 100%,
            #17254b 0%,
            transparent 45%
        ),
        #10192c;
    color: #F1F5FF;
    font-family: "Segoe UI", Arial, sans-serif;
}

[data-testid="stHeader"] {
    background: transparent;
    height: 2.55rem;
}

[data-testid="stMainBlockContainer"] {
    max-width: 1650px;
    padding: 2.25rem 1.65rem 1.5rem;
}

[data-testid="stMainBlockContainer"] >
[data-testid="stVerticalBlock"] {
    gap: .85rem;
}

/* Menu latéral */

[data-testid="stSidebar"] {
    background: linear-gradient(
        160deg,
        #17223b,
        #101a2e 46%,
        #111c30
    );
    border-right: 1px solid #293852;
}

[data-testid="stSidebarContent"] {
    padding: 0 12px !important;
    gap: 5px !important;
}

[data-testid="stSidebarHeader"] {
    padding: .1rem .25rem;
    height: 36px !important;
    min-height: 36px !important;
    margin: 0 !important;
}

[data-testid="stSidebarUserContent"] {
    padding: .1rem .3rem .6rem !important;
    margin-top: 0 !important;
}

[data-testid="stSidebar"]
[data-testid="stVerticalBlock"] {
    gap: .48rem;
}

[data-testid="stSidebar"] hr {
    margin: .55rem 0;
    border-color: #35435c;
}

.sidebar-heading {
    font-size: 19px;
    font-weight: 720;
    letter-spacing: -.5px;
    color: #F4F6FF;
    margin-bottom: .45rem;
}

.sidebar-version {
    font-size: 11px;
    color: #AAB8D2;
    margin-bottom: .45rem;
}

.sidebar-section {
    display: flex;
    align-items: center;
    gap: 9px;
    font-weight: 650;
    font-size: 15px;
    color: #EDF1FF;
}

/* Boutons du menu */

[data-testid="stSidebar"]
[data-testid="stButton"] button {
    min-height: 41px;
    border-radius: 9px;
    color: #E7EDFF;
    border: 1px solid #34445F;
    background: #19263C;
    width: 100%;
}

[data-testid="stSidebar"]
[class*="st-key-nav_"] button {
    justify-content: flex-start;
    padding: .55rem .7rem;
    border-color: transparent;
    background: transparent;
}

[data-testid="stSidebar"]
[class*="st-key-nav_"] button > div {
    justify-content: flex-start;
    gap: .65rem;
}

[data-testid="stSidebar"]
[class*="st-key-nav_"] button p {
    font-size: 14px;
    font-weight: 600;
    color: inherit;
}

[data-testid="stSidebar"]
[class*="st-key-nav_"] button:hover {
    background: #22334E;
    border-color: #5168A0;
}

[data-testid="stSidebar"]
[class*="st-key-nav_"] button[kind="primary"],

[data-testid="stSidebar"]
[class*="st-key-nav_"]
[data-testid="stBaseButton-primary"] {

    background: linear-gradient(
        115deg,
        #8B5CF6,
        #6357EF 60%,
        #4F46E5
    );

    color: white;
    border: 1px solid #9A7CFF;
    box-shadow: 0 4px 14px #6951DB44;
}

/* Filtres */

[data-testid="stSidebar"]
[data-testid="stWidgetLabel"] p {
    font-size: 12.5px;
    color: #D5DEF0;
}

[data-testid="stSidebar"]
[data-baseweb="select"] > div,

[data-testid="stSidebar"]
[data-baseweb="input"] {

    background: #1B2941;
    border-color: #40516C;
    border-radius: 9px;
}

[data-testid="stSidebar"]
[data-baseweb="tag"] {
    background: #6356DE;
    color: white;
    border-radius: 6px;
}

/* Titre principal */

.hero {
    text-align: center;
    padding-bottom: 13px;
    border-bottom: 1px solid #36425B;
}

.hero-title {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 13px;
    font-size: clamp(34px, 4.1vw, 56px);
    font-weight: 780;
    letter-spacing: -2px;
    line-height: 1.15;
    color: #F8FAFF;
}

.hero-title img {
    width: clamp(41px, 4.2vw, 57px);
    height: auto;
    flex: none;
    filter: drop-shadow(0 3px 12px #7462FF5C);
}

.hero-title span {
    background: linear-gradient(
        95deg,
        #C084FC,
        #8B6AFF 55%,
        #38BDF8
    );
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
}

.hero-subtitle {
    font-size: clamp(9px, .85vw, 12px);
    letter-spacing: .25em;
    color: #AEBBD7;
    margin: 9px 0 11px;
    font-weight: 600;
}

.hero-line {
    height: 4px;
    width: 62px;
    background: linear-gradient(
        90deg, #9C64F9, #5E76FF
    );
    border-radius: 8px;
    margin: auto;
}

/* Titres des pages */

.section-head {
    display: flex;
    align-items: flex-start;
    gap: 12px;
}

.section-head::before {
    content: "";
    flex: 0 0 5px;
    height: 34px;
    background: linear-gradient(
        #C084FC, #7663EF
    );
    border-radius: 6px;
    margin-top: 3px;
}

.section-name {
    font-size: clamp(22px, 2.4vw, 32px);
    font-weight: 750;
    line-height: 1.15;
    letter-spacing: -.7px;
    color: #F7F8FF;
}

.section-period {
    font-size: 13px;
    color: #AD BBD4;
    margin-top: 5px;
    color: #ADBBD4;
}

/* Cartes KPI */

.kpi-grid {
    display: grid;
    grid-template-columns: repeat(
        4, minmax(0, 1fr)
    );
    gap: 14px;
}

.kpi-card {
    position: relative;
    overflow: hidden;
    min-width: 0;
    min-height: 110px;
    display: flex;
    align-items: center;
    gap: 12px;
    border: 1px solid #465774;
    border-radius: 15px;
    padding: 17px 13px 19px;

    background: linear-gradient(
        155deg,
        #1C2943,
        #17243B 65%,
        #20274C
    );

    box-shadow: 0 5px 16px #00000030;
}

.kpi-card::after {
    content: "";
    position: absolute;
    bottom: 0;
    left: 0;
    right: 0;
    height: 4px;
    background: var(--accent);
    box-shadow: 0 -6px 23px var(--accent);
}

.kpi-icon {
    flex: 0 0 44px;
    width: 44px;
    height: 44px;
    display: grid;
    place-items: center;
    border-radius: 12px;
    background: linear-gradient(
        145deg,
        var(--accent),
        var(--deep)
    );
    box-shadow: inset 0 1px 5px #FFFFFF38;
}

.kpi-text {
    min-width: 0;
}

.kpi-label {
    color: #D5DEF2;
    font-size: clamp(11px, 1vw, 14px);
    font-weight: 500;
    line-height: 1.25;
}

.kpi-value {
    color: #F7FAFF;
    font-size: clamp(23px, 2.4vw, 35px);
    font-weight: 750;
    letter-spacing: -.7px;
    margin-top: 5px;
    white-space: nowrap;
}

/* Cartes graphiques */

[class*="st-key-chart_"]
[data-testid="stVerticalBlockBorderWrapper"],

[class*="st-key-chart_"]
[data-testid="stVerticalBlockBorderWrapper"],

[data-testid="stVerticalBlock"]
[class*="st-key-chart_"],

[data-testid="stVerticalBlock"][class*="st-key-chart_"] {

    background: linear-gradient(
        150deg, #1B2840, #152136
    );

    border: 1px solid #40516B;
    border-radius: 16px;
    box-shadow: 0 6px 16px #00000026;
}

.chart-heading {
    display: flex;
    gap: 9px;
    align-items: center;
    font-size: clamp(15px, 1.55vw, 20px);
    font-weight: 720;
    color: #F1F4FF;
}

.chart-heading img {
    width: 24px;
    height: 24px;
}

@media (max-width: 1150px) {

    [data-testid="stMainBlockContainer"] {
        padding-left: 1rem;
        padding-right: 1rem;
    }

    .kpi-grid {
        gap: 9px;
    }

    .kpi-card {
        gap: 8px;
        padding: 13px 9px 16px;
    }

    .kpi-icon {
        width: 36px;
        height: 36px;
        flex-basis: 36px;
    }
}

@media (max-width: 900px) {

    .kpi-grid {
        grid-template-columns: repeat(
            2, minmax(0, 1fr)
        );
    }
}

@media (max-width: 450px) {

    .kpi-grid {
        grid-template-columns: 1fr;
    }
}

</style>
''')

# Création des icônes du tableau de bord

ICONES = {

    "conversations":
        '<path d="M20 11a7 7 0 0 1-7 7H7l-4 3v-6a7 7 0 0 1 4-13h6a7 7 0 0 1 7 7z"/>'
        '<path d="M7 8h9M7 12h6"/>',

    "messages":
        '<rect x="3" y="5" width="18" height="14" rx="3"/>'
        '<path d="m3 7 9 6 9-6"/>',

    "moyenne":
        '<path d="m3 17 6-7 5 4 7-9"/>'
        '<circle cx="3" cy="17" r="1.5"/>'
        '<circle cx="9" cy="10" r="1.5"/>'
        '<circle cx="14" cy="14" r="1.5"/>'
        '<circle cx="21" cy="5" r="1.5"/>',

    "utilisateur":
        '<circle cx="12" cy="7" r="4"/>'
        '<path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2z"/>',

    "barres":
        '<rect x="3" y="13" width="4" height="8" rx="1" fill="currentColor" stroke="none"/>'
        '<rect x="10" y="8" width="4" height="13" rx="1" fill="currentColor" stroke="none"/>'
        '<rect x="17" y="3" width="4" height="18" rx="1" fill="currentColor" stroke="none"/>',

    "anneau":
        '<circle cx="12" cy="12" r="8" stroke-width="4" stroke-dasharray="33 17"/>'
        '<path d="M12 2v10h10"/>',

    "source":
        '<ellipse cx="12" cy="5" rx="8" ry="3"/>'
        '<path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',

    "filtres":
        '<path d="M3 5h18M6 11h12M10 17h4"/>'
}


def image_icone(nom, couleur="#FFFFFF", taille=24):

    svg = f'''
    <svg xmlns="http://www.w3.org/2000/svg"
         viewBox="0 0 24 24"
         fill="none"
         color="{couleur}"
         stroke="{couleur}"
         stroke-width="1.7"
         stroke-linecap="round"
         stroke-linejoin="round">

        {ICONES[nom]}

    </svg>
    '''

    image = base64.b64encode(
        svg.encode()
    ).decode()

    return (
        f'<img src="data:image/svg+xml;base64,{image}" '
        f'width="{taille}" height="{taille}" alt="">'
    )


# En-tête principal

def afficher_entete():

    logo = '''
    <svg xmlns="http://www.w3.org/2000/svg"
         viewBox="0 0 56 56">

        <defs>
            <linearGradient id="g" x2="1" y2="1">
                <stop stop-color="#B18AFB"/>
                <stop offset="1" stop-color="#5145DB"/>
            </linearGradient>
        </defs>

        <rect width="56" height="56"
              rx="14" fill="url(#g)"/>

        <rect x="12" y="31" width="7"
              height="14" rx="2" fill="white"/>

        <rect x="24" y="21" width="7"
              height="24" rx="2" fill="white"/>

        <rect x="36" y="10" width="7"
              height="35" rx="2" fill="white"/>
    </svg>
    '''

    image = base64.b64encode(
        logo.encode()
    ).decode()

    st.html(f'''
        <div class="hero">

            <div class="hero-title">

                <img src="data:image/svg+xml;base64,{image}" alt="">

                <div>AI <span>Insight</span></div>

            </div>

            <div class="hero-subtitle">
                ANALYSES PERSONNELLES D’UTILISATION DE L’IA
            </div>

            <div class="hero-line"></div>

        </div>
    ''')


# Titre et période de chaque page

def titre_section(titre, debut, fin):

    st.html(f'''
        <div class="section-head">
            <div>
                <div class="section-name">
                    {titre}
                </div>
                <div class="section-period">
                    Analyse de votre activité ·
                    {debut:%d/%m/%Y} — {fin:%d/%m/%Y} · UTC
                </div>
            </div>
        </div>
    ''')


def nombre_fr(n):

    return f"{n:,}".replace(",", " ")


# Affichage des indicateurs principaux

def carte_kpi(titre, valeur, icone, couleur, profonde):

    return f'''
        <div class="kpi-card"
             style="--accent:{couleur};--deep:{profonde}">

            <div class="kpi-icon">
                {image_icone(icone, taille=26)}
            </div>

            <div class="kpi-text">

                <div class="kpi-label">
                    {titre}
                </div>

                <div class="kpi-value">
                    {valeur}
                </div>

            </div>

        </div>
    '''


def afficher_indicateurs(conversations, messages, prompts):

    moyenne = len(messages) / max(
        len(conversations), 1
    )

    part_utilisateur = 100 * len(prompts) / max(
        len(messages), 1
    )

    cartes = [

        carte_kpi(
            "Conversations",
            nombre_fr(len(conversations)),
            "conversations",
            VIOLET,
            "#6841A6"
        ),

        carte_kpi(
            "Messages",
            nombre_fr(len(messages)),
            "messages",
            BLEU,
            "#1F5A96"
        ),

        carte_kpi(
            "Msg / conversation",
            f"{moyenne:.1f}".replace(".", ","),
            "moyenne",
            CYAN,
            "#096B80"
        ),

        carte_kpi(
            "Part utilisateur",
            f"{part_utilisateur:.0f} %",
            "utilisateur",
            INDIGO,
            "#4840AA"
        )
    ]

    st.html(
        '<div class="kpi-grid">'
        + ''.join(cartes)
        + '</div>'
    )




import zipfile


# Configuration des pages

PAGES = {

    "Vue d’ensemble":
        ":material/dashboard:",

    "Analyse temporelle":
        ":material/schedule:",

    "Analyse thématique":
        ":material/sell:",

    "Analyse des prompts":
        ":material/chat_bubble_outline:"
}

if (
    "page" not in st.session_state
    or st.session_state.page not in PAGES
):

    st.session_state.page = "Vue d’ensemble"


# Création du menu latéral

with st.sidebar:

    st.html(
        '<div class="sidebar-heading">'
        'Espace analytique</div>'
        '<div class="sidebar-version">'
        'Version 1.0</div>'
    )

    for i, (nom, icone) in enumerate(PAGES.items()):

        if st.button(
            nom,
            icon=icone,
            key=f"nav_{i}",
            type=(
                "primary"
                if st.session_state.page == nom
                else "secondary"
            ),
            use_container_width=True
        ):

            st.session_state.page = nom

            st.rerun()

    st.divider()

page = st.session_state.page

afficher_entete()


# Réinitialisation des filtres

def reinitialiser_filtres():

    for cle in ["periode", "themes", "auteurs", "choix_conversations"]:

        st.session_state.pop(cle, None)


# Identification des exports

def nom_export(chemin):
    if chemin == "session":
        return "Dernier import (cette session)"

    if (
        chemin.name == "export_test"
        or chemin.name.startswith("test_export")
    ):

        return chemin.name.replace("_", " ").capitalize()

    morceaux = chemin.name.split("-")

    for i in range(len(morceaux) - 2):

        if (
            len(morceaux[i]) == 4
            and morceaux[i].isdigit()
        ):

            try:

                date_export = pd.Timestamp(
                    "-".join(morceaux[i:i+3])
                )

                return (
                    f"Export du {date_export:%d/%m/%Y}"
                    f" · {exports.index(chemin)+1}"
                )

            except ValueError:
                pass

    return f"Export RGPD {exports.index(chemin)+1}"


# Dossier de stockage des exports

dossier = Path(__file__).resolve().parent / "data"


# Importation directe des exports RGPD

with st.sidebar.expander("Importer un export OpenAI", expanded=True):
    fichiers_importes = st.file_uploader(
        "ZIP original ou fichiers JSON",
        type=["json", "zip"],
        accept_multiple_files=True,
        key=f"fichiers_{st.session_state.get('import_num', 0)}",
    )
    st.caption("2 Gio par fichier et 2 Gio de JSON au total. Toutes les conversations sont incluses par défaut.")
    if st.button("Importer", key="importer_export", disabled=not fichiers_importes):
        try:
            with st.spinner("Lecture des conversations..."), TemporaryDirectory() as tmp:
                nombre = copier_export(fichiers_importes, Path(tmp))
                donnees = preparer_donnees(charger_conversations(tmp))
        except (ValueError, OSError, RuntimeError, TypeError, AttributeError,
                zipfile.BadZipFile, EOFError, OverflowError) as erreur:
            st.error(f"Importation impossible : {erreur}")
        else:
            reinitialiser_filtres()
            st.session_state.import_actif = donnees
            st.session_state.import_num = st.session_state.get("import_num", 0) + 1
            st.session_state.export_rgpd = "session"
            st.session_state.bilan_import = (
                f"{nombre} fichier(s) JSON · {len(donnees[0])} conversations uniques"
            )
            st.rerun()
    if "bilan_import" in st.session_state:
        st.success(st.session_state.pop("bilan_import"))

exports = detecter_exports(dossier)
exports = sorted(

    exports,

    key=lambda x: (
        not x.name.startswith(("export_test", "test_export")),
        x.stat().st_mtime
    ),

    reverse=True
)


if "import_actif" in st.session_state:
    exports.insert(0, "session")

# Sélection de la source des données

with st.sidebar:

    st.html(
        f'<div class="sidebar-section">'
        f'{image_icone("source", taille=18)}'
        f' Mes données RGPD</div>'
    )

    if not exports:

        st.warning(
            "Importez un export RGPD "
            "ou ajoutez-le au dossier data/."
        )

        st.stop()

    export_selectionne = st.selectbox(

        "Export actif",

        exports,

        format_func=nom_export,

        key="export_rgpd",

        on_change=reinitialiser_filtres
    )

    st.button(

        "Actualiser les données",

        icon=":material/refresh:",

        key="actualiser",

        on_click=reinitialiser_filtres,

        use_container_width=True
    )


# Chargement de l’export sélectionné dans la session ou sur le disque

try:

    if export_selectionne == "session":
        df_conversations, df_messages = st.session_state.import_actif
    else:
        df_conversations, df_messages = preparer_donnees(
            charger_conversations(export_selectionne)
        )

except (
    ValueError,
    OSError,
    TypeError,
    AttributeError
) as erreur:

    st.error(
        f"Impossible de lire cet export : "
        f"{type(erreur).__name__}."
    )

    st.stop()


# Vérification des dates

df_messages = df_messages.dropna(
    subset=["create_time"]
)

if df_messages.empty:

    st.warning("Aucune date exploitable.")

    st.stop()


# Définition des filtres interactifs

date_min = df_messages["create_time"].min().date()

date_max = df_messages["create_time"].max().date()

categories_disponibles = sorted(
    df_messages["categorie"].unique()
)

with st.sidebar:

    st.divider()

    st.html(
        f'<div class="sidebar-section">'
        f'{image_icone("filtres", taille=19)}'
        f' Filtres</div>'
    )

    titres = df_conversations.set_index("conversation_id")["title"].to_dict()
    choix = st.multiselect(
        "Conversations",
        list(titres),
        format_func=lambda ident: f"{titres[ident]} · {str(ident)[-8:]}",
        placeholder="Toutes les conversations",
        key="choix_conversations",
        help="Laissez vide pour tout analyser ou recherchez des titres à sélectionner.",
    )

    periode = st.date_input(

        "Période",

        (date_min, date_max),

        min_value=date_min,

        max_value=date_max,

        format="DD/MM/YYYY",

        key="periode"
    )

    themes_selectionnes = st.multiselect(

        "Thématiques",

        categories_disponibles,

        placeholder="Toutes les thématiques",

        key="themes"
    )

    auteur = st.selectbox(

        "Auteurs",

        ["Tous", "Utilisateur", "Assistant"],

        key="auteurs"
    )

    st.button(

        "Réinitialiser les filtres",

        icon=":material/restart_alt:",

        key="reset",

        on_click=reinitialiser_filtres,

        use_container_width=True
    )

    st.caption(
        "Données analysées dans votre session Streamlit"
    )


# Vérification de la période sélectionnée

if (
    not isinstance(periode, (tuple, list))
    or len(periode) != 2
):

    st.info(
        "Sélectionnez une date de début et de fin."
    )

    st.stop()


# Application des filtres

debut, fin = periode

messages = df_messages[

    (df_messages["create_time"].dt.date >= debut)

    &

    (df_messages["create_time"].dt.date <= fin)

]


if choix:
    messages = messages[messages["conversation_id"].isin(choix)]

# Filtrage par thématique

if themes_selectionnes:

    messages = messages[

        messages["categorie"].isin(

            themes_selectionnes

        )

    ]


# Filtrage par auteur

if auteur != "Tous":

    roles = {

        "Utilisateur": "user",

        "Assistant": "assistant"
    }

    messages = messages[

        messages["role"] == roles[auteur]

    ]


# Conserver les conversations qui ont au moins un message après filtrage

conversations = df_conversations[

    df_conversations["conversation_id"].isin(

        messages["conversation_id"]

    )

]


# Sélection des prompts utilisateur

prompts = messages[

    messages["role"] == "user"

]

zone_exports = st.sidebar.expander("Exporter les résultats")


# Affichage du titre de la page

titre_section(page, debut, fin)




# Style commun des graphiques

def afficher_graphique(
    fig, colonne, titre, cle, icone="barres"
):

    if fig is not None:

        fig.update_layout(

            template="plotly_dark",

            paper_bgcolor="rgba(0,0,0,0)",

            plot_bgcolor="rgba(0,0,0,0)",

            font=dict(
                family="Segoe UI, Arial",
                size=12,
                color="#C6D1E8"
            ),

            height=303,

            margin=dict(
                l=12, r=13, t=8, b=24
            ),

            legend=dict(
                bgcolor="rgba(0,0,0,0)",
                font=dict(
                    color="#E9EDFF",
                    size=12
                )
            ),

            hoverlabel=dict(
                bgcolor="#202D48",
                font_color="#F8FAFC"
            ),

            separators=", "
        )

        fig.update_xaxes(
            showgrid=False,
            zeroline=False,
            automargin=True,
            linecolor="#52627D"
        )

        fig.update_yaxes(
            gridcolor="#34445F",
            zeroline=False,
            automargin=True
        )

    with colonne.container(
        key=f"chart_{cle}",
        border=True
    ):

        st.html(
            f'<div class="chart-heading">'
            f'{image_icone(icone, VIOLET)}'
            f'{titre}</div>'
        )

        if fig is None:

            st.info(
                "Aucune donnée pour les filtres actuels."
            )

        else:

            st.plotly_chart(
                fig,
                width="stretch",
                theme=None,
                config={
                    "displaylogo": False,
                    "responsive": True
                }
            )


# Création des graphiques à barres

def graphique_barres(x, y, horizontal=False):

    fig = go.Figure(

        go.Bar(
            x=list(x),
            y=list(y),

            orientation=(
                "h" if horizontal else "v"
            ),

            marker=dict(
                color=VIOLET,
                line=dict(width=0)
            )
        )
    )

    if horizontal:

        fig.update_yaxes(
            autorange="reversed",
            showgrid=False
        )

        fig.update_xaxes(
            rangemode="tozero"
        )

    else:

        fig.update_yaxes(
            rangemode="tozero"
        )

    return fig


# Évolution mensuelle

def graphique_evolution(prompts):

    if prompts.empty:
        return None

    activite = (
        prompts.set_index("create_time")
        .resample("MS")
        .size()
    )

    fig = go.Figure(

        go.Scatter(

            x=activite.index,

            y=activite.values,

            mode="lines",

            line=dict(
                color="#B18AFF",
                width=3
            ),

            fill="tozeroy",

            fillcolor="rgba(139,92,246,0.28)",

            hovertemplate=(
                "%{x|%m/%Y} : %{y} prompts"
                "<extra></extra>"
            )
        )
    )

    fig.update_xaxes(
        tickformat="%m/%Y",
        nticks=6
    )

    fig.update_yaxes(
        rangemode="tozero",
        title="Prompts"
    )

    return fig


# Répartition des messages

def graphique_repartition(messages):

    repartition = (
        messages["role"]
        .value_counts()
        .reindex(
            ["assistant", "user"],
            fill_value=0
        )
    )

    if repartition.sum() == 0:
        return None

    total = int(repartition.sum())

    roles_fr = {
        "assistant": "Assistant",
        "user": "Utilisateur"
    }

    roles = [
        role
        for role in repartition.index
        if repartition[role] > 0
    ]

    labels = [

        f"{roles_fr[role]} · "
        f"{100 * repartition[role] / total:.0f} %"

        for role in roles
    ]

    couleurs = [

        "#8B5CF6"
        if role == "assistant"
        else "#22D3EE"

        for role in roles
    ]

    fig = go.Figure(

        go.Pie(

            labels=labels,

            values=[
                int(repartition[role])
                for role in roles
            ],

            hole=.64,

            marker=dict(
                colors=couleurs,
                line=dict(
                    color="#1B2840",
                    width=1
                )
            ),

            sort=False,

            textinfo="percent",

            textposition="inside",

            textfont=dict(
                color="white",
                size=13
            ),

            domain=dict(
                x=[0, .65],
                y=[.02, .98]
            )
        )
    )

    fig.update_layout(

        legend=dict(
            x=.68,
            y=.50,
            yanchor="middle",
            xanchor="left"
        )
    )

    fig.add_annotation(

        text=(
            f"<b>{nombre_fr(total)}</b><br>"
            "<span style='font-size:12px'>"
            "Messages</span>"
        ),

        x=.325,
        y=.5,

        xref="paper",
        yref="paper",

        xanchor="center",
        yanchor="middle",

        showarrow=False,

        font=dict(
            size=21,
            color="#F8FAFC"
        )
    )

    return fig


# PAGE 1 : Vue d'ensemble


def afficher_insights(prompts):

    if prompts.empty:
        st.info("Aucun prompt à analyser pour cette sélection.")
        return

    # Calcul des statistiques
    mois = prompts["create_time"].dt.strftime("%Y-%m").value_counts()
    heures = prompts["create_time"].dt.hour.value_counts()
    jours = prompts["create_time"].dt.dayofweek.value_counts()

    noms_mois = [
        "Janvier", "Février", "Mars", "Avril",
        "Mai", "Juin", "Juillet", "Août",
        "Septembre", "Octobre", "Novembre", "Décembre"
    ]

    noms_jours = [
        "Lundi", "Mardi", "Mercredi", "Jeudi",
        "Vendredi", "Samedi", "Dimanche"
    ]

    annee, numero_mois = map(int, mois.idxmax().split("-"))
    heure = int(heures.idxmax())
    jour = int(jours.idxmax())

    proportion = 100 * mois.max() / len(prompts)

    ICONES.update({
        "horloge": '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
        "calendrier": '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>'
    })

    insights = [
        (
            "Pic mensuel",
            f"{noms_mois[numero_mois - 1]} {annee}",
            f"{nombre_fr(mois.max())} prompts, soit {proportion:.1f} % des prompts de la période.",
            "moyenne",
            "#A78BFA"
        ),
        (
            "Horaire le plus actif",
            f"{heure:02d} h – {(heure + 1) % 24:02d} h UTC",
            f"{nombre_fr(heures.max())} prompts envoyés durant cette tranche horaire.",
            "horloge",
            "#60A5FA"
        ),
        (
            "Jour le plus actif",
            noms_jours[jour],
            f"{nombre_fr(jours.max())} prompts envoyés ce jour de la semaine.",
            "calendrier",
            "#22D3EE"
        )
    ]

    st.subheader("Insights automatiques")
    colonnes = st.columns(3)

    for colonne, insight in zip(colonnes, insights):

        titre, valeur, commentaire, icone, couleur = insight

        with colonne:

            st.html(f"""
                <div style="
                    background:linear-gradient(145deg,#1B2840,#17223A);
                    border:1px solid #40516B;
                    border-radius:14px;
                    padding:18px;
                    min-height:150px;">

                    <div style="display:flex;align-items:center;
                                gap:10px;color:{couleur};">
                        {image_icone(icone, couleur, 22)}
                        <b>{titre}</b>
                    </div>

                    <div style="font-size:23px;font-weight:700;
                                margin-top:12px;color:#F1F5FF;">
                        {valeur}
                    </div>

                    <div style="font-size:13px;color:#AAB8D2;
                                margin-top:8px;">
                        {commentaire}
                    </div>
                </div>
            """)

    st.caption(
        "Indicateurs calculés selon les filtres actifs. "
        "Ils mesurent le volume de prompts et non la durée d'utilisation."
    )


if page == "Vue d’ensemble":

    afficher_indicateurs(
        conversations,
        messages,
        prompts
    )

    if messages.empty:

        st.warning(
            "Aucun résultat. Modifiez les filtres."
        )

    else:

        g1, g2 = st.columns(
            [1.08, 1],
            gap="medium"
        )

        afficher_graphique(
            graphique_evolution(prompts),
            g1,
            "Évolution mensuelle",
            "evolution"
        )

        afficher_graphique(
            graphique_repartition(messages),
            g2,
            "Répartition des messages",
            "repartition",
            "anneau"
        )
    afficher_insights(prompts)


# PAGE 2 : Analyse temporelle

elif page == "Analyse temporelle":

    g1, g2 = st.columns(2)

    heures = (

        prompts["heure"]
        .value_counts()
        .reindex(range(24), fill_value=0)
    )

    jours = (

        prompts["create_time"]
        .dt.dayofweek
        .value_counts()
        .reindex(range(7), fill_value=0)
    )

    noms_jours = [
        "Lun", "Mar", "Mer", "Jeu",
        "Ven", "Sam", "Dim"
    ]

    f1 = graphique_barres(
        heures.index,
        heures.values
    ) if not prompts.empty else None

    if f1 is not None:

        f1.update_xaxes(
            title="Heure (UTC)",
            dtick=3
        )

        f1.update_yaxes(
            title="Prompts"
        )

    f2 = graphique_barres(
        noms_jours,
        jours.values
    ) if not prompts.empty else None

    if f2 is not None:

        f2.update_yaxes(
            title="Prompts"
        )

    afficher_graphique(
        f1, g1,
        "Activité horaire",
        "heures"
    )

    afficher_graphique(
        f2, g2,
        "Activité par jour de la semaine",
        "jours"
    )


# PAGE 3 : Analyse thématique

elif page == "Analyse thématique":

    g1, g2 = st.columns(2)

    themes = (
        conversations["categorie"]
        .value_counts()
    )

    f1 = graphique_barres(
        themes.values,
        themes.index,
        horizontal=True
    ) if not themes.empty else None


    themes_msg = (
        messages["categorie"]
        .value_counts()
    )

    f2 = None

    if not themes_msg.empty:

        f2 = go.Figure(

            go.Pie(

                labels=themes_msg.index,

                values=themes_msg.values,

                hole=.62,

                marker=dict(
                    colors=PALETTE
                ),

                textinfo="percent",

                textposition="inside"
            )
        )

        f2.update_layout(

            showlegend=True,

            legend=dict(
                orientation="h",
                x=0,
                y=-.03,
                yanchor="top"
            )
        )

    afficher_graphique(
        f1, g1,
        "Thèmes des conversations",
        "themes"
    )

    afficher_graphique(
        f2, g2,
        "Messages par thématique",
        "thematiques",
        "anneau"
    )


# PAGE 4 : Analyse des prompts

elif page == "Analyse des prompts":

    g1, g2 = st.columns(2)

    avec_texte = prompts[
        prompts["nombre_mots"] > 0
    ]

    f1 = None

    if not avec_texte.empty:

        f1 = go.Figure(

            go.Histogram(
                x=avec_texte["nombre_mots"],
                nbinsx=50,
                marker_color=VIOLET
            )
        )

        f1.update_xaxes(
            title="Nombre de mots"
        )

        f1.update_yaxes(
            title="Prompts"
        )


    mots_exclus = [

        "les", "des", "une", "dans", "pour",
        "avec", "est", "que", "qui", "sur",
        "pas", "plus", "mon", "mes", "son",
        "ses", "vous", "nous", "moi", "toi",
        "cette", "cela", "mais", "donc",
        "tout", "comme", "être", "the",
        "and", "for", "you", "with", "this",
        "that", "are", "from", "have", "not",
        "can", "your", "par", "sont", "votre",
        "ces", "aux", "peut", "fait", "non"
    ]

    frequences = {}

    for texte in prompts["texte"].fillna(""):

        for mot in str(texte).lower().split():

            mot = mot.strip(".,!?;:()[]")

            if (

                len(mot) > 2

                and mot.isalpha()

                and mot not in mots_exclus

            ):

                frequences[mot] = (
                    frequences.get(mot, 0) + 1
                )

    df_mots = pd.DataFrame(

        list(frequences.items()),

        columns=["mot", "frequence"]
    )

    df_mots = df_mots.sort_values(
        "frequence",
        ascending=False
    ).head(15)

    f2 = graphique_barres(
        df_mots["frequence"],
        df_mots["mot"],
        horizontal=True
    ) if not df_mots.empty else None

    afficher_graphique(
        f1, g1,
        "Longueur des prompts",
        "longueur"
    )

    afficher_graphique(
        f2, g2,
        "Les 15 mots les plus utilisés",
        "mots"
    )




# Préparation des résultats à télécharger

resultats = []

indicateurs = {
    "Conversations": len(conversations),
    "Messages": len(messages),
    "Messages utilisateur": len(prompts),
    "Messages assistant": len(
        messages[messages["role"] == "assistant"]
    ),
    "Messages par conversation": round(
        len(messages) / max(len(conversations), 1), 2
    ),
    "Part utilisateur (%)": round(
        100 * len(prompts) / max(len(messages), 1), 2
    )
}


def ajouter_resultats(analyse, valeurs):

    for modalite, valeur in valeurs.items():

        resultats.append({
            "Analyse": analyse,
            "Modalité": modalite,
            "Valeur": valeur
        })


# Indicateurs principaux

ajouter_resultats(
    "Indicateurs généraux",
    indicateurs
)

# Analyse temporelle

ajouter_resultats(
    "Activité mensuelle",
    prompts.groupby(
        prompts["create_time"].dt.strftime("%Y-%m")
    ).size()
)

ajouter_resultats(
    "Activité horaire UTC",
    prompts["heure"].value_counts().sort_index()
)

ajouter_resultats(
    "Activité hebdomadaire",
    prompts["jour"].value_counts()
)

# Analyse thématique

ajouter_resultats(
    "Conversations par thématique",
    conversations["categorie"].value_counts()
)

ajouter_resultats(
    "Messages par thématique",
    messages["categorie"].value_counts()
)

# Analyse de la longueur des prompts

prompts_textuels = prompts[
    prompts["nombre_mots"] > 0
]

if not prompts_textuels.empty:

    ajouter_resultats(
        "Longueur des prompts",
        prompts_textuels["nombre_mots"]
        .describe()
        .round(2)
    )

# Conversion des résultats en CSV

df_resultats = pd.DataFrame(resultats)

csv = df_resultats.to_csv(
    index=False,
    sep=";",
    decimal=","
).encode("utf-8-sig")

# Bouton de téléchargement

with st.sidebar:

    st.divider()

    zone_exports.download_button("Export CSV",
        data=csv,
        file_name="AI_Insight_resultats.csv",
        mime="text/csv",
        icon=":material/download:",
        use_container_width=True,
        disabled=messages.empty
    )

# DEBUT RAPPORT PDF AI INSIGHT

def generer_rapport_pdf(conversations, messages, prompts, debut, fin):

    from io import BytesIO
    from textwrap import fill
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_pdf import PdfPages
    import matplotlib.dates as mdates
    import pandas as pd

    violet = "#7655DB"
    bleu = "#1FABC5"
    fonce = "#17233B"

    jours_fr = [
        "Lundi", "Mardi", "Mercredi", "Jeudi",
        "Vendredi", "Samedi", "Dimanche"
    ]

    dates = pd.to_datetime(
        prompts["create_time"],
        utc=True,
        errors="coerce"
    ).dropna()

    memoire = BytesIO()

    # Fonction de mise en page

    def page(titre, numero, n=2, gauche=.13):

        fig = Figure(figsize=(8.27, 11.69))

        axs = fig.subplots(
            n, 1, squeeze=False
        ).ravel()

        fig.subplots_adjust(
            left=gauche,
            right=.94,
            top=.75,
            bottom=.26,
            hspace=.55
        )

        fig.text(
            .07, .95, "AI Insight",
            fontsize=25,
            color=violet,
            weight="bold"
        )

        fig.text(
            .07, .905, titre,
            fontsize=19,
            color=fonce,
            weight="bold"
        )

        fig.text(
            .07, .87,
            f"Période : {debut:%d/%m/%Y} – {fin:%d/%m/%Y} · UTC",
            fontsize=10
        )

        fig.text(
            .07, .025,
            "AI Insight · Données agrégées · Traitement local",
            fontsize=8
        )

        fig.text(
            .93, .025, f"{numero} / 4",
            ha="right", fontsize=8
        )

        for ax in axs:

            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(labelsize=8)
            ax.set_axisbelow(True)
            ax.grid(axis="y", alpha=.2)

        return fig, axs

    # Gestion des sélections vides

    def vide(ax):

        ax.set_xticks([])
        ax.set_yticks([])

        ax.text(
            .5, .5,
            "Aucune donnée pour cette sélection",
            transform=ax.transAxes,
            ha="center",
            color="#64748B"
        )

    # Génération des commentaires

    def commentaire(fig, texte, recommandation):

        fig.text(
            .07, .215, "Interprétation",
            fontsize=12,
            color=violet,
            weight="bold"
        )

        fig.text(
            .07, .19, fill(texte, 95),
            fontsize=10,
            va="top",
            linespacing=1.4
        )

        fig.text(
            .07, .105, "Recommandation",
            fontsize=12,
            color=violet,
            weight="bold"
        )

        fig.text(
            .07, .08, fill(recommandation, 95),
            fontsize=10,
            va="top",
            linespacing=1.4
        )

    with PdfPages(memoire) as pdf:

        # PAGE 1 — Synthèse générale

        fig, ax = page("Synthèse générale", 1)

        fig.text(
            .07, .82,
            f"{len(conversations)} conversations | "
            f"{len(messages)} messages | "
            f"{len(prompts)} prompts",
            fontsize=12,
            color=fonce,
            weight="bold"
        )

        ax[0].set_title(
            "Évolution mensuelle des prompts",
            loc="left"
        )

        if dates.empty:

            vide(ax[0])
            texte = "Aucun prompt daté dans la période sélectionnée."

        else:

            mois = dates.value_counts().sort_index()
            mois = mois.resample("MS").sum()

            ax[0].plot(
                mois.index, mois.values,
                color=violet,
                marker="o",
                markersize=3
            )

            ax[0].fill_between(
                mois.index, mois.values,
                alpha=.2, color=violet
            )

            ax[0].xaxis.set_major_locator(
                mdates.AutoDateLocator(maxticks=6)
            )

            ax[0].xaxis.set_major_formatter(
                mdates.DateFormatter("%m/%Y")
            )

            texte = (
                f"Votre pic mensuel se situe en "
                f"{mois.idxmax():%m/%Y}, avec "
                f"{mois.max()} prompts, soit "
                f"{100 * mois.max() / len(dates):.1f} % "
                "des prompts datés."
            )

        roles = messages["role"].value_counts().reindex(
            ["user", "assistant"],
            fill_value=0
        )

        ax[1].set_title(
            "Répartition des messages",
            loc="left"
        )

        if roles.sum():

            ax[1].bar(
                ["Utilisateur", "Assistant"],
                roles.values,
                color=[bleu, violet]
            )

        else:

            vide(ax[1])

        commentaire(
            fig,
            texte,
            "Comparez vos résultats sur des périodes de même durée."
        )

        pdf.savefig(fig)

        # PAGE 2 — Analyse temporelle

        fig, ax = page("Analyse temporelle", 2)

        ax[0].set_title("Activité horaire (UTC)", loc="left")

        ax[1].set_title(
            "Activité par jour de la semaine",
            loc="left"
        )

        if dates.empty:

            vide(ax[0])
            vide(ax[1])

            texte = "Aucun prompt daté à analyser."

        else:

            heures = dates.dt.hour.value_counts().reindex(
                range(24), fill_value=0
            )

            jours = dates.dt.dayofweek.value_counts().reindex(
                range(7), fill_value=0
            )

            ax[0].bar(
                heures.index,
                heures.values,
                color=violet
            )

            ax[0].set_xticks(range(0, 24, 3))

            ax[1].bar(
                ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"],
                jours.values,
                color=bleu
            )

            h = int(heures.idxmax())

            texte = (
                f"Votre horaire le plus actif est "
                f"{h:02d} h – {(h + 1) % 24:02d} h UTC "
                f"avec {heures.max()} prompts. "
                f"Le {jours_fr[int(jours.idxmax())].lower()} "
                f"concentre {jours.max()} prompts. "
                f"Vous envoyez en moyenne "
                f"{len(dates) / dates.dt.date.nunique():.1f} "
                "prompts par jour actif."
            )

        commentaire(
            fig,
            texte,
            "Tenez compte du fuseau UTC. Ces résultats mesurent "
            "le volume de messages et non le temps réellement passé."
        )

        pdf.savefig(fig)

        # PAGE 3 — Analyse thématique

        fig, ax = page(
            "Analyse thématique",
            3,
            gauche=.35
        )

        themes = conversations["categorie"].value_counts()
        themes_msg = messages["categorie"].value_counts()

        for a, serie, titre, couleur in [

            (ax[0], themes, "Conversations par thème", violet),

            (ax[1], themes_msg, "Messages par thème", bleu)

        ]:

            a.set_title(titre, loc="left")

            if serie.empty:

                vide(a)

            else:

                valeurs = serie.head(7).sort_values()

                a.barh(
                    valeurs.index,
                    valeurs.values,
                    color=couleur
                )

        if themes.empty:

            texte = "Aucune conversation disponible."

        else:

            texte = (
                f"Votre catégorie dominante est "
                f"« {themes.idxmax()} », avec "
                f"{themes.max()} conversations, soit "
                f"{100 * themes.max() / themes.sum():.1f} %. "
                "Le classement repose sur des mots-clés."
            )

        recommandation = (
            "Affinez la classification si la catégorie Autres "
            "est importante. Comparez les thèmes pour observer "
            "l'évolution de vos usages."
        )

        commentaire(fig, texte, recommandation)

        pdf.savefig(fig)

        # PAGE 4 — Analyse des prompts

        fig, ax = page("Analyse des prompts", 4, n=1)

        ax[0].set_title(
            "Longueur des prompts textuels",
            loc="left"
        )

        mots = pd.to_numeric(
            prompts["nombre_mots"],
            errors="coerce"
        ).dropna()

        mots = mots[mots > 0]

        if mots.empty:

            vide(ax[0])

            texte = "Aucun prompt textuel exploitable."

        else:

            classes = pd.cut(
                mots,
                [0, 10, 25, 50, 100, 250, float("inf")],
                labels=[
                    "1–10", "11–25", "26–50",
                    "51–100", "101–250", "251+"
                ]
            )

            effectifs = classes.value_counts(sort=False)

            ax[0].bar(
                effectifs.index.astype(str),
                effectifs.values,
                color=violet
            )

            texte = (
                f"Vos prompts textuels contiennent en moyenne "
                f"{mots.mean():.1f} mots, avec une médiane "
                f"de {mots.median():.1f} mots. "
                "La longueur seule ne permet pas de mesurer "
                "la qualité d'une demande."
            )

        commentaire(
            fig,
            texte,
            "Pour une demande complexe, précisez le contexte, "
            "l'objectif et le résultat attendu. Les textes privés "
            "ne sont pas reproduits dans ce rapport."
        )

        pdf.savefig(fig)

    return memoire.getvalue()


# Bouton de téléchargement du rapport PDF

with zone_exports:

    if st.button(
        "Préparer le rapport PDF",
        key="prepare_rapport_pdf",
        icon=":material/picture_as_pdf:"
    ):

        try:

            with st.spinner("Génération du rapport…"):

                rapport = generer_rapport_pdf(
                    conversations,
                    messages,
                    prompts,
                    debut,
                    fin
                )

            st.download_button(
                "Télécharger le rapport PDF",
                data=rapport,
                file_name="AI_Insight_Rapport.pdf",
                mime="application/pdf",
                key="telecharger_rapport_pdf"
            )

        except ModuleNotFoundError as e:

            if e.name == "matplotlib":

                st.error("Installez Matplotlib dans le notebook.")

            else:

                raise

# FIN RAPPORT PDF AI INSIGHT

# ESPACEMENT AI INSIGHT

st.html('''
<style>
[data-testid="stMainBlockContainer"] {
    padding-top: 3.15rem !important;
}

[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
    gap: .38rem;
}
</style>
''')
