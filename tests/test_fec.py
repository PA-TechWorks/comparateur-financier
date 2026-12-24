import ast
import subprocess
from pathlib import Path

import pytest
import requests
from streamlit.testing.v1 import AppTest

from comparateur import fec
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
    assert "000000018" in at.header[0].value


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
