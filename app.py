"""Interface : streamlit run app.py"""
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from comparateur.affichage import analyse, comparer_dossiers, fr
from comparateur.analyse import lire_recherche
from comparateur.donnees import DonneesIndisponibles, Secteurs, charger_entreprise, fichier_secteurs, rechercher
from comparateur.fec import FecIllisible, lire_fec, regrouper
from demo.fec_fictif import exemples

st.set_page_config(page_title="Comparateur financier", page_icon="📊", layout="wide")
ENTREPRISE, FEC, EXEMPLE = "Une entreprise", "Mes fichiers FEC", "Exemple fictif"
AVERTISSEMENT = "Un écart au secteur est une question à creuser, pas un diagnostic."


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
    with tempfile.TemporaryDirectory() as d:  # données publiques uniquement, jamais un FEC
        chemin = Path(d) / "secteurs.csv"
        chemin.write_bytes(contenu)
        return Secteurs(chemin)


def base_secteurs(demo=False):
    """Données du secteur, ou import manuel si le service public est en panne."""
    try:
        return secteurs(demo)
    except DonneesIndisponibles as e:
        st.warning(f"{e} Les comptes restent consultables ci-dessous.")
    importe = st.file_uploader("Importer le fichier sectoriel (CSV)", type="csv", key="secteurs")
    st.caption("À télécharger sur [data.gouv.fr](https://www.data.gouv.fr/datasets/"
               "indicateurs-sectoriels-financiers-bce-inpi).")
    if importe:
        try:
            return secteurs_importes(importe.getvalue())
        except DonneesIndisponibles as e:
            st.error(str(e))
    return None


def titre(fiche):
    lieu = f", {fiche['commune']}" if fiche["commune"] else ""
    return f"{fiche['nom']}{lieu} ({fiche['siren']})" + (" - fermée" if fiche["fermee"] else "")


def page_entreprise():
    saisie = st.text_input("Nom ou SIREN de l'entreprise", placeholder="Ex. : Danone ou 552 032 534", max_chars=100)
    if not saisie:
        st.info("Saisissez un nom, un SIREN ou un numéro de TVA, puis appuyez sur Entrée. "
                f"Pour découvrir l'outil sans internet, choisissez «\u00a0{EXEMPLE}\u00a0».")
        return
    try:
        siren, nom = lire_recherche(saisie)
        fiches, total = recherche(siren or nom)
        if siren:
            fiches = [f for f in fiches if f["siren"] == siren]
        if not fiches:
            st.error("Entreprise introuvable. Vérifiez l'orthographe ou essayez avec le SIREN.")
            return
        fiche = fiches[0]
        if nom:
            fiche = st.selectbox("Entreprise", fiches, format_func=titre)
            if total > len(fiches):
                st.caption(f"{len(fiches)} résultats affichés sur {fr(total, dec=0)}. "
                           "Ajoutez la ville ou utilisez le SIREN pour préciser.")
        ent = entreprise(fiche["siren"], False, fiche)
    except (ValueError, DonneesIndisponibles) as e:
        st.error(str(e))
        return
    analyse({**ent, "identifiant": fiche["siren"]}, base_secteurs(), "Ratios INPI/BCE, Licence Ouverte 2.0",
            fiche["siren"])
    st.caption(f"Source : ratios INPI/BCE, Licence Ouverte 2.0. {AVERTISSEMENT}")


def page_exemple():
    fictives = {"000000018": "Boulangerie Exemple", "000000026": "Conseil Exemple"}
    siren = st.selectbox("Entreprise fictive", list(fictives), format_func=lambda s: fictives[s])
    analyse({**entreprise(siren, True), "identifiant": siren}, base_secteurs(demo=True), "Données fictives", siren)
    st.caption(f"Données entièrement fictives. {AVERTISSEMENT}")


def lire_fichiers(fichiers):
    """Lit chaque FEC une seule fois. Seuls les totaux par compte restent en mémoire, pour cette page."""
    deja_lus, lus, erreurs = st.session_state.get("fec_lus", {}), {}, []
    for n, (cle, nom, contenu) in enumerate(fichiers, 1):
        try:
            lus[cle] = deja_lus[cle] if cle in deja_lus else lire_fec(contenu(), nom)
        except FecIllisible as e:
            erreurs.append(f"Fichier n° {n} : {e}")
    st.session_state["fec_lus"] = lus  # les fichiers retirés sont oubliés
    return regrouper(lus.values()), erreurs


def oublier_fec():
    for cle in ("fec_lus", "fec_naf"):
        st.session_state.pop(cle, None)


def en_local():
    """Vrai si la page est ouverte sur l'ordinateur qui fait tourner l'application."""
    return urlparse(st.context.url or "http://localhost").hostname in {"localhost", "127.0.0.1", "::1"}


def page_fec():
    if not en_local():
        st.error("Analyse des FEC désactivée : l'application n'est pas ouverte sur votre propre ordinateur. "
                 "Un FEC contient des données confidentielles, ne le déposez pas sur un site.")
        return
    st.info("**Vos FEC restent sur cet ordinateur.** Ils sont lus en mémoire, sans envoi ni enregistrement. "
            "Les noms de tiers et les libellés ne sont pas utilisés. Fermez la page ou effacez les fichiers "
            "quand vous avez terminé.")
    fictifs = st.toggle("Essayer avec des FEC fictifs")
    serie = st.session_state.setdefault("fec_serie", 0)
    fichiers = []
    if fictifs:
        fichiers = [(nom, nom, lambda c=contenu: c) for nom, contenu in exemples()]
    else:
        deposes = st.file_uploader("Déposez un ou plusieurs FEC (plusieurs exercices ou plusieurs entreprises)",
                                   type=["txt", "csv"], accept_multiple_files=True, key=f"fec_{serie}")
        fichiers = [(f.file_id, f.name, f.getvalue) for f in deposes or []]
    if not fichiers:
        oublier_fec()
        return
    if not fictifs and st.button("Effacer mes fichiers"):
        oublier_fec()
        st.session_state["fec_serie"] = serie + 1
        st.rerun()

    with st.spinner("Lecture des FEC…"):
        dossiers, erreurs = lire_fichiers(fichiers)
    for e in erreurs:
        st.error(e)
    if not dossiers:
        return
    if any(d["siren"] for d in dossiers) and st.toggle(
            "Afficher les SIREN", help="Masqués par défaut, pour un écran partagé ou une capture."):
        st.caption(" ; ".join(f"{d['nom']} : {d['siren'] or 'SIREN absent'}" for d in dossiers))

    dossier = dossiers[0]
    gauche, droite = st.container(), None
    if len(dossiers) > 1:
        with st.expander(f"Comparer les {len(dossiers)} dossiers"):
            comparer_dossiers(dossiers)
        gauche, droite = st.columns(2)
        dossier = gauche.selectbox("Dossier à analyser", dossiers, format_func=lambda d: d["nom"])
    numero = dossiers.index(dossier) + 1
    cle = f"{serie}_{fictifs}_{dossier['siren'] or dossier['nom']}"  # retirer un fichier ne décale pas les saisies
    nafs = st.session_state.setdefault("fec_naf", {})  # garde la saisie en changeant de dossier
    naf = (droite or gauche).text_input(
        "Code NAF de ce dossier", placeholder="Ex. : 10.71C", max_chars=6, key=f"naf_{cle}",
        value=nafs.get(cle, ""),
        help="À saisir vous-même : le SIREN de votre client n'est envoyé à aucun service.")
    nafs[cle] = naf
    if not naf:
        st.caption("Sans code NAF, les ratios s'affichent sans comparaison au secteur.")
    analyse({"nom": dossier["nom"], "naf": naf.strip().upper(), "bilans": dossier["bilans"],
             "identifiant": f"dossier_{numero}"},
            base_secteurs() if naf else None, "Calculé depuis un FEC", f"fec_{cle}", dossier["controles"])
    st.caption("Ratios calculés depuis les soldes du FEC, avec les définitions INPI/BCE. De légers écarts avec la "
               f"liasse fiscale sont normaux. {AVERTISSEMENT}")


st.title("Comparateur financier")
st.write("Situez une entreprise française par rapport à son secteur : "
         "marge, endettement, liquidité, BFR, délais clients.")
mode = st.radio("Que voulez-vous analyser ?", (ENTREPRISE, FEC, EXEMPLE), horizontal=True)
if mode != FEC:
    oublier_fec()  # quitter la page oublie les FEC
{ENTREPRISE: page_entreprise, FEC: page_fec, EXEMPLE: page_exemple}[mode]()
