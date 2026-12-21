import firebase_admin
from firebase_admin import credentials, firestore
from google.cloud.firestore_v1.base_query import FieldFilter

import json
import os
import re
import unicodedata

from datetime import date
from playwright.sync_api import sync_playwright


# ==================================================
# CONFIGURATION
# ==================================================

BASE_URL = "https://www.flashscore.fr/rugby/france/top-14/"

COMPETITION = "top14"
SAISON = "2026-2027"
ANNEE_DEBUT_SAISON = 2026

COLLECTION_TEST = "test"

# Dates (Firestore) des matchs à tester.
DATES_TEST = [
    "2026-12-19",
    "2026-12-20"
]

# Affiche le HTML de la première ligne sans date trouvée,
# pour comprendre ce que le script reçoit réellement.
DIAGNOSTIC = True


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
# LECTURE D'UNE DATE FLASHSCORE
# ==================================================

def lire_date_flashscore(texte):
    """
    Formats rencontrés sur Flashscore :
      '19.12.'   |   '27.12. 14:00'   |   '02.01.2027'
    Retourne 'YYYY-MM-DD', ou None si absente / illisible.
    """

    resultat = re.match(
        r"\s*(\d{1,2})\.(\d{1,2})\.(\d{4})?",
        texte or ""
    )

    if not resultat:
        return None

    jour = int(resultat.group(1))
    mois = int(resultat.group(2))

    if resultat.group(3):

        annee = int(resultat.group(3))

    else:

        # Saison 2026-2027 : juillet à décembre = 2026,
        # janvier à juin = 2027.
        annee = (
            ANNEE_DEBUT_SAISON
            if mois >= 7
            else ANNEE_DEBUT_SAISON + 1
        )

    try:

        return date(
            annee,
            mois,
            jour
        ).isoformat()

    except ValueError:
        return None


# ==================================================
# EXTRACTION DES MATCHS FLASHSCORE
# ==================================================

def extraire_matchs(page):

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
                    live,
                    scheduled,
                    htmlLigne: m.outerHTML.slice(0, 2500)
                };

            }).filter(m =>
                m.domicile &&
                m.exterieur
            );

        }"""
    )

    resultats = []
    diagnostic_affiche = False

    for match in matchs:

        domicile = equipe_canonique(
            match["domicile"]
        )

        exterieur = equipe_canonique(
            match["exterieur"]
        )

        if not domicile or not exterieur:

            print(
                "Équipe inconnue, ligne ignorée :",
                match["domicile"],
                "-",
                match["exterieur"]
            )

            continue

        # La date Flashscore est facultative : elle sert
        # uniquement de contrôle quand elle est présente.
        date_flashscore = lire_date_flashscore(
            match.get("date")
        )

        if (
            DIAGNOSTIC
            and not date_flashscore
            and not diagnostic_affiche
        ):

            print(
                "\nDIAGNOSTIC : ligne sans date lisible "
                f"({match['domicile']} - {match['exterieur']})"
            )
            print(match.get("htmlLigne"))
            print()

            diagnostic_affiche = True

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
            "dateFlashscore": date_flashscore,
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
            filter=FieldFilter(
                "competition",
                "==",
                COMPETITION
            )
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
    """
    On associe par (domicile, extérieur) : dans un championnat
    aller-retour, ce couple n'existe qu'une fois par saison.
    La date vient de Firestore ; celle de Flashscore, si elle
    est présente, sert de contrôle.
    Un couple trouvé 0 ou plusieurs fois est ignoré.
    """

    par_equipes = {}

    for match_fs in matchs_flashscore:

        cle = (
            match_fs["domicile"],
            match_fs["exterieur"]
        )

        par_equipes.setdefault(
            cle,
            []
        ).append(match_fs)

    resultats = []

    for match_db in matchs_firestore:

        cle = (
            match_db.get("domicile"),
            match_db.get("exterieur")
        )

        candidats = par_equipes.get(cle, [])

        if len(candidats) != 1:

            print(
                f"Correspondance ignorée "
                f"({len(candidats)} ligne(s) Flashscore) :",
                match_db.get("date"),
                cle[0],
                "-",
                cle[1]
            )

            continue

        match_fs = candidats[0]

        date_fs = match_fs.get("dateFlashscore")

        if date_fs and date_fs != match_db.get("date"):

            print(
                "Date différente, ignoré :",
                cle[0],
                "-",
                cle[1],
                "| Firestore =",
                match_db.get("date"),
                "| Flashscore =",
                date_fs
            )

            continue

        resultats.append({
            **match_fs,
            "date": match_db.get("date"),
            "idMatchFirestore": match_db["id"],
            "journee": match_db.get("journee")
        })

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

            print("URL :", page.url)

            print(
                "Boutons de consentement :",
                page.get_by_role(
                    "button",
                    name="Tout refuser"
                ).count()
            )

            page.wait_for_selector(
                '.event__match[data-sport="rugby-union"]',
                timeout=30000
            )

            page.wait_for_timeout(5000)
            
            os.makedirs("debug_flashscore", exist_ok=True)
            
            # Capture de la page complète
            page.screenshot(
                path="debug_flashscore/flashscore.png",
                full_page=True
            )
            
            # Enregistrement du HTML complet
            with open(
                "debug_flashscore/flashscore.html",
                "w",
                encoding="utf-8"
            ) as fichier:
            
                fichier.write(page.content())
            
            print("Capture et HTML Flashscore enregistrés")
            # Attendre que les scores soient chargés
            try:
            
                page.wait_for_selector(
                    '.event__match[data-sport="rugby-union"] '
                    '[data-testid="wcl-tableScore"]',
                    timeout=30000
                )
            
                print(
                    "Scores détectés :",
                    page.locator(
                        '.event__match[data-sport="rugby-union"] '
                        '[data-testid="wcl-tableScore"]'
                    ).count()
                )
            
            except Exception:
            
                print(
                    "ATTENTION : aucun score détecté "
                    "après 30 secondes"
                )
            
            # Diagnostic sur les matchs
            
            print(
                "Matchs détectés :",
                page.locator(
                    '.event__match[data-sport="rugby-union"]'
                ).count()
            )
            
            print(
                "Scores détectés :",
                page.locator(
                    '.event__match[data-sport="rugby-union"] '
                    '[data-testid="wcl-tableScore"]'
                ).count()
            )

            print("\n=== DIAGNOSTIC MATCHS TERMINÉS ===")

            matchs_termines = page.locator(
                '.event__match[data-sport="rugby-union"]:not(.event__match--scheduled):not(.event__match--live)'
            )

            print(
                "Matchs potentiellement terminés :",
                matchs_termines.count()
            )

            print(
                "Scores dans ces matchs :",
                matchs_termines.locator(
                    '[data-testid="wcl-tableScore"]'
                ).count()
            )

            for i in range(min(matchs_termines.count(), 20)):

                m = matchs_termines.nth(i)

                print(
                    "MATCH :",
                    m.locator(
                        ".event__homeParticipant"
                    ).inner_text(),
                    "-",
                    m.locator(
                        ".event__awayParticipant"
                    ).inner_text()
                )

                print(
                    "SCORES :",
                    m.locator(
                        '[data-testid="wcl-tableScore"]'
                    ).all_text_contents()
                )

            tous_matchs = extraire_matchs(
                page
            )

            print(
                f"{len(tous_matchs)} lignes TOP 14 "
                "lues sur Flashscore"
            )

        finally:

            browser.close()

    resultats = associer_matchs(
        tous_matchs,
        matchs_firestore
    )

    print("\n================================")
    print("RESULTATS ASSOCIES")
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
