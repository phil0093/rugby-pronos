import firebase_admin
from firebase_admin import credentials, firestore

import json
import os
import re
import time
import unicodedata

from datetime import datetime, date, timedelta
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


# ==================================================
# CONFIGURATION
# ==================================================

BASE_URL = "https://www.flashscore.fr/rugby/france/top-14/"

COMPETITION = "top14"
SAISON = "2026-2027"

COLLECTION_TEST = "test"

DATES_TEST = [
    "2026-12-19",
    "2026-12-20"
]

MOIS = {
    "janvier": 1,
    "février": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12
}


# ==================================================
# CORRESPONDANCE DES EQUIPES
# ==================================================

EQUIPES = {
    "stade toulousain": "Stade Toulousain",
    "toulouse": "Stade Toulousain",

    "castres olympique": "Castres Olympique",
    "castres": "Castres Olympique",

    "rc toulon": "RC Toulon",
    "toulon": "RC Toulon",

    "aviron bayonnais": "Aviron Bayonnais",
    "bayonne": "Aviron Bayonnais",

    "asm clermont": "ASM Clermont",
    "clermont": "ASM Clermont",

    "stade rochelais": "Stade Rochelais",
    "la rochelle": "Stade Rochelais",

    "racing 92": "Racing 92",

    "lou rugby": "LOU Rugby",
    "lyon ou": "LOU Rugby",

    "section paloise": "Section Paloise",
    "pau": "Section Paloise",

    "montpellier herault rugby": "Montpellier Hérault Rugby",
    "montpellier": "Montpellier Hérault Rugby",

    "usa perpignan": "USA Perpignan",
    "perpignan": "USA Perpignan",

    "union bordeaux begles": "Union Bordeaux-Bègles",
    "bordeaux begles": "Union Bordeaux-Bègles",

    "stade francais paris": "Stade Français Paris",
    "stade francais": "Stade Français Paris",

    "rc vannes": "RC Vannes",
    "vannes": "RC Vannes"
}


# ==================================================
# NORMALISATION
# ==================================================

def normaliser(texte):

    texte = unicodedata.normalize(
        "NFD",
        str(texte).lower()
    )

    texte = "".join(
        caractere
        for caractere in texte
        if unicodedata.category(caractere) != "Mn"
    )

    texte = re.sub(
        r"[^a-z0-9]+",
        " ",
        texte
    )

    return texte.strip()


def equipe_canonique(nom):

    return EQUIPES.get(
        normaliser(nom)
    )


# ==================================================
# CONVERSION DATE FLASHSCORE
# ==================================================

def convertir_date_flashscore(texte):

    texte = normaliser(texte)

    resultat = re.search(
        r"(\d{1,2})\s+([a-z]+)\s+(\d{4})",
        texte
    )

    if not resultat:
        return None

    jour = int(resultat.group(1))
    mois = MOIS.get(resultat.group(2))
    annee = int(resultat.group(3))

    if not mois:
        return None

    try:
        return date(
            annee,
            mois,
            jour
        ).isoformat()

    except ValueError:
        return None
        
# ==================================================
# EXTRACTION DES MATCHS
# ==================================================

def extraire_matchs(page, dates_autorisees):

    matchs = page.evaluate(
        """() => {

            return [
                ...document.querySelectorAll(
                    '.event__match[data-sport="rugby-union"]'
                )
            ].map(m => {

                const domicile = m.querySelector(
                    ".event__homeParticipant"
                )?.textContent.trim();

                const exterieur = m.querySelector(
                    ".event__awayParticipant"
                )?.textContent.trim();

                const scoreDom = m.querySelector(
                    '[data-testid="wcl-tableScore"][data-side="home"]'
                )?.textContent.trim();

                const scoreExt = m.querySelector(
                    '[data-testid="wcl-tableScore"][data-side="away"]'
                )?.textContent.trim();

                const elementDate = m.querySelector(
                    '[data-testid="wcl-stageTime"]'
                );
                
                const date = elementDate
                    ? elementDate.textContent.trim()
                    : "";
                
                const htmlDate = elementDate
                    ? elementDate.outerHTML
                    : "";

                const live = m.classList.contains(
                    "event__match--live"
                );

                const scheduled = m.classList.contains(
                    "event__match--scheduled"
                );

                return {
                    idFlashscore: m.id,
                    domicile,
                    exterieur,
                    scoreDom,
                    scoreExt,
                    date,
                    htmlDate,
                    live,
                    scheduled
                };

            }).filter(m =>
                m.domicile &&
                m.exterieur
            );

        }"""
    )

    resultats = []

    for match in matchs:

        domicile = equipe_canonique(
            match["domicile"]
        )

        exterieur = equipe_canonique(
            match["exterieur"]
        )

        if not domicile or not exterieur:
            continue

        # Format Flashscore : 20.12.
        date_brute = (
            match.get("date") or ""
        ).strip()

        print(
            "DEBUG DATE :",
            match["domicile"],
            "-",
            match["exterieur"],
            "| texte =",
            repr(date_brute),
            "| HTML =",
            match.get("htmlDate", "")
        )
        
        if not date_brute:
            print(
                f"Date absente : "
                f"{match['domicile']} - {match['exterieur']}"
            )
            continue
    
        recherche_date = re.fullmatch(
            r"(\d{1,2})\.(\d{1,2})\.?",
            date_brute
        )

        if not recherche_date:
            continue

        jour = int(recherche_date.group(1))
        mois = int(recherche_date.group(2))

        try:

            date_match = date(
                2026,
                mois,
                jour
            ).isoformat()

        except ValueError:
            continue

        # On ne conserve que les dates du test.

        if date_match not in dates_autorisees:
            continue

        try:

            score_dom = int(
                match["scoreDom"]
            )

            score_ext = int(
                match["scoreExt"]
            )

        except (TypeError, ValueError):

            score_dom = None
            score_ext = None

        if match["live"]:

            statut = "encours"

        elif match["scheduled"]:

            statut = "avenir"

        elif (
            score_dom is not None
            and score_ext is not None
        ):

            statut = "termine"

        else:

            statut = "inconnu"

        resultats.append({
            "idFlashscore": match["idFlashscore"],
            "date": date_match,
            "competition": COMPETITION,
            "saison": SAISON,
            "domicile": domicile,
            "exterieur": exterieur,
            "scoreDom": score_dom,
            "scoreExt": score_ext,
            "statut": statut
        })

    return resultats


# ==================================================
# FIREBASE
# ==================================================

def initialiser_firebase():

    firebase_json = json.loads(
        os.environ["FIREBASE_CREDENTIALS"]
    )

    cred = credentials.Certificate(
        firebase_json
    )

    firebase_admin.initialize_app(
        cred
    )

    return firestore.client()


# ==================================================
# MATCHS EXISTANTS DANS FIRESTORE
# ==================================================

def recuperer_matchs_firestore(db):

    documents = (
        db.collection("matchs")
        .where(
            "competition",
            "==",
            COMPETITION
        )
        .stream()
    )

    matchs = []

    for document in documents:

        donnees = document.to_dict() or {}

        if donnees.get("saison") != SAISON:
            continue

        if donnees.get("date") not in DATES_TEST:
            continue

        matchs.append({
            "id": document.id,
            **donnees
        })

    return matchs


# ==================================================
# CORRESPONDANCE AVEC FIRESTORE
# ==================================================

def associer_matchs(matchs_flashscore, matchs_firestore):

    resultats = []

    for match_fs in matchs_flashscore:

        correspondances = []

        for match_db in matchs_firestore:

            if (
                match_fs["date"] == match_db.get("date")
                and
                match_fs["domicile"] == match_db.get("domicile")
                and
                match_fs["exterieur"] == match_db.get("exterieur")
            ):

                correspondances.append(
                    match_db
                )

        # Une seule correspondance autorisée.

        if len(correspondances) != 1:

            print(
                "Correspondance ignorée :",
                match_fs["date"],
                match_fs["domicile"],
                "-",
                match_fs["exterieur"]
            )

            continue

        match_db = correspondances[0]

        resultat = {
            **match_fs,
            "idMatchFirestore": match_db["id"],
            "journee": match_db.get("journee")
        }

        resultats.append(
            resultat
        )

    return resultats


# ==================================================
# PROGRAMME PRINCIPAL
# ==================================================

def main():

    print("================================")
    print("TEST FLASHSCORE TOP 14")
    print("19 ET 20 DECEMBRE 2026")
    print("================================")

    db = initialiser_firebase()

    matchs_firestore = recuperer_matchs_firestore(
        db
    )

    print(
        f"{len(matchs_firestore)} matchs Firestore "
        "pour les deux dates"
    )

    tous_matchs = []

    with sync_playwright() as p:
    
        browser = p.chromium.launch(
            headless=True
        )
    
        try:
    
            page = browser.new_page(
                locale="fr-FR",
                timezone_id="Europe/Paris"
            )
    
            page.goto(
                BASE_URL,
                wait_until="domcontentloaded",
                timeout=60000
            )
    
            page.wait_for_selector(
                '.event__match[data-sport="rugby-union"]',
                timeout=30000
            )
    
            tous_matchs = extraire_matchs(
                page,
                DATES_TEST
            )
    
            print(
                f"{len(tous_matchs)} matchs TOP 14 "
                "récupérés pour les dates du test"
            )
    
        finally:
    
            browser.close()

    resultats = associer_matchs(
        tous_matchs,
        matchs_firestore
    )

    print("\n================================")
    print("RESULTATS VALIDES")
    print("================================")

    for match in resultats:

        print(
            match["date"],
            match["domicile"],
            "-",
            match["exterieur"],
            f'{match["scoreDom"]}-{match["scoreExt"]}',
            match["statut"]
        )

    # Protection : aucun score ou statut inconnu
    # ne sera écrit dans Firestore.

    resultats_valides = [
        match
        for match in resultats
        if (
            match["scoreDom"] is not None
            and match["scoreExt"] is not None
            and match["statut"] in [
                "encours",
                "termine"
            ]
        )
    ]

    print(
        f"\n{len(resultats_valides)} résultats valides"
    )

    # Aucun changement dans la collection matchs.
    # On écrit uniquement dans la collection test.

    for match in resultats_valides:

        identifiant = (
            f'{match["date"]}_'
            f'{match["idMatchFirestore"]}'
        )

        db.collection(
            COLLECTION_TEST
        ).document(
            identifiant
        ).set(
            match
        )

        print(
            f"TEST écrit : {identifiant}"
        )

    print("\n================================")
    print("TEST TERMINE")
    print("Collection : test")
    print("Collection matchs : INCHANGEE")
    print("================================")


if __name__ == "__main__":
    main()
