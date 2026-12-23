"""Interface : streamlit run app.py"""
import tempfile
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from comparateur.analyse import (
    alertes,
    ancien_naf,
    exercice_precedent,
    export_csv,
    lire_recherche,
    nombre,
    position,
    signal,
    synthese,
    texte_brut,
)
from comparateur.donnees import (
    DonneesIndisponibles,
    Secteurs,
    charger_entreprise,
    fichier_secteurs,
    quantiles,
    rechercher,
)
from comparateur.ratios import RATIOS

st.set_page_config(page_title="Comparateur financier", layout="wide")
TYPES = {"C": "comptes complets", "S": "comptes simplifiés", "K": "comptes consolidés"}


COULEURS = {"favorable": "background-color: #e3f1e6; color: #1d5c2e",
            "à surveiller": "background-color: #fdecd8; color: #8a3b0b",
            "à vérifier": "background-color: #eef0f3; color: #4a5560",
            "non interprétable": "background-color: #eef0f3; color: #4a5560"}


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


@st.cache_data(ttl=3600, show_spinner="Recherche des comptes…")
def entreprise(siren, demo, fiche=None):
    return charger_entreprise(siren, demo) if demo else charger_entreprise(siren, fiche=fiche)


@st.cache_data(ttl=3600, show_spinner="Recherche de l'entreprise…")
def recherche(texte):
    return rechercher(texte)


@st.cache_resource(show_spinner="Chargement des données sectorielles…")
def secteurs(demo):
    return Secteurs(fichier_secteurs(demo))


@st.cache_resource(show_spinner="Lecture du fichier…")
def secteurs_importes(contenu):
    with tempfile.TemporaryDirectory() as d:
        chemin = Path(d) / "secteurs.csv"
        chemin.write_bytes(contenu)
        return Secteurs(chemin)


def titre(fiche):
    lieu = f", {fiche['commune']}" if fiche["commune"] else ""
    return f"{fiche['nom']}{lieu} ({fiche['siren']})" + (" - fermée" if fiche["fermee"] else "")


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


def evolution(bilans, type_bilan):
    """Courbe d'un ratio sur les exercices de même type de comptes."""
    memes = [b for b in bilans if b.get("type_bilan") == type_bilan]
    lisibles = [k for k in RATIOS if not (k == "autonomie_financiere" and type_bilan == "S")]
    dispo = [k for k in lisibles if sum(nombre(b.get(k)) is not None for b in memes) >= 2]
    if not dispo:
        return
    st.subheader("Évolution")
    cle = st.selectbox("Ratio à suivre", dispo, format_func=lambda k: RATIOS[k].libelle)
    r = RATIOS[cle]
    df = pd.DataFrame([{"Exercice": b["date_cloture_exercice"][:7], "Valeur": nombre(b.get(cle))} for b in memes])
    st.altair_chart(alt.Chart(df).mark_line(point=alt.OverlayMarkDef(size=80), color="#33506e").encode(
        x=alt.X("Exercice:O", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Valeur:Q", title=r.libelle + (f" ({r.unite})" if r.unite else ""),
                scale=alt.Scale(zero=False))).properties(height=230), width="stretch")


st.title("Comparateur financier")
st.write("Situez une entreprise française par rapport à son secteur, à partir de ses comptes publics : "
         "marge, endettement, liquidité, BFR, délais clients.")

demo = st.toggle("Mode démo (données fictives, sans internet)", value=True,
                 help="Désactivez pour chercher une vraie entreprise.")
if demo:
    fictives = {"000000018": "Boulangerie Exemple", "000000026": "Conseil Exemple"}
    siren, fiche = st.selectbox("Entreprise fictive", list(fictives), format_func=lambda s: fictives[s]), None
else:
    saisie = st.text_input("Nom ou SIREN de l'entreprise", placeholder="Ex. : Danone ou 552 032 534", max_chars=100)
    if not saisie:
        st.info("Saisissez un nom ou un SIREN, puis appuyez sur Entrée.")
        st.stop()
    try:
        siren, nom = lire_recherche(saisie)
        fiches, total = recherche(siren or nom)
    except (ValueError, DonneesIndisponibles) as e:
        st.error(str(e))
        st.stop()
    if siren:
        fiches = [f for f in fiches if f["siren"] == siren]
    if not fiches:
        st.error("Entreprise introuvable. Vérifiez l'orthographe ou essayez avec le SIREN.")
        st.stop()
    fiche = fiches[0]
    if nom:
        fiche = st.selectbox("Entreprise", fiches, format_func=titre)
        if total > len(fiches):
            st.caption(f"{len(fiches)} résultats affichés sur {fr(total, dec=0)}. "
                       "Ajoutez la ville ou utilisez le SIREN pour préciser.")
    siren = fiche["siren"]

try:
    ent = entreprise(siren, demo, fiche)
except DonneesIndisponibles as e:
    st.error(str(e))
    st.stop()

bilans = ent["bilans"]
i = st.selectbox("Exercice", range(len(bilans)), format_func=lambda n:
                 f"{date_fr(bilans[n]['date_cloture_exercice'])}, "
                 f"{TYPES.get(str(bilans[n].get('type_bilan')).upper(), 'type inconnu')}")
bilan = bilans[i]
ca = nombre(bilan.get("chiffre_d_affaires"))

st.header(texte_brut(ent["nom"]))
a, b, c = st.columns(3)
precedent = exercice_precedent(bilans, bilan)
avant = montants(precedent) if precedent else (None, None, None)
for colonne, titre, valeur, passe in zip((a, b, c), ("Chiffre d'affaires", "EBE", "Résultat net"),
                                         montants(bilan), avant, strict=True):
    colonne.metric(titre, euros(valeur), ecart(valeur, passe, relatif=colonne is a))
for m in alertes(bilan):
    st.warning(m)

annee = int(bilan["date_cloture_exercice"][:4])
importe = None
try:
    base_sect = secteurs(demo)
except DonneesIndisponibles as e:
    st.warning(f"{e} Les comptes restent consultables ci-dessous.")
    importe = st.file_uploader("Importer le fichier sectoriel (CSV)", type="csv")
    st.caption("À télécharger sur [data.gouv.fr](https://www.data.gouv.fr/datasets/"
               "indicateurs-sectoriels-financiers-bce-inpi).")
    base_sect = None
    if importe:
        try:
            base_sect = secteurs_importes(importe.getvalue())
        except DonneesIndisponibles as e2:
            st.error(str(e2))

cohorte = base_sect.cohorte(ent["naf"], ca, annee) if base_sect else None
if cohorte is None:
    if base_sect:
        st.info(f"Aucun groupe comparable pour le code NAF {ent['naf'] or 'inconnu'} et cette taille.")
    seuls = [{"Ratio": r.libelle, "Entreprise": fr(nombre(bilan.get(k)), r.unite), "Lecture": r.lecture}
             for k, r in RATIOS.items() if nombre(bilan.get(k)) is not None]
    if seuls:
        st.subheader("Ratios de l'entreprise")
        st.dataframe(pd.DataFrame(seuls), hide_index=True, width="stretch")
    evolution(bilans, bilan.get("type_bilan"))
    st.stop()

st.subheader("Position dans le secteur")
st.caption(f"Groupe de comparaison : NAF {cohorte['code']}, CA {cohorte['tranche']}, "
           f"exercice {cohorte['annee']}"
           + (f", {cohorte['taille']:.0f} bilans." if cohorte["taille"] else "."))
ancien, precis = ancien_naf(ent["naf"])
if ancien != ent["naf"]:
    st.info(f"Le code NAF 2025 {ent['naf']} est ramené à l'ancien code {ancien}, celui des données sectorielles."
            + ("" if precis else " La correspondance est approximative : le secteur comparé est plus large."))
if cohorte["tranche"] == "toutes tailles":
    st.warning("Comparaison avec toutes les tailles d'entreprise du secteur, faute de groupe de même taille.")
if cohorte["annee"] != annee:
    st.warning(f"Les données sectorielles datent de {cohorte['annee']}, les comptes de {annee}.")

lignes = []
for cle, r in RATIOS.items():
    v, q = nombre(bilan.get(cle)), quantiles(cohorte, cle)
    if v is None or None in q:
        continue
    s = signal(cle, bilan, q, r.sens)
    lisible = s not in ("non interprétable", "à vérifier")
    lignes.append({"Ratio": r.libelle, "Entreprise": fr(v, r.unite), "Médiane du secteur": fr(q[2], r.unite),
                   "Position": position(v, q) if lisible else "—", "Signal": s, "Lecture": r.lecture,
                   "_v": v, "_q": q, "_u": r.unite})

if not lignes:
    st.info("Aucun ratio commun à l'entreprise et au secteur.")
    st.stop()

surveiller, favorables = synthese(lignes)
g, d = st.columns(2)
with g:
    st.markdown("**À surveiller**")
    st.markdown("\n".join(f"- {t}" for t in surveiller) or "Aucun écart défavorable marqué.")
with d:
    st.markdown("**Points favorables**")
    st.markdown("\n".join(f"- {t}" for t in favorables) or "Aucun écart favorable marqué.")

tableau = pd.DataFrame(lignes).drop(columns=["_v", "_q", "_u"])
st.dataframe(tableau.style.map(lambda s: COULEURS.get(s, ""), subset=["Signal"]), hide_index=True, width="stretch",
             height=35 * (len(tableau) + 1) + 3)  # toutes les lignes, sans défilement

st.download_button("Exporter pour Excel (CSV)", export_csv(
    {"Entreprise": ent["nom"], "SIREN": siren, "Exercice": bilan["date_cloture_exercice"],
     "Groupe de comparaison": f"NAF {cohorte['code']}, CA {cohorte['tranche']}, {cohorte['annee']}",
     "Source": "Données fictives" if demo else "Ratios INPI/BCE, Licence Ouverte 2.0",
     **{f"Attention {n}": m for n, m in enumerate(alertes(bilan), 1)}},
    [{k: v for k, v in x.items() if not k.startswith("_")} for x in lignes]),
    file_name=f"comparaison_{siren}_{annee}.csv", mime="text/csv")

choix = st.selectbox("Voir un ratio en détail", range(len(lignes)), format_func=lambda n: lignes[n]["Ratio"])
x = lignes[choix]
q = x["_q"]
axe = f"{x['Ratio']}" + (f" ({x['_u']})" if x["_u"] else "")
df = pd.DataFrame([{"q10": q[0], "q25": q[1], "q50": q[2], "q75": q[3], "q90": q[4], "v": x["_v"]}])
base = alt.Chart(df)
graphe = (base.mark_rule(color="#9aa5b1", size=3).encode(
              x=alt.X("q10:Q", title=axe, scale=alt.Scale(zero=False)), x2="q90:Q")
          + base.mark_bar(color="#c3d3e6", size=34).encode(x="q25:Q", x2="q75:Q")
          + base.mark_tick(color="#33506e", size=34, thickness=3).encode(x="q50:Q")
          + base.mark_point(color="#c2410c", size=190, filled=True, shape="diamond", opacity=1).encode(x="v:Q"))
st.altair_chart(graphe.properties(height=120), width="stretch")
st.caption("Losange : l'entreprise. Bande : la moitié centrale du secteur. Trait : la médiane. "
           "Ligne : du 10ᵉ au 90ᵉ percentile.")
evolution(bilans, bilan.get("type_bilan"))
st.caption("Source : ratios INPI/BCE, Licence Ouverte 2.0. Un écart au secteur est une question à "
           "creuser, pas un diagnostic." if not demo else
           "Données entièrement fictives. Un écart au secteur est une question à creuser, pas un diagnostic.")
