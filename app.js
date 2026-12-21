// Reconstruit une date ISO complète à partir des champs séparés
// "date" (YYYY-MM-DD) et "heure" (HH:MM) stockés dans Firestore.
function construireDateISO(match) {

    if (!match.date) {
        return null;
    }

    let heure = match.heure || "00:00";

    if (
        heure === "-"
        ||
        !/^\d{2}:\d{2}$/.test(heure)
    ) {
        heure = "00:00";
    }

    return `${match.date}T${heure}:00`;
}

const selectChampionnat =
    document.getElementById("selectChampionnat");
const matchesDiv = document.getElementById("matches");

let competitionCourante = "top14";
let journeeCourante = 1;
window.classements = {};

function calculerPoints(
    reelDom,
    reelExt,
    pronoDom,
    pronoExt
) {

    let points = 0;
    let bonVainqueur = 0;
    let scoreExact = 0;
    let bonusProximite = 0;
    
    const vainqueurReel =
        reelDom > reelExt ? "D" :
        reelExt > reelDom ? "E" :
        "N";

    const vainqueurProno =
        pronoDom > pronoExt ? "D" :
        pronoExt > pronoDom ? "E" :
        "N";

    if (vainqueurReel === vainqueurProno) {
        bonVainqueur += 1;
        points += 3;

        if (Number(pronoDom) === reelDom) {
            scoreExact += 1
            points += 1;
        }

        if (Number(pronoExt) === reelExt) {
            scoreExact += 1
            points += 1;
        }

        const ecartDom =
            Math.abs(Number(pronoDom) - reelDom);

        const ecartExt =
            Math.abs(Number(pronoExt) - reelExt);

        if (
            ecartDom <= 4 &&
            ecartExt <= 4
        ) {
            bonusProximite =+ 1;
            points += 2;
        }

    }

    return {
        points,
        bonVainqueur,
        scoreExact,
        bonusProximite
    };
}

function formaterDate(dateISO) {

    const date = new Date(dateISO);

    return date.toLocaleDateString(
        "fr-FR"
    );

}

function formaterHeure(dateISO) {

    const date = new Date(dateISO);

    if (isNaN(date.getTime())) {
        return "-";
    }

    return date.toLocaleTimeString(
        "fr-FR",
        {
            hour: "2-digit",
            minute: "2-digit"
        }
    );

}

function afficherClassement() {

    const classement = {};

    const filtre =
        document.getElementById(
            "filtreClassement"
        )?.value || "tout";

    const dateDebut =
        document.getElementById(
            "dateDebutClassement"
        )?.value || "2026-08-01";
    
    (window.pronosTousLesJoueurs || []).forEach(prono => {

        const match = Object
            .values(window.matchesParCompetition)
            .flat()
            .find(m => m.id === prono.matchId);

        if (!match) {
            return;
        }

        if (filtre === "tout") {
            if (
                match.competition !== "top14" &&
                match.competition !== "prod2"
            ) {
                return;
            }
        
        } else if (
            match.competition !== filtre
        ) {
            return;
        }
        
        if (
            !match.date ||
            match.date < dateDebut
        ) {
            return;
        }
        
        if (
            match.statut !== "encours" &&
            match.statut !== "termine"
        ) {
            return;
        }

        if (
            match.scoreDom === null ||
            match.scoreDom === undefined ||
            match.scoreExt === null ||
            match.scoreExt === undefined
        ) {
            return;
        }

        const uid = prono.uid;

        if (!classement[uid]) {
            classement[uid] = {
                uid: uid,
                joueur: prono.joueur,
                paris: 0,
                scoreExact: 0,
                scoreJuste: 0,
                bonVainqueur: 0,
                points: 0
            };
        }

        classement[uid].paris++;

        const resultatCalcul =
            calculerPoints(
                match.scoreDom,
                match.scoreExt,
                prono.domicile,
                prono.exterieur
            );

        classement[uid].points +=
            resultatCalcul.points;

        classement[uid].scoreExact +=
            resultatCalcul.scoreExact;

        classement[uid].scoreJuste +=
            resultatCalcul.bonusProximite;

        classement[uid].bonVainqueur +=
            resultatCalcul.bonVainqueur;

    });

    const rankingDiv =
        document.getElementById("ranking-list");

    rankingDiv.innerHTML = "";

    const lignes =
        Object.values(classement)
            .sort(
                (a, b) =>
                b.points - a.points
            );

    rankingDiv.innerHTML = `
        <table class="classementTable">
            <thead>
                <tr>
                    <th>Joueur</th>
                    <th>Paris</th>
                    <th>Scores piles-poils</th>
                    <th>Scores justes/exacts</th>
                    <th>% Victoire</th>
                    <th>Points</th>
                </tr>
            </thead>
            <tbody>
                ${lignes.map(stats => {

                    const pourcentage =
                        stats.paris > 0
                            ? (
                                stats.bonVainqueur
                                /
                                stats.paris
                                * 100
                              ).toFixed(0)
                            : 0;

                    return `
                        <tr>
                            <td>
                                <div class="joueurClassement">
                            
                                    <img
                                        src="photos/${stats.uid}.jpg"
                                        class="photoJoueur"
                                        alt=""
                                        onerror="this.style.display='none'">
                            
                                    <span>
                                        ${stats.joueur}
                                    </span>
                            
                                </div>
                            </td>
                            <td>${stats.paris}</td>
                            <td>${stats.scoreExact}</td>
                            <td>${stats.scoreJuste}</td>
                            <td>${pourcentage}%</td>
                            <td>${stats.points}</td>
                        </tr>
                    `;
                }).join("")}
            </tbody>
        </table>
    `;
}

function obtenirNomJournee(competition, journee) {

    const nbJournees =
        competition === "top14"
            ? 26
            : competition === "prod2"
            ? 30
            : 5;

    if (journee <= nbJournees) {
        return "Journée " + journee;
    }

    const phasesFinales =
        competition === "prod2"
            ? [
                "Barrages",
                "Demi-Finale",
                "Access Match",
                "Finale"
            ]
            : [
                "Barrages",
                "Access Match",
                "Demi-Finale",
                "Finale"
            ];

    return phasesFinales[
        journee - nbJournees - 1
    ] || "Journée inconnue";
}

function trouverJourneeCourante(competition) {

    const matchs =
        window.matchesParCompetition[
            competition
        ] || [];

    const journees =
        [...new Set(
            matchs.map(m => m.journee)
        )].sort((a, b) => a - b);

    for (const journee of journees) {

        const matchsJournee =
            matchs.filter(
                m => m.journee === journee
            );

        const tousTermines =
            matchsJournee.every(
                m => m.statut === "termine"
            );

        if (!tousTermines) {
            return journee;
        }
    }

    return journees[
        journees.length - 1
    ] || 1;
}

function afficherMatchs(competition, journee) {

    document.getElementById(
        "journeeTitre"
    ).textContent =
        obtenirNomJournee(
            competition,
            journee
        );

    matchesDiv.innerHTML = "";

    const matchsCompetition =
        window.matchesParCompetition[competition] || [];

    const matchsJournee =
        matchsCompetition
            .filter(m => m.journee === journee)
            .sort((a, b) =>
                new Date(construireDateISO(a))
                - new Date(construireDateISO(b))
            );

    if (matchsJournee.length === 0) {

        const nbJournees =
            competition === "top14"
                ? 26
                : competition === "prod2"
                ? 30
                : 5;
    
        if (journee > nbJournees) {
    
            matchesDiv.innerHTML = `
                <div class="match phaseFinaleAttente">
    
                    <div class="phaseFinaleIcone">
                        🏆
                    </div>
    
                    <h3>
                        ${obtenirNomJournee(
                            competition,
                            journee
                        )}
                    </h3>
    
                    <p>
                        Rencontres à déterminer
                    </p>
    
                </div>
            `;
    
        } else {
    
            matchesDiv.innerHTML = `
                <p>
                    Aucun match disponible.
                </p>
            `;
    
        }
    
        return;
    }

    
    matchsJournee.forEach(match => {
        let scoreDom = "";
        let scoreExt = "";
        let statutProno = "⚪";
        
        const uid = window.currentUser?.uid;

        if (uid) {
            const pronoSauve = (window.pronosTousLesJoueurs || [])
                .find(p => p.matchId === match.id && p.uid === uid);

            if (pronoSauve) {
                scoreDom = pronoSauve.domicile;
                scoreExt = pronoSauve.exterieur;

                statutProno = "🟡";
            }
        }

        const scoreDomAffiche = match.scoreDom;
        const scoreExtAffiche = match.scoreExt;
        let classeResultat = "";
        let scoreDomDore = "";
        let scoreExtDore = "";

        if (
            ["termine", "encours"].includes(match.statut) &&
            scoreDom !== "" &&
            scoreExt !== ""
        ) {
        
            const resultatCalcul =
                calculerPoints(
                    match.scoreDom,
                    match.scoreExt,
                    scoreDom,
                    scoreExt
                );
        
            if (resultatCalcul.bonVainqueur) {
                classeResultat = "matchVert";
            }
        
            if (
                resultatCalcul.bonVainqueur &&
                resultatCalcul.bonusProximite
            ) {
                classeResultat = "matchVertFonce";
            }
        
            if (
                resultatCalcul.bonVainqueur &&
                Number(scoreDom)
                ===
                match.scoreDom
            ) {
                scoreDomDore = "scoreDore";
            }
        
            if (
                resultatCalcul.bonVainqueur &&
                Number(scoreExt)
                ===
                match.scoreExt
            ) {
                scoreExtDore = "scoreDore";
            }
        
        }
        
        const dateISO = construireDateISO(match);
        const maintenant = new Date();
        const matchCommence =
            match.statut === "encours"
            ||
            match.statut === "termine"
            ||
            (
                dateISO &&
                new Date(dateISO) <= maintenant
            );
       if (
            matchCommence &&
            statutProno !== "✅"
        ) {
        
            statutProno = "🔒";
        
        }
        
        matchesDiv.innerHTML += `
        
         <div class="match ${classeResultat} ${competition === "6nations" ? "match6Nations" : ""}">
    
            <div class="grilleMatch">

                <div class="equipe">

                    <img
                        class="logoEquipe"
                        src="${match.logoDom}"
                        alt="${match.domicile}">
                
                    <span>
                        ${match.domicile}
                    </span>
                
                </div>
            
                <div class="separateur">
                    -
                </div>

                <div class="equipe">
               
                    <span>
                        ${match.exterieur}
                    </span>

                    <img
                        class="logoEquipe"
                        src="${match.logoExt}"
                        alt="${match.exterieur}">
                
                </div>

                <div class="infosDroite">

                    📅 ${dateISO ? formaterDate(dateISO) : "?"}
                
                </div>

                <div class="score ${scoreDomDore}">
                    ${scoreDomAffiche ?? 0}
                </div>
            
                <div class="separateur">
                    -
                </div>
            
                <div class="score ${scoreExtDore}">
                    ${scoreExtAffiche ?? 0}
                </div>

                <div class="infosDroite">

                    🕒 ${dateISO ? formaterHeure(dateISO) : "?"}
                
                </div>

                <div class="prono">
                    <input
                        type="number"
                        min="0"
                        value="${scoreDom}"
                        placeholder="0"
                        id="dom-${match.id}"
                        onchange="enregistrerProno('${match.id}')"
                        ${matchCommence ? "disabled" : ""}>
                </div>
            
                <div class="etatPronoCentre">
                    <span
                        class="etatProno"
                        id="etat-${match.id}">
                        ${statutProno}
                    </span>
                </div>
            
                <div class="prono">
                    <input
                        type="number"
                        min="0"
                        value="${scoreExt}"
                        placeholder="0"
                        id="ext-${match.id}"
                        onchange="enregistrerProno('${match.id}')"
                        ${matchCommence ? "disabled" : ""}>
                </div>

                <div class="infosDroite statut ${match.statut}">

                    ${
                        match.statut === "avenir"
                            ? "⚪ À venir"
                            : match.statut === "encours"
                            ? "🟠 En cours"
                            : "🟢 Terminé"
                    }
                
                    <button
                        class="btnTendance"
                        onclick="ouvrirTendance('${match.id}')">
                
                        📊
                
                    </button>
                
                </div>
            </div>

        </div>

        `;
    });
}

function ouvrirTendance(matchId) {

    const match = Object
        .values(window.matchesParCompetition)
        .flat()
        .find(m => m.id === matchId);

    if (!match) {
        return;
    }

    const derniereConfrontation = Object
        .values(window.matchesParCompetition)
        .flat()
        .filter(m =>
    
            m.competition === match.competition
    
            &&
    
            m.saison === match.saison
    
            &&
    
            m.statut === "termine"
    
            &&
    
            String(m.id) !== String(match.id)
    
            &&
    
            (
                (
                    m.domicile === match.domicile
                    &&
                    m.exterieur === match.exterieur
                )
                ||
                (
                    m.domicile === match.exterieur
                    &&
                    m.exterieur === match.domicile
                )
            )
    
            &&
    
            m.date < match.date
    
            &&
    
            m.scoreDom != null
    
            &&
    
            m.scoreExt != null
    
        )
        .sort((a, b) =>
            new Date(construireDateISO(b))
            -
            new Date(construireDateISO(a))
        )[0] || null;
    
    const matchsDomicile = Object
        .values(window.matchesParCompetition)
        .flat()
        .filter(m =>

            m.statut === "termine"

            &&

            m.competition === match.competition
            
            &&
            
            m.saison === match.saison
            
            &&
            
            m.date < match.date

            &&

            (
                m.domicile === match.domicile
                ||
                m.exterieur === match.domicile
            )

            &&

            m.id !== match.id

        )
        .sort(
            (a, b) =>
                new Date(construireDateISO(b))
                -
                new Date(construireDateISO(a))
        )
        .slice(0, 5);

    const matchsExterieur = Object
        .values(window.matchesParCompetition)
        .flat()
        .filter(m =>

            m.statut === "termine"

            &&

            m.competition === match.competition
            
            &&
            
            m.saison === match.saison
            
            &&
            
            m.date < match.date

            &&
            
            (
                m.domicile === match.exterieur
                ||
                m.exterieur === match.exterieur
            )

            &&

            m.id !== match.id

        )
        .sort(
            (a, b) =>
                new Date(construireDateISO(b))
                -
                new Date(construireDateISO(a))
        )
        .slice(0, 5);

    function genererTableau(matchs, equipe) {

        const rangEquipe =
            window.classements?.[
                competitionCourante
            ]?.[
                equipe
            ];

        const titreEquipe =
            rangEquipe
                ? `${equipe} (#${rangEquipe})`
                : equipe;

        const matchEquipe =
            Object
                .values(window.matchesParCompetition)
                .flat()
                .find(m =>

                    m.domicile === equipe
                    ||
                    m.exterieur === equipe

                );

        const logoEquipe =
            matchEquipe
                ? (
                    matchEquipe.domicile === equipe
                        ? matchEquipe.logoDom
                        : matchEquipe.logoExt
                )
                : "";

        const prochains = Object
            .values(window.matchesParCompetition)
            .flat()
            .filter(m => {
        
                const memeEquipe =
                    m.domicile === equipe
                    ||
                    m.exterieur === equipe;
        
                return (
                    memeEquipe
                    &&
                    m.id !== match.id
                );
        
            })
            .sort(
                (a,b) =>
                    new Date(construireDateISO(a))
                    -
                    new Date(construireDateISO(b))
            );
        
        const indexMatchActuel =
            prochains.findIndex(
                m =>
                    new Date(construireDateISO(m))
                    >
                    new Date(construireDateISO(match))
            );        

        const prochainsAffiches =
            indexMatchActuel >= 0
                ? prochains.slice(indexMatchActuel, indexMatchActuel + 2)
                : [];


        let html = `

            <h3 class="titreEquipeTendance">

                <img
                    src="${logoEquipe}"
                    class="logoTendance"
                    alt="${equipe}">

                <span>
                    ${titreEquipe}
                </span>

            </h3>

            <div class="prochainsMatchs">

                <strong>
                    Prochains matchs
                </strong>

                ${prochainsAffiches.map(p => {

                    const domicile =
                        p.domicile === equipe;
                
                    const adversaire =
                        domicile
                            ? p.exterieur
                            : p.domicile;
                
                    const rangAdversaire =
                        window.classements?.[
                            competitionCourante
                        ]?.[
                            adversaire
                        ];

                    const logoAdversaire =
                        domicile
                            ? p.logoExt
                            : p.logoDom;
                    
                    return `
                
                        <div class="ligneProchainMatch">
                        
                            📅
                            ${formaterDate(
                                construireDateISO(p)
                            )}
                        
                            ${
                                domicile
                                    ? "🏠"
                                    : "✈️"
                            }
                        
                            <img
                                src="${logoAdversaire}"
                                class="logoPetit">
                        
                            ${adversaire}
                        
                            ${
                                rangAdversaire
                                    ? `(#${rangAdversaire})`
                                    : ""
                            }
                        
                        </div>
                
                    `;
                
                }).join("")}

            </div>

            <table class="tableTendance">

                <thead>

                    <tr>

                        <th>Date</th>
                        <th>Lieu</th>
                        <th>Adversaire</th>
                        <th>Score</th>
                        <th>Résultat</th>

                    </tr>

                </thead>

                <tbody>
        `;

        matchs.forEach(m => {

            const domicile =
                m.domicile === equipe;

            const lieu =
                domicile ? "🏠" : "✈️";

            const adversaire =
                domicile
                    ? m.exterieur
                    : m.domicile;
            const logoAdversaire =
                domicile
                    ? m.logoExt
                    : m.logoDom;
            
            const scoreEquipe =
                domicile
                    ? m.scoreDom
                    : m.scoreExt;

            const scoreAdverse =
                domicile
                    ? m.scoreExt
                    : m.scoreDom;

            let resultat = "";
            let classe = "";

            if (scoreEquipe > scoreAdverse) {

                resultat = "V";
                classe = "resultatV";

            } else if (
                scoreEquipe < scoreAdverse
            ) {

                resultat = "D";
                classe = "resultatD";

            } else {

                resultat = "N";
                classe = "resultatN";

            }

            html += `

                <tr>

                    <td>
                        ${formaterDate(
                            construireDateISO(m)
                        )}
                    </td>

                    <td>${lieu}</td>

                    <td>

                        <img
                            src="${logoAdversaire}"
                            class="logoPetit">
                    
                        ${adversaire}
                    
                    </td>

                    <td>

                        ${
                            domicile
                                ? `<strong>${scoreEquipe}</strong> - ${scoreAdverse}`
                                : `${scoreAdverse} - <strong>${scoreEquipe}</strong>`
                        }

                    </td>

                    <td class="${classe}">
                        ${resultat}
                    </td>

                </tr>

            `;
        });
        
        html += `

                </tbody>

            </table>

        `;

        return html;
    }

    let html = "";

    if (derniereConfrontation) {
    
        const m = derniereConfrontation;
    
        const scoreDom = m.scoreDom;
        const scoreExt = m.scoreExt;
    
        let logoVainqueur = "";
        let resultat = "";
    
        if (scoreDom > scoreExt) {
    
            logoVainqueur = m.logoDom;
    
        } else if (scoreExt > scoreDom) {
    
            logoVainqueur = m.logoExt;
    
        } else {
    
            resultat = "N";
    
        }
    
        html += `
    
            <div class="blocConfrontation">
    
                <h3 class="titreConfrontationDirecte">
                    ⚔️ Dernière confrontation directe
                </h3>
    
                <table class="tableTendance tableConfrontation">
    
                    <thead>
    
                        <tr>
                            <th>Date</th>
                            <th>Lieu</th>
                            <th>Match</th>
                            <th>Score</th>
                            <th>Résultat</th>
                        </tr>
    
                    </thead>
    
                    <tbody>
    
                        <tr>
    
                            <td>
                                ${formaterDate(
                                    construireDateISO(m)
                                )}
                            </td>
    
                            <td>
    
                                <img
                                    src="${m.logoDom}"
                                    class="logoVainqueur"
                                    alt="${m.domicile}"
                                    title="Domicile : ${m.domicile}">
    
                            </td>
    
                            <td>
    
                                <div class="equipesConfrontation">
    
                                    <img
                                        src="${m.logoDom}"
                                        class="logoPetit"
                                        alt="">
    
                                    <span>
                                        ${m.domicile}
                                    </span>
    
                                    <strong>-</strong>
    
                                    <span>
                                        ${m.exterieur}
                                    </span>

                                    <img
                                        src="${m.logoExt}"
                                        class="logoPetit"
                                        alt="">
                                        
                                </div>
    
                            </td>
    
                            <td>
    
                                <strong>
                                    ${scoreDom} - ${scoreExt}
                                </strong>
    
                            </td>
    
                            <td>
    
                                ${
                                    logoVainqueur
                                        ? `
                                            <img
                                                src="${logoVainqueur}"
                                                class="logoVainqueur"
                                                alt="Vainqueur"
                                                title="${
                                                    scoreDom > scoreExt
                                                        ? m.domicile
                                                        : m.exterieur
                                                }">
                                          `
                                        : `
                                            <span class="resultatN">
                                                ${resultat}
                                            </span>
                                          `
                                }
    
                            </td>
    
                        </tr>
    
                    </tbody>
    
                </table>
    
            </div>
    
        `;
    }

    html += genererTableau(
        matchsDomicile,
        match.domicile
    );

    html += "<br>";

    html += genererTableau(
        matchsExterieur,
        match.exterieur
    );

    document.getElementById(
        "contenuPopupTendance"
    ).innerHTML =
        html;

    document.getElementById(
        "popupTendance"
    ).style.display =
        "block";
}

document
    .getElementById(
        "fermerPopupTendance"
    )
    .addEventListener(
        "click",
        () => {

            document
                .getElementById(
                    "popupTendance"
                )
                .style.display =
                "none";

        }
    );

selectChampionnat.addEventListener(
    "change",
    () => {

        competitionCourante =
            selectChampionnat.value;

        journeeCourante =
            trouverJourneeCourante(
                competitionCourante
            );

        afficherMatchs(
            competitionCourante,
            journeeCourante
        );

    }
);

async function enregistrerProno(matchId) {

    const domicile =
        document.getElementById(`dom-${matchId}`).value;

    const exterieur =
        document.getElementById(`ext-${matchId}`).value;

    if (!window.currentUser) {
        alert("Connecte-toi avec Google");
        return;
    }

    try {
        await window.enregistrerPronoFirestore(matchId, domicile, exterieur);
        const icone =
            document.getElementById(
                    `etat-${matchId}`
                );
            
        if (icone) {
        
            icone.textContent = "✅";
        
            setTimeout(() => {
        
                icone.textContent = "🟡";
        
            }, 2000);
        
        }
    } catch (erreur) {
        console.error("Erreur lors de l'enregistrement du pronostic :", erreur);
    }

}

function exporterCSV() {

    const lignes = [];

    lignes.push([
        "joueur",
        "idmatch",
        "equipeDom",
        "equipeExt",
        "date",
        "journee",
        "saison",
        "competition",
        "scoreDom",
        "scoreExt",
        "pronoDom",
        "pronoExt",
        "bonVainqueur",
        "scoreExact",
        "bonusProximite",
        "points"
    ]);

    (window.pronosTousLesJoueurs || [])
        .forEach(prono => {

            const match = Object
                .values(
                    window.matchesParCompetition
                )
                .flat()
                .find(
                    m => m.id === prono.matchId
                );

            if (!match) {
                return;
            }

            if (
                match.statut !== "termine"
            ) {
                return;
            }

            const resultat =
                calculerPoints(
                    match.scoreDom,
                    match.scoreExt,
                    prono.domicile,
                    prono.exterieur
                );

            lignes.push([
                prono.joueur,
                match.id,
                match.domicile,
                match.exterieur,
                match.date,
                match.journee,
                match.saison,
                match.competition,
                match.scoreDom,
                match.scoreExt,
                prono.domicile,
                prono.exterieur,
                resultat.bonVainqueur,
                resultat.scoreExact,
                resultat.bonusProximite,
                resultat.points
            ]);

        });

    const contenu =
        lignes
            .map(
                ligne => ligne.join(";")
            )
            .join("\n");

    const blob = new Blob(
        [contenu],
        {
            type:
                "text/csv;charset=utf-8;"
        }
    );

    const url =
        URL.createObjectURL(blob);

    const lien =
        document.createElement("a");

    lien.href = url;

    lien.download =
        "pronostics_top14.csv";

    document.body.appendChild(lien);

    lien.click();

    document.body.removeChild(lien);

    URL.revokeObjectURL(url);
}

function preparerMailPronostics() {

    const matchs =
        (window.matchesParCompetition[
            competitionCourante
        ] || [])
        .filter(
            m => m.journee === journeeCourante
        );

    let corps = "";

    corps +=
        `${competitionCourante.toUpperCase()} - Journée ${journeeCourante}\n\n`;

    matchs.forEach(match => {

        corps +=
            `${match.domicile} - ${match.exterieur}\n`;

        const pronos =
            (window.pronosTousLesJoueurs || [])
            .filter(
                p => p.matchId === match.id
            );

        if (pronos.length === 0) {

            corps +=
                "Aucun pronostic\n";

        } else {

            pronos.forEach(prono => {

                corps +=
                    `${prono.joueur} : `
                    + `${prono.domicile}-${prono.exterieur}\n`;

            });

        }

        corps += "\n";

    });

    const sujet =
        encodeURIComponent(
            `${competitionCourante.toUpperCase()} - Journée ${journeeCourante}`
        );

    const contenu =
        encodeURIComponent(corps);

    window.location.href =
        `mailto:?subject=${sujet}&body=${contenu}`;
}

document
    .getElementById("mailBtn")
    .addEventListener(
        "click",
        preparerMailPronostics
    );

document
    .getElementById(
        "exportCsvBtn"
    )
    .addEventListener(
        "click",
        exporterCSV
    );

document
    .getElementById("loginBtn")
    .addEventListener(
        "click",
        () => {

            loginGoogle();

        }
    );

document
.getElementById("journeeSuivante")
.addEventListener("click", () => {

    const derniereJournee =
        competitionCourante === "top14"
            ? 30
            : competitionCourante === "prod2"
            ? 34
            : 5;

    if (journeeCourante >= derniereJournee) {
        return;
    }

    journeeCourante++;

    afficherMatchs(
        competitionCourante,
        journeeCourante
    );

});

document
.getElementById("journeePrecedente")
.addEventListener("click", () => {

    if (journeeCourante > 1) {

        journeeCourante--;

    }

    afficherMatchs(
        competitionCourante,
        journeeCourante
    );

});

journeeCourante =
    trouverJourneeCourante(
        competitionCourante
    );

afficherMatchs(
    competitionCourante,
    journeeCourante
);
afficherClassement();

document
    .getElementById("filtreClassement")
    .addEventListener("change", () => {

        afficherClassement();

    });

document
    .getElementById("dateDebutClassement")
    .addEventListener("change", () => {

        afficherClassement();

    });

window.enregistrerProno = enregistrerProno;
window.ouvrirTendance = ouvrirTendance;
window.rafraichirAffichage = function () {
    journeeCourante =
        trouverJourneeCourante(
            competitionCourante
        );
    
    afficherMatchs(
        competitionCourante,
        journeeCourante
    );
    afficherClassement();
};
