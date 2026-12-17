import firebase_admin
from firebase_admin import credentials
from firebase_admin import firestore
import json
import os
import requests
from bs4 import BeautifulSoup


BASE_URL = "https://top14.lnr.fr/calendrier-et-resultats"
SAISON = "2026-2027"
NB_JOURNEES = 26
PHASES_FINALES = {
    27: {
        "nom": "Barrages",
        "url": "barrage"
    },
    28: {
        "nom": "Access Match",
        "url": "access-top-14"
    },
    29: {
        "nom": "Demi-Finale",
        "url": "demi-finale"
    },
    30: {
        "nom": "Finale",
        "url": "finale"
    }
}

DERNIERE_JOURNEE = 30

MOIS = {
    "janvier": "01", "février": "02", "mars": "03", "avril": "04",
    "mai": "05", "juin": "06", "juillet": "07", "août": "08",
    "septembre": "09", "octobre": "10", "novembre": "11", "décembre": "12"
}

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

    print(f"DATE PARSEE = [{texte_date}]")

    morceaux = texte_date.split()

    if len(morceaux) < 3:
        return ""

    jour = morceaux[1].zfill(2)

    mois = morceaux[2].strip()

    print(f"MOIS = [{mois}]")

    mois_num = MOIS.get(mois)

    if not mois_num:
        print(f"MOIS INCONNU : [{mois}]")
        return ""

    annee = (
        "2027"
        if mois_num in ["01", "02", "03", "04", "05", "06"]
        else "2026"
    )

    return f"{annee}-{mois_num}-{jour}"


def get_journee_actuelle():
    """
    Récupère le numéro de la journée en cours en lisant le titre affiché
    par défaut sur la page calendrier principale (sans suffixe /jX).
    """

    response = requests.get(
        BASE_URL,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    soup = BeautifulSoup(response.text, "html.parser")

    titre_bloc = soup.select_one(".calendar-results__title")

    if titre_bloc is None:
        raise ValueError("Impossible de trouver le titre de la journée en cours.")

    texte = titre_bloc.get_text(strip=True)

    chiffres = "".join(
        filter(str.isdigit, texte)
    )
    
    if chiffres:
        return int(chiffres)
    
    for numero, phase in PHASES_FINALES.items():
    
        if texte.lower() == phase["nom"].lower():
    
            return numero
    
    raise ValueError(
        f"Journée ou phase finale inconnue : {texte}"
    )


def scrape_journee(journee):
    """Scrape une journée donnée et renvoie la liste des matchs trouvés."""

    if journee <= NB_JOURNEES:

        suffixe = f"j{journee}"
    
    else:
    
        phase = PHASES_FINALES.get(journee)
    
        if not phase or not phase["url"]:
    
            print(
                f"J{journee} : URL de phase finale non définie"
            )
    
            return []
    
        suffixe = phase["url"]
    
    url = f"{BASE_URL}/{SAISON}/{suffixe}"

    response = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    soup = BeautifulSoup(response.text, "html.parser")

    elements = soup.select(
        ".calendar-results__fixture-date, .calendar-results__line"
    )

    date_courante = ""
    matchs_journee = []

    for elem in elements:

        classes = elem.get("class", [])

        if "calendar-results__fixture-date" in classes:
            date_courante = parse_date(elem.get_text(strip=True))
            continue

        match = elem.select_one(".match-calendar-line")

        if match is None:
            continue

        equipes = match.select(".club-line__name")
        logos = match.select(".club-line__icon-img")
        heure = match.select_one(".match-line__time")
        score = match.select_one(".match-line__score")

        score_dom = None
        score_ext = None
        statut = "avenir"

        if score:

            texte_score = score.get_text(strip=True)
        
            if " - " in texte_score:
        
                score_dom, score_ext = texte_score.split(" - ")
        
                score_dom = int(score_dom)
                score_ext = int(score_ext)
        
                statut = "termine"

        lien = match.select_one('a[href*="feuille-de-match"]')
        url_match = lien["href"] if lien else ""
        id_lnr = ""

        if "/feuille-de-match/" in url_match:
            morceau = url_match.split("/")[-1]
            id_lnr = morceau.split("-")[0]
            
        if len(equipes) < 2:
            continue
    
        if not id_lnr.isdigit():
            print(
                f"Match ignoré : identifiant invalide ({url_match})"
            )
            continue

        matchs_journee.append({
            "id_lnr": id_lnr,
            "competition": "top14",
            "saison": SAISON,
            "journee": journee,
            "domicile": equipes[0].get_text(strip=True),
            "logoDom": logos[0]["src"] if len(logos) > 0 else "",
            "exterieur": equipes[1].get_text(strip=True),
            "logoExt": logos[1]["src"] if len(logos) > 1 else "",
            "heure": heure.get_text(strip=True).replace("h", ":") if heure else "00:00",
            "date": date_courante,
            "scoreDom": score_dom,
            "scoreExt": score_ext,
            "statut": statut
        })

    print(f"J{journee}: {len(matchs_journee)} matchs trouvés")

    return matchs_journee

from playwright.sync_api import sync_playwright

def recuperer_classement():

    classement = {}

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True
        )

        page = browser.new_page()

        page.goto(
            "https://top14.lnr.fr/classement",
            wait_until="domcontentloaded",
            timeout=120000
        )

        page.wait_for_selector(
            ".table-line__cell-wrapper--club-name",
            timeout=30000
        )

        equipes = (
            page.locator(
                ".table-line__cell-wrapper--club-name"
            )
            .all_text_contents()
        )

        browser.close()

    equipes = [
        e.strip()
        for e in equipes
        if e.strip()
    ]

    for rang, equipe in enumerate(
        equipes,
        start=1
    ):
        classement[equipe] = rang

    print(classement)

    return classement
    
# --- Programme principal ---

firebase_json = json.loads(os.environ["FIREBASE_CREDENTIALS"])
cred = credentials.Certificate(firebase_json)
firebase_admin.initialize_app(cred)
db = firestore.client()
classement_actuel = recuperer_classement()
print(classement_actuel)
print(len(classement_actuel))

journee_actuelle = get_journee_actuelle()
print(f"Journée actuelle détectée : {journee_actuelle}")

journees_a_traiter = [
    j
    for j in range(
        journee_actuelle,
        journee_actuelle + 4
    )
    if 1 <= j <= DERNIERE_JOURNEE
]

print(f"Journées à mettre à jour : {journees_a_traiter}")

all_matchs = []
for j in journees_a_traiter:
    all_matchs.extend(scrape_journee(j))

print(f"{len(all_matchs)} matchs au total")

for match in all_matchs:

    reference = db.collection("matchs").document(
        match["id_lnr"]
    )

    ancien = reference.get()

    if ancien.exists:

        donnees = ancien.to_dict() or {}

        # Ne pas effacer les scores existants
        # lorsque le calendrier n'en fournit pas.

        if (
            match["scoreDom"] is None
            or match["scoreExt"] is None
        ):

            match.pop("scoreDom", None)
            match.pop("scoreExt", None)

            # Préserver le statut LIVE ou terminé.
            if donnees.get("statut") in [
                "encours",
                "termine"
            ]:
                match.pop("statut", None)

        # Ne jamais rétrograder un match terminé.
        elif donnees.get("statut") == "termine":
            match["statut"] = "termine"

    reference.set(match, merge=True)

db.collection("classements") \
  .document("top14") \
  .set(classement_actuel)

print(
    "Classement TOP14 mis à jour"
)

print(f"{len(all_matchs)} matchs écrits dans Firestore")
