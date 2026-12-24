import ast
import subprocess
from pathlib import Path

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

from comparateur import donnees, fec
from comparateur.analyse import alertes, signal
from comparateur.fec import FecIllisible, bilan_depuis_fec, lire_fec, regrouper
from demo.fec_fictif import creer, exemples


def fictif(**options):
    nom, contenu = creer(**options)
    return lire_fec(contenu, nom)


def test_ratios_verifies_a_la_main():
    f = fictif()
    assert (f["siren"], f["cloture"], f["mois"], f["controles"]) == ("000000018", "2023-12-31", 12, [])
    attendu = {"chiffre_d_affaires": 400_000, "ebe": 40_000, "resultat_net": 28_000, "marge_ebe": 10,
               "resultat_courant_avant_impots_sur_ca": 7, "caf_sur_ca": 9.5,
               "autonomie_financiere": 41.919,      # 83 000 / 198 000
               "taux_d_endettement": 60.241,        # 50 000 / 83 000
               "ratio_de_liquidite": 196.923,       # 128 000 / 65 000
               "capacite_de_remboursement": 1.316,  # 50 000 / 38 000
               "poids_bfr_exploitation_sur_ca_jours": -18, "credit_clients_jours": 22.5,
               "rotation_des_stocks_jours": 13.5, "ratio_de_vetuste": 70}
    b = bilan_depuis_fec(f)
    assert {k: b[k] for k in attendu} == pytest.approx(attendu, abs=0.001)


def test_credit_clients_avec_la_tva_reelle():
    b = bilan_depuis_fec(fictif(taux_tva=0.055))
    assert b["credit_clients_jours"] == pytest.approx(360 * 30_000 / 422_000, abs=0.001)


@pytest.mark.parametrize("options", [{"separateur": "|"}, {"encodage": "iso-8859-15"}, {"encodage": "utf-16"},
                                     {"encodage": "utf-8-sig"}])
def test_formats_acceptes(options):
    assert bilan_depuis_fec(fictif(**options)) == bilan_depuis_fec(fictif())


def test_variante_montant_et_sens():
    nom, contenu = creer()
    lignes = [x.split("\t") for x in contenu.decode().split("\r\n")]
    lignes[0][11:13] = ["Montant", "Sens"]
    for x in lignes[1:]:
        x[11:13] = [x[11], "D"] if x[11] != "0,00" else [x[12], "C"]
    variante = lire_fec("\n".join("\t".join(x) for x in lignes).encode(), nom)
    assert bilan_depuis_fec(variante) == bilan_depuis_fec(fictif())


def test_plusieurs_fec_regroupes_par_entreprise():
    dossiers = regrouper([lire_fec(c, n) for n, c in exemples()])
    assert [(d["nom"], len(d["bilans"])) for d in dossiers] == [("Dossier 1", 3), ("Dossier 2", 1)]
    assert [b["date_cloture_exercice"][:4] for b in dossiers[0]["bilans"]] == ["2023", "2022", "2021"]
    double = regrouper([fictif(), fictif(ventes=500_000)])
    assert double[0]["bilans"][0]["chiffre_d_affaires"] == 500_000
    assert "Deux fichiers" in double[0]["controles"]["2023-12-31"][-1]


def test_anomalies_signalees():
    nom, contenu = creer()
    f = lire_fec(contenu.replace(b"15000,00", b"15000,55", 1).replace(b"2000,00", b"abc", 1), "export.txt")
    texte = " ".join(f["controles"])
    for mot in ("non conforme", "différents", "déséquilibrée", "illisible"):
        assert mot in texte
    assert f["siren"] is None and f["cloture"] == "2023-12-31"
    sans_an = b"\r\n".join(x for x in contenu.split(b"\r\n") if not x.startswith(b"AN"))
    assert "à-nouveaux" in " ".join(lire_fec(sans_an, nom)["controles"])


@pytest.mark.parametrize("contenu", [b"", b"bonjour", b"\x00\xff" * 50, b"a;b\n1;2", creer()[1].split(b"\r\n")[0]])
def test_fichier_refuse_proprement(contenu):
    with pytest.raises(FecIllisible):
        lire_fec(contenu, "x.txt")


def test_aucune_donnee_de_tiers_conservee():
    nom, contenu = creer()
    f = lire_fec(contenu, nom)
    for resultat in (f, bilan_depuis_fec(f), regrouper([f])):
        assert "FICTIF" not in repr(resultat) and "AUX1" not in repr(resultat)
    tiers = "DUPONT-CONFIDENTIEL"
    entete = contenu.decode().split("\r\n")[0]
    for mauvais in (tiers, f"JournalCode\t{tiers}\n1\t2", f"{entete}\n{tiers}\t" + "x\t" * 40):
        with pytest.raises(FecIllisible) as e:
            lire_fec(mauvais.encode(), tiers)
        assert tiers not in str(e.value)
        assert e.value.__context__ is None or e.value.__suppress_context__  # rien dans le journal d'erreurs


def test_module_fec_sans_reseau_ni_disque():
    arbre = ast.parse(Path(fec.__file__).read_text(encoding="utf-8"))
    imports = {a.name.split(".")[0] for n in ast.walk(arbre) if isinstance(n, ast.Import) for a in n.names}
    imports |= {n.module.split(".")[0] for n in ast.walk(arbre) if isinstance(n, ast.ImportFrom)}
    assert imports == {"io", "re", "datetime", "pandas"}
    appels = {getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(arbre) if isinstance(n, ast.Call)}
    assert not appels & {"open", "write", "write_text", "write_bytes", "to_csv", "to_parquet", "to_pickle", "print"}


def test_export_de_logiciel_imparfait():
    nom, contenu = creer()
    lignes = contenu.decode().split("\r\n")
    attendu = bilan_depuis_fec(fictif())

    def dates(modele):
        return [lignes[0]] + ["\t".join([*c[:3], modele.format(c[3][:4], c[3][4:6], c[3][6:]), *c[4:]])
                              for c in (x.split("\t") for x in lignes[1:])]
    for variante in ([lignes[0]] + [x + "\t" for x in lignes[1:]],  # tabulation en trop en fin de ligne
                     dates("{0}-{1}-{2}"), dates("{2}/{1}/{0}"),
                     [x.replace("400000,00", "400.000,00") for x in lignes]):
        f = lire_fec("\r\n".join(variante).encode(), nom)
        assert bilan_depuis_fec(f) == attendu and f["controles"] == []


def test_dates_incoherentes():
    _, contenu = creer()
    f = lire_fec(contenu, "000000018FEC20201231.txt")
    assert f["cloture"] == "2023-12-31" and "nom de fichier" in f["controles"][0]
    f = lire_fec(contenu.replace(b"\t20230101\t101300", b"\t20130101\t101300"), creer()[0])
    assert f["mois"] == 12 and "hors de l'exercice (la première vers la ligne 2)" in f["controles"][0]


def test_exercice_court_ramene_a_douze_mois():
    annee = fictif()
    b, court = bilan_depuis_fec(annee), bilan_depuis_fec({**annee, "mois": 6})
    assert court["chiffre_d_affaires"] == 400_000 and court["ca_annuel"] == 800_000
    assert court["credit_clients_jours"] == b["credit_clients_jours"] / 2
    assert court["capacite_de_remboursement"] == pytest.approx(b["capacite_de_remboursement"] / 2, abs=0.001)
    assert court["marge_ebe"] == b["marge_ebe"]


def test_nouveau_plan_comptable_2025():
    base = {"cloture": "2025-12-31", "mois": 12, "tva": 0,
            "soldes": {"707000": -1000, "657000": 40, "757000": -100, "747000": -10, "512000": 1070}}
    nouveau = bilan_depuis_fec({**base, "ouverture": "2025-01-01"})
    assert nouveau["ebe"] == 1000 and nouveau["caf_sur_ca"] == 100  # cessions et quote-part exclues
    assert bilan_depuis_fec({**base, "ouverture": "2024-10-01"})["ebe"] == 1010


# Balance fictive complète. Valeurs attendues recalculées à part, case par case, avec les formules INPI/BCE.
BALANCE = {
    "101": -100000, "106": -20000, "110": -5000, "131": -8000, "151": -6000, "164": -90000, "1688": -500, "455": -12000,
    "519": -7000, "530": 400, "205": 5000, "2805": -2000, "211": 30000, "2131": 80000, "28131": -20000, "2154": 60000,
    "28154": -35000, "2183": 10000, "28183": -6000, "231": 4000, "275": 1500, "310": 9000, "355": 6000, "370": 11000,
    "397": -800, "411": 45000, "416": 3000, "491": -2500, "4191": -1500, "4091": 700, "401": -32000, "408": -2000,
    "421": -4000, "431": -5000, "44551": -6000, "44566": 1800, "404": -3000, "4671": -1200, "4672": 600, "486": 900,
    "487": -1100, "707": -300000, "701": -80000, "706": -20000, "7097": 3000, "7135": -2000, "722": -1500, "741": -4000,
    "7817": -900, "791": -600, "758": -50, "607": 150000, "6097": -1000, "6037": 2500, "601": 30000, "6031": -700,
    "613": 25000, "622": 15000, "635": 5000, "641": 70000, "645": 28000, "6811": 14000, "6817": 500, "6815": 400,
    "658": 120, "661": 3500, "768": -200, "6866": 100, "7866": -50, "671": 800, "675": 2000, "775": -3000, "777": -1000,
    "771": -300, "6871": 600, "695": 5000}


def test_ratios_identiques_a_la_liasse():
    soldes = {**BALANCE, "512": -sum(BALANCE.values())}
    b = bilan_depuis_fec({"soldes": soldes, "tva": 78000, "mois": 12, "ouverture": "2023-01-01",
                          "cloture": "2023-12-31"})
    attendu = {"marge_ebe": 20.125, "resultat_courant_avant_impots_sur_ca": 15.93, "caf_sur_ca": 17.913,
               "autonomie_financiere": 52.95, "taux_d_endettement": 56.8, "ratio_de_liquidite": 381.977,
               "capacite_de_remboursement": 1.427, "poids_bfr_exploitation_sur_ca_jours": 17.139,
               "credit_clients_jours": 36.379, "rotation_des_stocks_jours": 23.577, "ratio_de_vetuste": 66.848}
    assert {k: b[k] for k in attendu} == pytest.approx(attendu, abs=0.001)


@pytest.fixture
def secteurs_fictifs(monkeypatch):
    monkeypatch.setattr(donnees, "fichier_secteurs", lambda demo=False: donnees.DEMO / "secteurs.csv")
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def test_saisies_gardees_en_changeant_de_dossier(sans_internet, secteurs_fictifs):
    at = page_fec()
    at.toggle[0].set_value(True).run()

    def dossier(n):
        next(s for s in at.selectbox if s.label == "Dossier à analyser").select_index(n).run()
    dossier(1)
    at.text_input[0].set_value("70.22Z").run()
    at.toggle[1].set_value(True).run()
    assert at.header[0].value == "Dossier 2" and at.text_input[0].value == "70.22Z"
    dossier(0)
    assert at.text_input[0].value == ""
    dossier(1)
    assert at.text_input[0].value == "70.22Z" and not at.exception


def test_un_zero_du_fec_est_un_vrai_zero():
    b = {"type_bilan": "FEC", "chiffre_d_affaires": 100, "credit_clients_jours": 0}
    assert signal("credit_clients_jours", b, (1, 2, 3, 4, 5), -1) == "favorable"
    assert alertes(b) == []


APP = str(Path(__file__).parents[1] / "app.py")


@pytest.fixture
def sans_internet(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("connexion pendant l'analyse d'un FEC")
    monkeypatch.setattr(requests.Session, "request", refuse)


def page_fec():
    at = AppTest.from_file(APP, default_timeout=60).run()
    return at.radio[0].set_value("Mes fichiers FEC").run()


def test_page_fec_sans_internet_et_siren_masque(sans_internet):
    at = page_fec()
    at.toggle[0].set_value(True).run()
    assert not at.exception and at.header[0].value == "Dossier 1"
    visible = " ".join(str(x.value) for x in [*at.markdown, *at.caption, *at.header, *at.info, *at.warning])
    assert "000000018" not in visible and "FICTIF" not in visible
    assert not any("000000018" in o for s in at.selectbox for o in s.options)
    at.toggle[1].set_value(True).run()
    assert any("000000018" in c.value for c in at.caption)


def test_quitter_la_page_oublie_les_fec(sans_internet):
    at = page_fec()
    at.toggle[0].set_value(True).run()
    assert at.session_state["fec_lus"]
    at.radio[0].set_value("Exemple fictif").run()
    assert "fec_lus" not in at.session_state


def test_fec_refuse_hors_de_cet_ordinateur(monkeypatch):
    monkeypatch.setattr("streamlit.runtime.context.ContextProxy.url", property(lambda s: "https://app.example.com/"))
    at = page_fec()
    assert "désactivée" in at.error[0].value and not at.toggle


def test_fec_exclus_de_la_publication():
    racine = Path(__file__).parents[1]
    noms = ["123456789FEC20231231.txt", "client/123456789fec20231231.csv", "fec/export.txt"]
    r = subprocess.run(["git", "-C", str(racine), "check-ignore", *noms],  # noqa: S603, S607
                       capture_output=True, text=True)
    if r.returncode == 128:
        pytest.skip("projet téléchargé sans git")
    assert r.stdout.split() == noms


def test_depot_de_plusieurs_fichiers_puis_effacement(sans_internet):
    at = page_fec()
    fichiers = [(nom, contenu, "text/plain") for nom, contenu in exemples()]
    at.file_uploader[0].set_value([*fichiers, ("client secret.txt", b"rien", "text/plain")]).run()
    assert not at.exception and at.error[0].value.startswith("Fichier n° 5") and "secret" not in at.error[0].value
    assert at.header[0].value == "Dossier 1" and len(at.session_state["fec_lus"]) == 4
    next(b for b in at.button if b.label == "Effacer mes fichiers").click().run()
    assert not at.exception and not at.header and "fec_lus" not in at.session_state
