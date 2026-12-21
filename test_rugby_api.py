import os
import requests
from datetime import datetime


# ==========================================
# CONFIGURATION
# ==========================================

API_KEY = os.environ["RUGBY_API_KEY"]

BASE_URL = "https://v1.rugby.api-sports.io"

CHAMPIONNAT = 16
SAISON = 2026

DATES_TEST = [
    "2026-12-19",
    "2026-12-20"
]

HEADERS = {
    "x-apisports-key": API_KEY
}


# ==========================================
# RECUPERATION DES MATCHS
# ==========================================

def recuperer_matchs():

    url = f"{BASE_URL}/games"

    params = {
        "league": CHAMPIONNAT,
        "season": SAISON
    }

    response = requests.get(
        url,
        headers=HEADERS,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    donnees = response.json()

    if donnees.get("errors"):
        raise RuntimeError(
            f"Erreur API : {donnees['errors']}"
        )

    matchs = donnees.get("response", [])

    print(
        f"{len(matchs)} matchs récupérés "
        "pour la saison"
    )

    return matchs


# ==========================================
# AFFICHAGE DES RESULTATS
# ==========================================

def afficher_matchs(matchs):

    nb_matchs = 0

    for match in matchs:

        date_brute = match.get("date", "")

        if not date_brute:
            continue

        date_match = date_brute[:10]

        if date_match not in DATES_TEST:
            continue

        equipes = match.get("teams") or {}
        scores = match.get("scores") or {}
        statut = match.get("status") or {}

        domicile = equipes.get("home") or {}
        exterieur = equipes.get("away") or {}

        score_dom = scores.get("home")
        score_ext = scores.get("away")

        print("\n================================")

        print("ID :", match.get("id"))

        print("Date :", date_match)

        print(
            "Domicile :",
            domicile.get("name")
        )

        print(
            "Extérieur :",
            exterieur.get("name")
        )

        print(
            "Score :",
            score_dom,
            "-",
            score_ext
        )

        print(
            "Statut :",
            statut.get("short")
        )

        print(
            "Statut complet :",
            statut.get("long")
        )

        nb_matchs += 1

    print("\n================================")

    print(
        f"{nb_matchs} matchs trouvés "
        "pour les 19 et 20 décembre 2026"
    )

    if nb_matchs == 0:

        print(
            "ATTENTION : aucun match trouvé "
            "pour les dates demandées."
        )


# ==========================================
# PROGRAMME PRINCIPAL
# ==========================================

def main():

    print("================================")
    print("TEST API SPORTS RUGBY")
    print("TOP 14 - SAISON 2026")
    print("================================")

    matchs = recuperer_matchs()

    afficher_matchs(matchs)

    print("\nTEST TERMINE")
    print("Aucune modification Firestore")


if __name__ == "__main__":
    main()
