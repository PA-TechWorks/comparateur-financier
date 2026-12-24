"""Affichage d'une analyse, commun aux entreprises publiques, aux FEC et à l'exemple."""
import altair as alt
import pandas as pd
import streamlit as st

from .analyse import (
    alertes,
    ancien_naf,
    exercice_precedent,
    export_csv,
    nombre,
    position,
    rang,
    signal,
    synthese,
    texte_brut,
)
from .donnees import quantiles
from .ratios import RATIOS

TYPES = {"C": "comptes complets", "S": "comptes simplifiés", "K": "comptes consolidés", "FEC": "calculé depuis le FEC"}
COULEURS = {"favorable": "background-color: #e2edfb; color: #1c4f8f",
            "à surveiller": "background-color: #fdecd8; color: #8a3b0b",
            "à vérifier": "background-color: #eef0f3; color: #4a5560",
            "non interprétable": "background-color: #eef0f3; color: #4a5560"}
ENCRE, GRILLE = "#4a5560", "#e7e7e7"


def fr(x, unite="", dec=1):
    if x is None:
        return "n.d."
    return f"{x:,.{dec}f}".replace(",", "\u202f").replace(".", ",") + (f"\u00a0{unite}" if unite else "")


def date_fr(iso):
    return "/".join(reversed(iso[:10].split("-")))


def euros(x):
    if x is None:
        return "n.d."
    for seuil, u in ((1e9, "Md€"), (1e6, "M€"), (1e3, "k€")):
        if abs(x) >= seuil:
            return fr(x / seuil, u)
    return fr(x, "€", 0)


def ecart(actuel, avant, relatif=False):
    """Variation sur un an, prête à afficher ; None si elle n'est pas calculable."""
    if actuel is None or avant is None or (relatif and avant <= 0):
        return None
    texte = fr(100 * (actuel - avant) / avant, "%") if relatif else euros(actuel - avant)
    return ("" if texte.startswith("-") else "+") + texte + " sur un an"


def montants(bilan):
    """CA, EBE et résultat net. Un compte de résultat confidentiel est noté 0 dans la source."""
    ca, ebe, rn = (nombre(bilan.get(k)) for k in ("chiffre_d_affaires", "ebe", "resultat_net"))
    if not ca and str(bilan.get("confidentiality") or "Public").lower() != "public":
        return None, None, rn
    return ca, ebe, rn


def lignes_comparees(bilan, cohorte):
    lignes = []
    for cle, r in RATIOS.items():
        v, q = nombre(bilan.get(cle)), quantiles(cohorte, cle)
        if v is None or None in q:
            continue
        s = signal(cle, bilan, q, r.sens)
        lisible = s not in ("non interprétable", "à vérifier")
        lignes.append({"Ratio": r.libelle, "Entreprise": fr(v, r.unite), "Médiane du secteur": fr(q[2], r.unite),
                       "Position": position(v, q) if lisible else "—", "Signal": s, "Lecture": r.lecture,
                       "_rang": rang(v, q) if lisible else None})
    return lignes


def graphique_positions(lignes):
    """Un point par ratio, sur une échelle commune : la place parmi les entreprises du secteur."""
    df = pd.DataFrame([x for x in lignes if x["_rang"] is not None])
    if df.empty:
        return
    signaux, ordre = ["favorable", "à surveiller", "neutre"], list(df["Ratio"])
    y = alt.Y("Ratio:N", sort=ordre, title=None,
              axis=alt.Axis(labelLimit=220, ticks=False, domain=False, labelColor=ENCRE))
    x = alt.X("_rang:Q", scale=alt.Scale(domain=[0, 100]), title="Place dans le secteur",
              axis=alt.Axis(values=[10, 25, 50, 75, 90], gridColor=GRILLE, domain=False, ticks=False, labelColor=ENCRE,
                            titleColor=ENCRE, labelExpr="{'10':'10 % bas','25':'quart bas','50':'médiane',"
                                                        "'75':'quart haut','90':'10 % hauts'}[datum.label]"))
    bande = alt.Chart(df).mark_bar(color="#eef0f3", size=18).encode(y=y, x=alt.datum(25), x2=alt.datum(75))
    mediane = alt.Chart(df).mark_tick(color="#8a94a0", size=18, thickness=2).encode(y=y, x=alt.datum(50))
    points = alt.Chart(df).mark_point(size=150, filled=True, opacity=1, stroke="white", strokeWidth=1).encode(
        x=x, y=y, tooltip=["Ratio", "Entreprise", "Médiane du secteur", "Position", "Signal"],
        color=alt.Color("Signal:N", scale=alt.Scale(domain=signaux, range=["#2a78d6", "#c2540a", "#6b7683"]),
                        legend=alt.Legend(orient="top", title=None, labelColor=ENCRE, symbolSize=130)),
        shape=alt.Shape("Signal:N", scale=alt.Scale(domain=signaux, range=["triangle-up", "diamond", "circle"])))
    st.altair_chart((bande + mediane + points).properties(height=34 * len(df) + 70), width="stretch")
    st.caption("Bande grise : la moitié centrale du secteur. Trait : la médiane. "
               "À droite, la valeur est plus haute que chez les autres, "
               "ce qui n'est pas toujours mieux : la couleur et la forme donnent la lecture.")


def onglet_evolution(bilans, type_bilan, cle_widget):
    memes = [b for b in bilans if b.get("type_bilan") == type_bilan]
    lisibles = [k for k in RATIOS if not (k == "autonomie_financiere" and type_bilan == "S")]
    dispo = [k for k in lisibles if sum(nombre(b.get(k)) is not None for b in memes) >= 2]
    if not dispo:
        st.info("Il faut au moins deux exercices de même type pour tracer une évolution.")
        return
    cle = st.selectbox("Ratio à suivre", dispo, format_func=lambda k: RATIOS[k].libelle, key=f"evolution_{cle_widget}")
    r = RATIOS[cle]
    df = pd.DataFrame([{"Exercice": b["date_cloture_exercice"][:7], "Valeur": nombre(b.get(cle)),
                        "Affichage": fr(nombre(b.get(cle)), r.unite)} for b in memes])
    st.altair_chart(alt.Chart(df).mark_line(point=alt.OverlayMarkDef(size=80), color="#2a78d6", strokeWidth=2).encode(
        x=alt.X("Exercice:O", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Valeur:Q", title=r.libelle + (f" ({r.unite})" if r.unite else ""), scale=alt.Scale(zero=False),
                axis=alt.Axis(gridColor=GRILLE)),
        tooltip=["Exercice", alt.Tooltip("Affichage", title=r.libelle)]).properties(height=280), width="stretch")
    st.caption(r.lecture)


def tableau_ratios(lignes):
    tableau = pd.DataFrame(lignes)
    affiche = tableau.style.map(lambda s: COULEURS.get(s, ""), subset=["Signal"]) if "Signal" in tableau else tableau
    st.dataframe(affiche, hide_index=True, width="stretch",
                 height=35 * (len(tableau) + 1) + 3)  # toutes les lignes, sans défilement


def vigilance(messages):
    if messages:
        titre = "Point de vigilance" if len(messages) == 1 else f"{len(messages)} points de vigilance"
        st.warning(f"**{titre}**\n\n" + "\n".join(f"- {m}" for m in messages))


def analyse(ent, base_secteurs, source, cle_widget, controles=None):
    """Affiche l'analyse complète d'une entreprise : {'nom', 'naf', 'bilans'}, plus l'identifiant d'export."""
    bilans = ent["bilans"]
    gauche, droite = st.columns([3, 2], vertical_alignment="bottom")
    gauche.header(texte_brut(ent["nom"]))
    i = droite.selectbox("Exercice", range(len(bilans)), key=f"exercice_{cle_widget}", format_func=lambda n:
                     f"{date_fr(bilans[n]['date_cloture_exercice'])}, "
                     f"{TYPES.get(str(bilans[n].get('type_bilan')).upper(), 'type inconnu')}")
    bilan = bilans[i]
    annee = int(bilan["date_cloture_exercice"][:4])
    ca = nombre(bilan.get("ca_annuel", bilan.get("chiffre_d_affaires")))

    precedent = exercice_precedent(bilans, bilan)
    if precedent and precedent.get("mois") != bilan.get("mois"):
        precedent = None  # durées différentes : la variation n'aurait pas de sens
    avant = montants(precedent) if precedent else (None, None, None)
    titres = ("Chiffre d'affaires", "EBE", "Résultat net")
    for n, (colonne, titre) in enumerate(zip(st.columns(3), titres, strict=True)):
        colonne.metric(titre, euros(montants(bilan)[n]), ecart(montants(bilan)[n], avant[n], relatif=n == 0))

    messages = (controles or {}).get(bilan["date_cloture_exercice"], []) + alertes(bilan)
    cohorte = base_secteurs.cohorte(ent["naf"], ca, annee) if base_secteurs else None
    if cohorte:
        ancien, precis = ancien_naf(ent["naf"])
        if ancien != ent["naf"]:
            messages.append(f"Le code NAF 2025 {ent['naf']} est ramené à l'ancien code {ancien}, celui des données "
                            "sectorielles." + ("" if precis else " Le secteur comparé est plus large."))
        if cohorte["tranche"] == "toutes tailles":
            messages.append("Comparaison avec toutes les tailles d'entreprise, faute de groupe de même taille.")
        if cohorte["annee"] != annee:
            messages.append(f"Les données sectorielles datent de {cohorte['annee']}, les comptes de {annee}.")
    vigilance(messages)

    lignes = lignes_comparees(bilan, cohorte) if cohorte else []
    if not lignes:
        if base_secteurs and ent["naf"]:
            st.info(f"Aucun groupe comparable pour le code NAF {ent['naf']} et cette taille.")
        seuls = [{"Ratio": r.libelle, "Entreprise": fr(nombre(bilan.get(k)), r.unite), "Lecture": r.lecture}
                 for k, r in RATIOS.items() if nombre(bilan.get(k)) is not None]
        ratios, evolution = st.tabs(["Ratios", "Évolution"])
        with ratios:
            if seuls:
                st.subheader("Ratios de l'entreprise")
                tableau_ratios(seuls)
            else:
                st.info("Aucun ratio disponible pour cet exercice.")
        with evolution:
            onglet_evolution(bilans, bilan.get("type_bilan"), cle_widget)
        return

    st.caption(f"Groupe de comparaison : NAF {cohorte['code']}, CA {cohorte['tranche']}, exercice {cohorte['annee']}"
               + (f", {cohorte['taille']:.0f} bilans." if cohorte["taille"] else "."))
    resume, ratios, evolution = st.tabs(["Synthèse", "Tous les ratios", "Évolution"])
    visibles = [{k: v for k, v in x.items() if not k.startswith("_")} for x in lignes]
    with resume:
        surveiller, favorables = synthese(lignes)
        g, d = st.columns(2)
        g.markdown("**À surveiller**\n\n" + ("\n".join(f"- {t}" for t in surveiller)
                                             or "Aucun écart défavorable marqué."))
        d.markdown("**Points favorables**\n\n" + ("\n".join(f"- {t}" for t in favorables)
                                                  or "Aucun écart favorable marqué."))
        graphique_positions(lignes)
    with ratios:
        tableau_ratios(visibles)
        st.download_button("Exporter pour Excel (CSV)", export_csv(
            {"Entreprise": ent["nom"], "Exercice": bilan["date_cloture_exercice"],
             "Groupe de comparaison": f"NAF {cohorte['code']}, CA {cohorte['tranche']}, {cohorte['annee']}",
             "Source": source, **{f"Attention {n}": m for n, m in enumerate(messages, 1)}}, visibles),
            file_name=f"comparaison_{ent['identifiant']}_{annee}.csv", mime="text/csv", key=f"export_{cle_widget}")
    with evolution:
        onglet_evolution(bilans, bilan.get("type_bilan"), cle_widget)


def comparer_dossiers(dossiers):
    """Dernier exercice de chaque dossier, côte à côte."""
    derniers = {d["nom"]: d["bilans"][0] for d in dossiers}
    lignes = [{"": "Clôture", **{n: date_fr(b["date_cloture_exercice"]) for n, b in derniers.items()}}]
    for titre, cle in (("Chiffre d'affaires", "chiffre_d_affaires"), ("EBE", "ebe"), ("Résultat net", "resultat_net")):
        lignes.append({"": titre, **{n: euros(nombre(b.get(cle))) for n, b in derniers.items()}})
    for cle, r in RATIOS.items():
        lignes.append({"": r.libelle, **{n: fr(nombre(b.get(cle)), r.unite) for n, b in derniers.items()}})
    tableau_ratios(lignes)
