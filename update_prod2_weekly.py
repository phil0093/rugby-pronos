import firebase_admin
from firebase_admin import credentials
from firebase_admin import firestore

import json
import os
import re
import requests

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


# ==================================================
# CONFIGURATION
# ==================================================

BASE_URL = "https://prod2.lnr.fr/calendrier-et-resultats"

SAISON = "2026-2027"

NB_JOURNEES = 30

PHASES_FINALES = {
    31: {
        "nom": "Barrages",
        "url": "barrage"
    },
    32: {
        "nom": "Demi-Finale",
        "url": "demi-finale"
    },
    33: {
        "nom": "Access Match",
        "url": "access-pro-d2"
    },
    34: {
        "nom": "Finale",
        "url": "finale"
    }
}

DERNIERE_JOURNEE = 34

MOIS = {
    "janvier": "01",
    "février": "02",
    "mars": "03",
    "avril": "04",
    "mai": "05",
    "juin": "06",
    "juillet": "07",
    "août": "08",
    "septembre": "09",
    "octobre": "10",
    "novembre": "11",
    "décembre": "12"
}


# ==================================================
# CONVERSION DES DATES
# ==================================================

def parse_date(texte_date):

    if not texte_date:
        return ""

    texte_date = (
        texte_date
        .lower()
        .replace("\xa0", " ")
        .split("–")[0]
        .strip()
    )

    morceaux = texte_date.split()

    if len(morceaux) < 3:
        return ""

    jour = morceaux[1].zfill(2)

    mois = morceaux[2].strip()

    mois_num = MOIS.get(mois)

    if not mois_num:

        print(f"Mois inconnu : {mois}")

        return ""

    annee = (
        "2027"
        if mois_num in [
            "01", "02", "03",
            "04", "05", "06"
        ]
        else "2026"
    )

    return f"{annee}-{mois_num}-{jour}"


# ==================================================
# JOURNEE ACTUELLE
# ==================================================

def get_journee_actuelle():

    response = requests.get(
        BASE_URL,
        headers={
            "User-Agent": "Mozilla/5.0"
        },
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    titre_bloc = soup.select_one(
        ".calendar-results__title"
    )

    if titre_bloc is None:

        raise ValueError(
            "Impossible de trouver la journée actuelle"
        )

    texte = titre_bloc.get_text(
        strip=True
    )

    # Journée classique : Journée 30

    recherche = re.search(
        r"journée\s*(\d+)",
        texte,
        re.IGNORECASE
    )

    if recherche:

        return int(
            recherche.group(1)
        )

    # Phase finale

    for numero, phase in PHASES_FINALES.items():

        if (
            texte.lower().strip()
            ==
            phase["nom"].lower().strip()
        ):

            return numero

    raise ValueError(
        f"Journée ou phase finale inconnue : {texte}"
    )


# ==================================================
# RECUPERATION DES MATCHS
# ==================================================

def scrape_journee(journee):

    # ----------------------------------------------
    # CONSTRUCTION DE L'URL
    # ----------------------------------------------

    if journee <= NB_JOURNEES:

        suffixe = f"j{journee}"

    else:

        phase = PHASES_FINALES.get(
            journee
        )

        if not phase or not phase["url"]:

            print(
                f"Phase {journee} : "
                "URL non définie"
            )

            return []

        suffixe = phase["url"]

    url = (
        f"{BASE_URL}/"
        f"{SAISON}/"
        f"{suffixe}"
    )

    print(f"Scraping : {url}")

    response = requests.get(
        url,
        headers={
            "User-Agent": "Mozilla/5.0"
        },
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    elements = soup.select(
        ".calendar-results__fixture-date, "
        ".calendar-results__line"
    )

    date_courante = ""

    matchs_journee = []

    # ----------------------------------------------
    # PARCOURS DES MATCHS
    # ----------------------------------------------

    for elem in elements:

        classes = elem.get(
            "class",
            []
        )

        if (
            "calendar-results__fixture-date"
            in classes
        ):

            date_courante = parse_date(
                elem.get_text(strip=True)
            )

            continue

        match = elem.select_one(
            ".match-calendar-line"
        )

        if match is None:
            continue

        equipes = match.select(
            ".club-line__name"
        )

        logos = match.select(
            ".club-line__icon-img"
        )

        heure = match.select_one(
            ".match-line__time"
        )

        score = match.select_one(
            ".match-line__score"
        )

        if len(equipes) < 2:
            continue

        # ------------------------------------------
        # IDENTIFIANT DU MATCH
        # ------------------------------------------

        lien = match.select_one(
            'a[href*="feuille-de-match"]'
        )

        url_match = (
            lien.get("href", "")
            if lien
            else ""
        )

        id_lnr = ""

        if "/feuille-de-match/" in url_match:

            morceau = url_match.split("/")[-1]

            id_lnr = morceau.split("-")[0]

        if not id_lnr.isdigit():

            print(
                f"Match ignoré : "
                f"identifiant invalide ({url_match})"
            )

            continue

        # ------------------------------------------
        # HEURE
        # ------------------------------------------

        heure_match = (
            heure.get_text(strip=True)
            .replace("h", ":")
            if heure
            else ""
        )

        # Une heure inconnue n'est pas remplacée
        # par une fausse heure de coup d'envoi.

        if not re.fullmatch(
            r"(?:[01]?\d|2[0-3]):[0-5]\d",
            heure_match
        ):

            heure_match = None

        elif len(heure_match.split(":")[0]) == 1:

            heure_match = "0" + heure_match

        # ------------------------------------------
        # SCORE ET STATUT
        # ------------------------------------------

        score_dom = None
        score_ext = None

        statut = "avenir"

        if score:

            texte_score = score.get_text(
                strip=True
            )

            resultat = re.fullmatch(
                r"(\d+)\s*[-–]\s*(\d+)",
                texte_score
            )

            if resultat:

                score_dom = int(
                    resultat.group(1)
                )

                score_ext = int(
                    resultat.group(2)
                )

                statut = "termine"

        # ------------------------------------------
        # DOCUMENT FIRESTORE
        # ------------------------------------------

        document = {
            "id_lnr": id_lnr,
            "competition": "prod2",
            "saison": SAISON,
            "journee": journee,

            "domicile": equipes[0].get_text(
                strip=True
            ),

            "logoDom": (
                logos[0].get("src", "")
                if len(logos) > 0
                else ""
            ),

            "exterieur": equipes[1].get_text(
                strip=True
            ),

            "logoExt": (
                logos[1].get("src", "")
                if len(logos) > 1
                else ""
            ),

            "date": date_courante,

            "scoreDom": score_dom,
            "scoreExt": score_ext,

            "statut": statut
        }

        # Ne transmettre l'heure que si elle
        # est réellement connue.

        if heure_match is not None:

            document["heure"] = heure_match

        matchs_journee.append(
            document
        )

    print(
        f"Phase/Journée {journee} : "
        f"{len(matchs_journee)} matchs trouvés"
    )

    return matchs_journee


# ==================================================
# RECUPERATION DU CLASSEMENT
# ==================================================

def recuperer_classement():

    classement = {}

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True
        )

        try:

            page = browser.new_page()

            page.goto(
                "https://prod2.lnr.fr/classement",
                wait_until="domcontentloaded",
                timeout=120000
            )

            page.wait_for_selector(
                ".table-line__cell-wrapper--club-name",
                timeout=30000
            )

            equipes = page.locator(
                ".table-line__cell-wrapper--club-name"
            ).all_text_contents()

        finally:

            browser.close()

    equipes = [
        equipe.strip()
        for equipe in equipes
        if equipe.strip()
    ]

    for rang, equipe in enumerate(
        equipes,
        start=1
    ):

        classement[equipe] = rang

    return classement


# ==================================================
# INITIALISATION FIREBASE
# ==================================================

firebase_json = json.loads(
    os.environ["FIREBASE_CREDENTIALS"]
)

cred = credentials.Certificate(
    firebase_json
)

firebase_admin.initialize_app(
    cred
)

db = firestore.client()


# ==================================================
# RECUPERATION DU CLASSEMENT
# ==================================================

classement_actuel = {}

try:

    classement_actuel = recuperer_classement()

    print(
        f"{len(classement_actuel)} équipes classées"
    )

except Exception as erreur:

    print(
        f"Classement indisponible : {erreur}"
    )

    print(
        "Le dernier classement Firestore sera conservé"
    )


# ==================================================
# DETECTION DE LA JOURNEE
# ==================================================

journee_actuelle = get_journee_actuelle()

print(
    f"Journée actuelle détectée : "
    f"{journee_actuelle}"
)


# ==================================================
# JOURNEES A TRAITER
# ==================================================

journees_a_traiter = [
    j
    for j in range(
        journee_actuelle,
        journee_actuelle + 4
    )
    if 1 <= j <= DERNIERE_JOURNEE
]

print(
    f"Journées à mettre à jour : "
    f"{journees_a_traiter}"
)


# ==================================================
# SCRAPING
# ==================================================

all_matchs = []

for j in journees_a_traiter:

    all_matchs.extend(
        scrape_journee(j)
    )

print(
    f"{len(all_matchs)} matchs au total"
)


# ==================================================
# MISE A JOUR FIRESTORE
# ==================================================

for match in all_matchs:

    reference = (
        db.collection("matchs")
        .document(match["id_lnr"])
    )

    ancien = reference.get()

    if ancien.exists:

        donnees = ancien.to_dict() or {}

        # Préserver l'heure existante lorsque
        # le calendrier ne la fournit plus.

        if "heure" not in match:

            if donnees.get("heure"):

                match["heure"] = donnees["heure"]

        # Ne pas effacer les scores existants
        # lorsque le calendrier ne fournit
        # aucun score valide.

        if (
            match["scoreDom"] is None
            or match["scoreExt"] is None
        ):

            match.pop(
                "scoreDom",
                None
            )

            match.pop(
                "scoreExt",
                None
            )

            # Préserver un statut déjà en cours
            # ou terminé.

            if donnees.get("statut") in [
                "encours",
                "termine"
            ]:

                match.pop(
                    "statut",
                    None
                )

        # Ne jamais rétrograder un match terminé.

        elif donnees.get("statut") == "termine":

            match["statut"] = "termine"

    else:

        # Valeurs par défaut pour les
        # nouveaux documents.

        match.setdefault(
            "heure",
            "-"
        )

        match.setdefault(
            "scoreDom",
            None
        )

        match.setdefault(
            "scoreExt",
            None
        )

    reference.set(
        match,
        merge=True
    )


# ==================================================
# ENREGISTREMENT DU CLASSEMENT
# ==================================================

if classement_actuel:

    db.collection("classements") \
      .document("prod2") \
      .set(classement_actuel)

    print(
        "Classement PROD2 mis à jour"
    )

else:

    print(
        "Classement PROD2 conservé"
    )


print(
    f"{len(all_matchs)} matchs écrits dans Firestore"
)

print("Mise à jour PROD2 terminée")
