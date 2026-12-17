import firebase_admin
from firebase_admin import credentials, firestore

import json
import os
import re
import unicodedata

from datetime import datetime
from playwright.sync_api import sync_playwright


# ==================================================
# CONFIGURATION
# ==================================================

BASE_URL = (
    "https://www.sixnationsrugby.com/"
    "fr/m6n/matchs/202000"
)

ANNEE = 2027
SAISON = str(ANNEE)
COMPETITION = "6nations"

NB_JOURNEES = 5
NB_MATCHS_ATTENDUS = 15

MOIS = {
    "janv": 1,
    "fevr": 2,
    "mars": 3,
    "avr": 4,
    "mai": 5,
    "juin": 6,
    "juil": 7,
    "aout": 8,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12
}

STATUTS = {
    "upcoming": "avenir",
    "live": "encours",
    "in-progress": "encours",
    "finished": "termine",
    "completed": "termine",
    "final": "termine"
}


# ==================================================
# NORMALISATION
# ==================================================

def normaliser_texte(texte):

    texte = unicodedata.normalize(
        "NFD",
        texte.lower()
    )

    texte = "".join(
        caractere
        for caractere in texte
        if unicodedata.category(caractere) != "Mn"
    )

    return texte.strip()


# ==================================================
# CONVERSION DES DATES
# ==================================================

def parse_date(texte_date):

    if not texte_date:
        return ""

    texte = normaliser_texte(texte_date)

    # Exemples :
    # ven., 5 févr.
    # sam., 13 mars

    morceaux = re.search(
        r"(\d{1,2})\s+([a-z]+)",
        texte
    )

    if not morceaux:
        print(f"Date inconnue : {texte_date}")
        return ""

    jour = int(morceaux.group(1))

    mois_texte = morceaux.group(2).rstrip(".")

    mois_num = MOIS.get(mois_texte)

    if not mois_num:
        print(f"Mois inconnu : {mois_texte}")
        return ""

    try:

        date = datetime(
            ANNEE,
            mois_num,
            jour
        )

        return date.strftime("%Y-%m-%d")

    except ValueError:

        print(f"Date invalide : {texte_date}")
        return ""


# ==================================================
# EXTRACTION DES MATCHS
# ==================================================

def scrape_calendrier():

    matchs = []

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=True
        )

        page = browser.new_page(
            locale="fr-FR",
            timezone_id="Europe/Paris",
            viewport={
                "width": 1440,
                "height": 900
            }
        )

        try:

            print("Ouverture du calendrier 6 Nations")

            page.goto(
                BASE_URL,
                wait_until="domcontentloaded",
                timeout=120000
            )

            page.wait_for_selector(
                ".fixtures-listing__list-item",
                timeout=60000
            )

            # Attendre que les cartes du tournoi masculin
            # soient présentes dans la page.

            page.wait_for_selector(
                '.match-card[data-theme="m6n"]',
                timeout=30000
            )

            # Extraction directement depuis le DOM.
            # Le script ne sélectionne que les cartes m6n.

            donnees = page.evaluate(
                """() => {

                    const resultats = [];

                    document.querySelectorAll(
                        ".fixtures-listing__list-item"
                    ).forEach(blocDate => {

                        const date = blocDate.querySelector(
                            ".fixtures-listing__sublist-title"
                        )?.textContent.trim() || "";

                        blocDate.querySelectorAll(
                            ".fixtures-listing__sublist-item"
                        ).forEach(match => {

                            const carte = match.querySelector(
                                '.match-card[data-theme="m6n"]'
                            );

                            if (!carte) {
                                return;
                            }

                            const competition = carte.querySelector(
                                ".match-info__item--competition"
                            )?.textContent.trim() || "";

                            if (
                                competition !==
                                "Tournoi des Six Nations masculin"
                            ) {
                                return;
                            }

                            const equipes = carte.querySelectorAll(
                                ".ui-MatchFixtureCard__team"
                            );

                            if (equipes.length !== 2) {
                                return;
                            }

                            const journeeTexte = [
                                ...carte.querySelectorAll(
                                    ".match-info__item"
                                )
                            ].find(e =>
                                /Journée\\s+\\d+/i.test(
                                    e.textContent
                                )
                            )?.textContent.trim() || "";

                            const lien = carte.querySelector(
                                'a[href*="/fixtures/"]'
                            );

                            resultats.push({

                                id: match.dataset.matchId,

                                date: date,

                                journee: journeeTexte,

                                domicile: equipes[0].querySelector(
                                    ".ui-MatchFixtureCard__name"
                                )?.textContent.trim() || "",

                                exterieur: equipes[1].querySelector(
                                    ".ui-MatchFixtureCard__name"
                                )?.textContent.trim() || "",

                                logoDom: equipes[0].querySelector(
                                    "img"
                                )?.src || "",

                                logoExt: equipes[1].querySelector(
                                    "img"
                                )?.src || "",

                                heureOuScore: carte.querySelector(
                                    ".ui-MatchFixtureCard__score"
                                )?.textContent.trim() || "",

                                statut: carte.querySelector(
                                    "[data-state]"
                                )?.dataset.state || "",

                                urlMatch: lien?.href || ""

                            });

                        });

                    });

                    return resultats;

                }"""
            )

        finally:

            browser.close()

    print(
        f"{len(donnees)} matchs masculins détectés"
    )

    # ==================================================
    # CONVERSION AU FORMAT FIRESTORE
    # ==================================================

    for match in donnees:

        id_match = str(match.get("id") or "").strip()

        if not id_match.isdigit():
            print("Match ignoré : identifiant invalide")
            continue

        date_match = parse_date(
            match.get("date", "")
        )

        if not date_match:
            print(
                f"Match {id_match} ignoré : date invalide"
            )
            continue

        journee_texte = match.get("journee", "")

        recherche_journee = re.search(
            r"(\d+)",
            journee_texte
        )

        if not recherche_journee:
            print(
                f"Match {id_match} ignoré : journée inconnue"
            )
            continue

        journee = int(
            recherche_journee.group(1)
        )

        if not 1 <= journee <= NB_JOURNEES:
            print(
                f"Match {id_match} ignoré : journée {journee}"
            )
            continue

        domicile = match.get("domicile", "")
        exterieur = match.get("exterieur", "")

        if not domicile or not exterieur:
            print(
                f"Match {id_match} ignoré : équipe manquante"
            )
            continue

        statut_source = match.get(
            "statut",
            ""
        ).lower()

        statut = STATUTS.get(
            statut_source
        )

        if statut is None:
            print(
                f"Match {id_match} ignoré : "
                f"statut inconnu ({statut_source})"
            )
            continue

        texte_score = match.get(
            "heureOuScore",
            ""
        ).strip()

        heure = None
        score_dom = None
        score_ext = None

        # Pour les matchs à venir, ce champ contient
        # l'heure de la rencontre : 21:10.

        if statut == "avenir":

            if re.fullmatch(
                r"\d{1,2}:\d{2}",
                texte_score
            ):

                heures, minutes = map(
                    int,
                    texte_score.split(":")
                )

                if 0 <= heures <= 23 and 0 <= minutes <= 59:

                    heure = (
                        f"{heures:02d}:{minutes:02d}"
                    )

        # Pour les matchs en cours ou terminés,
        # le champ peut contenir un score : 28 - 21.
        # On ne confond jamais ce format avec une heure.

        else:

            recherche_score = re.fullmatch(
                r"(\d+)\s*[-–]\s*(\d+)",
                texte_score
            )

            if recherche_score:

                score_dom = int(
                    recherche_score.group(1)
                )

                score_ext = int(
                    recherche_score.group(2)
                )

        document = {
            "id_lnr": id_match,
            "competition": COMPETITION,
            "saison": SAISON,
            "journee": journee,
            "domicile": domicile,
            "exterieur": exterieur,
            "logoDom": match.get("logoDom", ""),
            "logoExt": match.get("logoExt", ""),
            "date": date_match,
            "statut": statut,
            "urlMatch": match.get("urlMatch", "")
        }

        # On n'écrase pas une heure connue
        # lorsqu'elle n'est pas disponible.

        if heure is not None:
            document["heure"] = heure

        # On n'écrase pas un score existant
        # si le site ne fournit pas de score valide.

        if score_dom is not None and score_ext is not None:

            document["scoreDom"] = score_dom
            document["scoreExt"] = score_ext

        matchs.append(document)

        print(
            f"J{journee} | "
            f"{date_match} | "
            f"{domicile} - {exterieur} | "
            f"{texte_score} | "
            f"{statut}"
        )

    return matchs


# ==================================================
# INITIALISATION FIREBASE
# ==================================================

def initialiser_firebase():

    firebase_json = json.loads(
        os.environ["FIREBASE_CREDENTIALS"]
    )

    cred = credentials.Certificate(
        firebase_json
    )

    if not firebase_admin._apps:

        firebase_admin.initialize_app(
            cred
        )

    return firestore.client()


# ==================================================
# PROGRAMME PRINCIPAL
# ==================================================

def main():

    print("================================")
    print("MISE À JOUR SIX NATIONS")
    print(f"Saison : {SAISON}")
    print("================================")

    matchs = scrape_calendrier()

    # Sécurité : on refuse une extraction incomplète.
    # Pour le tournoi masculin, on attend 15 matchs.

    ids = [
        match["id_lnr"]
        for match in matchs
    ]

    if (
        len(matchs) != NB_MATCHS_ATTENDUS
        or len(set(ids)) != NB_MATCHS_ATTENDUS
    ):

        raise RuntimeError(
            "Extraction incomplète ou doublons : "
            f"{len(matchs)} matchs trouvés, "
            f"{len(set(ids))} identifiants uniques. "
            "Aucune écriture Firestore."
        )

    db = initialiser_firebase()

    collection_matchs = db.collection(
        "matchs"
    )

    nb_mises_a_jour = 0

    for match in matchs:

        id_match = match["id_lnr"]

        reference = collection_matchs.document(
            id_match
        )

        # On conserve les champs déjà présents
        # si la nouvelle extraction ne les fournit pas.

        ancien_document = reference.get()

        if ancien_document.exists:

            anciennes_donnees = (
                ancien_document.to_dict() or {}
            )
        
            # Conserver l'heure connue si elle n'est
            # plus disponible sur le site.
        
            if (
                "heure" not in match
                and anciennes_donnees.get("heure")
            ):
                match["heure"] = anciennes_donnees["heure"]
        
            # Ne jamais revenir en arrière lorsqu'un
            # match est déjà terminé.
        
            if (
                anciennes_donnees.get("statut") == "termine"
                and match["statut"] != "termine"
            ):
        
                match["statut"] = "termine"
        
                # Conserver également le score final.
        
                if (
                    anciennes_donnees.get("scoreDom") is not None
                    and anciennes_donnees.get("scoreExt") is not None
                ):
        
                    match["scoreDom"] = anciennes_donnees["scoreDom"]
                    match["scoreExt"] = anciennes_donnees["scoreExt"]

        # Lors d'une création, fournir les valeurs
        # attendues par app.js.

        if not ancien_document.exists:

            match.setdefault(
                "heure",
                "00:00"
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

        nb_mises_a_jour += 1

    print("================================")
    print(
        f"{nb_mises_a_jour} matchs écrits dans Firestore"
    )
    print("Mise à jour terminée")
    print("================================")


if __name__ == "__main__":
    main()
