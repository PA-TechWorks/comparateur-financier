import math
import os
import re
from pathlib import Path

import pytest

from comparateur import donnees
from comparateur.analyse import (
    alertes,
    ancien_naf,
    autonomie_simplifiee,
    avis,
    bornes_tranche,
    cellule_sure,
    codes_naf,
    exercice_precedent,
    export_csv,
    lire_recherche,
    nettoyer_siren,
    nombre,
    position,
    rang,
    signal,
    synthese,
    texte_brut,
)
from comparateur.donnees import DonneesIndisponibles, Secteurs, charger_entreprise, fichier_secteurs, quantiles

Q = (0, 10, 20, 30, 40)


def test_siren():
    assert nettoyer_siren("552 032 534") == "552032534"
    for mauvais in ("123", "55203253A", "552032535", ""):
        with pytest.raises(ValueError):
            nettoyer_siren(mauvais)


def test_nombre():
    assert nombre("1,5") == 1.5 and nombre(0) == 0
    assert nombre(None) is None and nombre("") is None and nombre("nan") is None


def test_naf():
    assert codes_naf("43.21A") == ["4321A", "4321", "432", "43"]
    assert codes_naf("") == []


@pytest.mark.parametrize("texte,attendu", [
    ("2M-10M", (2e6, 1e7)), ("<2M", (-math.inf, 2e6)), (">50M", (5e7, math.inf)),
    ("500K-2M", (5e5, 2e6)), ("toutes", None)])
def test_tranches(texte, attendu):
    assert bornes_tranche(texte) == attendu


def test_position_aux_bornes():
    assert position(-1, Q) == "10 % les plus bas"
    assert position(10, Q) == position(30, Q) == "Dans la moitié centrale"
    assert position(40, Q) == "Haut" and position(41, Q) == "10 % les plus hauts"
    assert position(None, Q) is None


def test_rang_dans_le_secteur():
    assert [rang(v, Q) for v in (-1, 0, 10, 20, 25, 40, 41)] == [5, 10, 25, 50, 62.5, 90, 95]
    assert rang(0, (0, 0, 0, 0, 5)) == 50 and rang(None, Q) is None
    assert rang(5, (0, 0, 0, 0, 10)) == 82.5


def test_avis_selon_le_sens():
    assert avis(35, Q, 1) == "favorable" and avis(35, Q, -1) == "à surveiller"
    assert avis(5, Q, 1) == "à surveiller" and avis(5, Q, -1) == "favorable"
    assert avis(35, Q, 0) == avis(20, Q, 1) == "neutre"


def test_pas_de_contresens_sur_les_valeurs_negatives():
    sain = {"chiffre_d_affaires": 100, "autonomie_financiere": 30, "caf_sur_ca": 5}
    assert signal("taux_d_endettement", {**sain, "taux_d_endettement": 5}, Q, -1) == "favorable"
    for cle, extra in (("taux_d_endettement", {"taux_d_endettement": -150}),
                       ("taux_d_endettement", {"taux_d_endettement": 5, "autonomie_financiere": -4}),
                       ("capacite_de_remboursement", {"capacite_de_remboursement": -3}),
                       ("capacite_de_remboursement", {"capacite_de_remboursement": 3, "caf_sur_ca": -1}),
                       ("marge_ebe", {"marge_ebe": 50, "chiffre_d_affaires": 0})):
        assert signal(cle, {**sain, **extra}, Q, -1) == "non interprétable"
    assert signal("credit_clients_jours", {**sain, "credit_clients_jours": 0}, (1, 2, 3, 4, 5), -1) == "à vérifier"


def test_nom_de_colonne_hostile(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text('"na""f; DROP TABLE s",taille,exercice,marge_ebe_q50\n43.21A,2M-10M,2022,5\n')
    assert Secteurs(f).cohorte("43.21A", 3e6, 2022)["annee"] == 2022


def test_autonomie_des_comptes_simplifies_non_jugee():
    b = {"chiffre_d_affaires": 100, "autonomie_financiere": 80, "type_bilan": "S"}
    assert signal("autonomie_financiere", b, Q, 1) == "non interprétable"
    assert signal("autonomie_financiere", {**b, "type_bilan": "C"}, Q, 1) == "favorable"
    assert "simplifiés" in " ".join(alertes(b))


def test_dette_manquante_non_jugee_favorable():
    b = {"chiffre_d_affaires": 100, "capacite_de_remboursement": 0, "caf_sur_ca": 14, "type_bilan": "K"}
    assert signal("capacite_de_remboursement", b, (1, 2, 3, 4, 5), -1) == "à vérifier"


def test_ca_confidentiel_compare_a_toutes_les_tailles(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("classe_naf;classe_ca;exercice;cohorte\n43;<2M;2021;60\n43;2M-10M;2021;55\n43;*;2021;300\n*;*;2021;900\n")
    s = Secteurs(f)
    assert s.cohorte("43.21A", 1e6, 2023)["tranche"] == "<2M"
    for ca in (0, None, 9e7):
        c = s.cohorte("43.21A", ca, 2023)
        assert (c["tranche"], c["taille"]) == ("toutes tailles", 300)


def test_certificats_du_systeme():
    import truststore
    adaptateur = donnees._CertificatsDuSysteme()
    assert isinstance(adaptateur.poolmanager.connection_pool_kw["ssl_context"], truststore.SSLContext)


def test_export_refuse_les_formules_deguisees():
    for piege in ("-1+cmd|' /C calc'!A0", " =1+1", "\t=1", "-1-1", "@SUM(A1)"):
        assert cellule_sure(piege).startswith("'")
    for normal in ("-9,0\u00a0j de CA", "-36,0\u00a0%", "-1\u202f609,9\u00a0j", "Boulangerie"):
        assert cellule_sure(normal) == normal


def test_nom_externe_sans_mise_en_forme():
    assert texte_brut("[clic](https://www.data.gouv.fr)") == r"\[clic\](https\://www.data.gouv.fr)"
    assert texte_brut("Boulangerie Dupont & Fils") == "Boulangerie Dupont & Fils"


def test_telechargement_anormalement_gros_refuse(tmp_path, monkeypatch):
    monkeypatch.setattr(donnees, "CACHE", tmp_path / "data" / "secteurs.csv")
    monkeypatch.setattr(donnees, "TAILLE_MAX", 10)
    monkeypatch.setattr(donnees, "_get", lambda *a, **k: Reponse(b"x" * 11))
    with pytest.raises(DonneesIndisponibles):
        fichier_secteurs()
    assert list((tmp_path / "data").iterdir()) == []


def test_position_masquee_si_ratio_non_interpretable(monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    st.cache_data.clear()
    e = charger_entreprise("000000018", demo=True)
    e["bilans"][0] |= {"taux_d_endettement": -50, "autonomie_financiere": -10}
    monkeypatch.setattr(donnees, "charger_entreprise", lambda s, d=False: e)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio[0].set_value("Exemple fictif").run()
    t = at.dataframe[0].value.set_index("Ratio")
    st.cache_data.clear()
    assert not at.exception
    assert tuple(t.loc["Taux d'endettement", ["Position", "Signal"]]) == ("—", "non interprétable")


def test_recherche_nom_siren_ou_siret():
    assert lire_recherche(" 552 032 534 ") == lire_recherche("552 032 534 00041") == ("552032534", None)
    for ecriture in ("552.032.534", "552-032-534", "FR 40 552 032 534", "fr40552032534"):
        assert lire_recherche(ecriture) == ("552032534", None)
    assert lire_recherche("France Bois 2000") == (None, "France Bois 2000")
    assert lire_recherche("  boulangerie   dupont ") == (None, "boulangerie dupont")
    assert lire_recherche("3 Suisses") == (None, "3 Suisses")
    for mauvais in ("ab", "", "552032535", "12345"):
        with pytest.raises(ValueError):
            lire_recherche(mauvais)


def test_exercice_precedent_de_meme_type():
    def b(fin, genre="C"):
        return {"date_cloture_exercice": fin, "type_bilan": genre}
    n, k, avant, vieux = b("2024-12-31"), b("2023-12-31", "K"), b("2023-12-31"), b("2021-12-31")
    assert exercice_precedent([n, k, avant, vieux], n) is avant
    assert exercice_precedent([n, k, vieux], n) is None


def test_autonomie_habituelle_des_comptes_simplifies():
    # 142 = 50, 180 = 120, 156 + 169 = 20 : la source donne 16,667 et 40
    b = {"type_bilan": "S", "autonomie_financiere": 16.667, "taux_d_endettement": 40.0, "chiffre_d_affaires": 1}
    assert autonomie_simplifiee(b) == pytest.approx(100 * 50 / 120, abs=0.01)
    assert "environ 42 %" in " ".join(alertes(b))
    assert autonomie_simplifiee({**b, "taux_d_endettement": -40}) < 0
    assert autonomie_simplifiee({**b, "type_bilan": "C"}) is None
    assert autonomie_simplifiee({**b, "autonomie_financiere": 0.1, "taux_d_endettement": 0.2}) is None


def test_interface_recherche_par_nom(monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    st.cache_data.clear()
    def faux(url, params):
        if url == donnees.URL_ANNUAIRE:
            return {"total_results": 45, "results": [
                {"siren": "552032534", "nom_complet": "UN", "activite_principale": "10.71C",
                 "siege": {"libelle_commune": "PARIS"}, "etat_administratif": "A"},
                {"siren": "356000000", "nom_complet": "DEUX", "activite_principale": None, "siege": None,
                 "etat_administratif": "C"}]}
        return {"records": [{"fields": {"date_cloture_exercice": f"{an}-12-31", "type_bilan": "C",
                                        "chiffre_d_affaires": ca, "resultat_net": 5, "marge_ebe": 9}}
                            for an, ca in ((2022, 100_000), (2023, 110_000))]}
    monkeypatch.setattr(donnees, "_json", faux)
    monkeypatch.setattr(donnees, "fichier_secteurs", lambda demo=False: donnees.DEMO / "secteurs.csv")
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.text_input[0].input("un nom").run()
    st.cache_data.clear()
    st.cache_resource.clear()
    assert not at.exception and at.header[0].value == "UN"
    assert at.selectbox[0].options == ["UN, PARIS (552032534)", "DEUX (356000000) - fermée"]
    assert at.metric[0].delta.startswith("+10,0")


def test_naf_2025_ramene_a_l_ancien_code():
    assert ancien_naf("56.10C") == ("56.10C", True) and ancien_naf("") == ("", True) and ancien_naf(None)[1]
    assert ancien_naf("56.11J") == ("5610C", True)
    assert ancien_naf("70.10Y") == ("7010Z", True)
    assert ancien_naf("99.99Y") == ("99", False)  # inconnu : division seulement
    s = Secteurs(fichier_secteurs(demo=True))
    assert s.cohorte("70.10Y", 3.2e6, 2022)["code"] == "70"


def test_table_naf_coherente():
    from comparateur.analyse import _table_naf
    for nouveau, ancien in _table_naf().items():
        assert re.fullmatch(r"\d{4}[G-Y]", nouveau)
        assert re.fullmatch(r"|\d{2,4}|\d{4}[A-FZ]", ancien)


def test_resultat_superieur_au_ca_non_juge():
    b = {"chiffre_d_affaires": 100, "resultat_courant_avant_impots_sur_ca": 3496.9, "caf_sur_ca": 120,
         "marge_ebe": -150, "poids_bfr_exploitation_sur_ca_jours": 400, "type_bilan": "K",
         "rotation_des_stocks_jours": 0}
    assert signal("resultat_courant_avant_impots_sur_ca", b, Q, 1) == "non interprétable"
    assert signal("caf_sur_ca", b, Q, 1) == "non interprétable"
    assert signal("marge_ebe", b, Q, 1) == "à surveiller"  # une forte perte reste un vrai signal
    assert signal("poids_bfr_exploitation_sur_ca_jours", b, Q, 0) == "neutre"
    assert signal("rotation_des_stocks_jours", b, Q, 0) == "à vérifier"


@pytest.mark.parametrize("annuaire,ratios", [
    ({"results": None}, {}), ({"results": [{"siren": "552032534"}]}, {"records": None}),
    ({"results": [{"siren": "552032534"}]}, {"records": [{}, {"fields": {"date_cloture_exercice": "n/a"}}]})])
def test_reponses_abimees_donnent_un_message(monkeypatch, annuaire, ratios):
    monkeypatch.setattr(donnees, "_json", lambda url, p: annuaire if url == donnees.URL_ANNUAIRE else ratios)
    with pytest.raises(DonneesIndisponibles):
        charger_entreprise("552032534")


def test_reponse_non_conforme(monkeypatch):
    class Liste(Reponse):
        def json(self):
            return []
    monkeypatch.setattr(donnees, "_get", lambda *a, **k: Liste(b""))
    with pytest.raises(DonneesIndisponibles):
        donnees._json("https://data.economie.gouv.fr", {})


def test_exercice_illisible_ignore(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("classe_naf;classe_ca;exercice\n43;<2M;abc\n43;<2M;\n43;<2M;2020\n")
    assert Secteurs(f).cohorte("43.21A", 1e6, 2023)["annee"] == 2020


def test_alertes():
    texte = " ".join(alertes({"chiffre_d_affaires": 100, "resultat_net": 500, "autonomie_financiere": -4,
                              "caf_sur_ca": -1, "ratio_de_liquidite": 0, "type_bilan": "K",
                              "confidentiality": "Confidentiel"}))
    for mot in ("holding", "trompeur", "remboursement", "manquante", "consolidés", "confidentielle"):
        assert mot in texte
    assert alertes({"chiffre_d_affaires": 100, "resultat_net": 5}) == []


def test_demo_de_bout_en_bout():
    s = Secteurs(fichier_secteurs(demo=True))
    assert (s.col_naf, s.col_tranche, s.col_annee) == ("code_naf", "tranche_ca", "exercice")
    e = charger_entreprise("000000018", demo=True)
    b = e["bilans"][0]
    assert b["date_cloture_exercice"] == "2023-12-31"
    c = s.cohorte(e["naf"], b["chiffre_d_affaires"], 2023)
    assert (c["code"], c["annee"], c["tranche"]) == ("1071C", 2022, "<2M")
    assert quantiles(c, "marge_ebe") == (-2, 4, 10, 16, 23)


def test_repli_naf_et_absence():
    s = Secteurs(fichier_secteurs(demo=True))
    assert s.cohorte("70.22Z", 3.2e6, 2021)["code"] == "70"
    assert s.cohorte("70.22Z", 9e9, 2022) is None
    assert s.cohorte("01.11Z", 1e6, 2022) is None


def test_colonnes_reconnues_sous_d_autres_noms(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("Marge_ebe_q50,taille,ape,exercice\n5,2M-10M,43.21A,2022\n6,<2M,43.21A,2022\n")
    s = Secteurs(f)
    assert (s.col_naf, s.col_tranche) == ("ape", "taille")
    assert s.cohorte("43.21A", 3e6, 2022)["ligne"]["Marge_ebe_q50"] == "5"
    assert quantiles(s.cohorte("43.21A", 3e6, 2022), "marge_ebe")[2] == 5


def test_mode_reel_avec_reponses_simulees(monkeypatch):
    def faux(url, params):
        if url == donnees.URL_ANNUAIRE:
            return {"results": [{"siren": "552032534", "nom_complet": "X", "activite_principale": "70.10Z"}]}
        return {"records": [{"fields": {"date_cloture_exercice": d}} for d in ("2019-12-31", "2021-12-31")]}
    monkeypatch.setattr(donnees, "_json", faux)
    e = charger_entreprise("552032534")
    assert e["bilans"][0]["date_cloture_exercice"] == "2021-12-31"
    monkeypatch.setattr(donnees, "_json", lambda u, p: {"results": []})
    with pytest.raises(DonneesIndisponibles):
        charger_entreprise("552032534")


def test_synthese():
    x = {"Ratio": "Liquidité", "Entreprise": "71", "Médiane du secteur": "130", "Signal": "à surveiller"}
    assert synthese([x, {**x, "Signal": "neutre"}]) == (["Liquidité : 71, contre 130 en médiane."], [])


def test_export_excel():
    assert cellule_sure("=1+1") == "'=1+1" and cellule_sure("-9,0 j") == "-9,0 j"
    brut = export_csv({"Entreprise": "=HYPERLINK(1)"}, [{"Ratio": "Marge", "Entreprise": "6,0 %"}])
    assert brut.startswith(b"\xef\xbb\xbf")
    assert "'=HYPERLINK(1)" in brut.decode("utf-8-sig") and "Marge;6,0 %" in brut.decode("utf-8-sig")


class Reponse:
    def __init__(self, contenu):
        self.contenu = contenu
    def __enter__(self):
        return self
    def __exit__(self, *a):
        pass
    def raise_for_status(self):
        pass
    def iter_content(self, n):
        yield self.contenu


def test_cache_sectoriel_resiste_aux_pannes(tmp_path, monkeypatch):
    cache = tmp_path / "data" / "secteurs.csv"
    monkeypatch.setattr(donnees, "CACHE", cache)
    bon = (donnees.DEMO / "secteurs.csv").read_bytes()
    monkeypatch.setattr(donnees, "_get", lambda *a, **k: Reponse(b"<html>panne</html>"))
    with pytest.raises(DonneesIndisponibles):
        fichier_secteurs()
    assert not cache.exists()
    monkeypatch.setattr(donnees, "_get", lambda *a, **k: Reponse(bon))
    assert fichier_secteurs().read_bytes() == bon
    os.utime(cache, (0, 0))  # cache périmé, puis panne : l'ancienne copie sert encore
    monkeypatch.setattr(donnees, "_get", lambda *a, **k: Reponse(b"<html>panne</html>"))
    assert fichier_secteurs().read_bytes() == bon


APP = str(Path(__file__).parent.parent / "app.py")


def test_interface_demo():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio[0].set_value("Exemple fictif").run()
    assert not at.exception and at.header[0].value.startswith("Boulangerie")
    at.selectbox[0].set_value("000000026").run()
    assert not at.exception and at.header[0].value.startswith("Conseil")


def test_interface_si_secteurs_en_panne(monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    st.cache_data.clear()
    st.cache_resource.clear()
    demo = charger_entreprise("000000018", demo=True)
    def panne(demo=False):
        raise DonneesIndisponibles("Panne.")
    monkeypatch.setattr(donnees, "charger_entreprise", lambda s, d=False: demo)
    monkeypatch.setattr(donnees, "fichier_secteurs", panne)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio[0].set_value("Exemple fictif").run()
    assert not at.exception and any("restent consultables" in w.value for w in at.warning)
    assert "Ratios de l'entreprise" in [x.value for x in at.subheader]
    st.cache_data.clear()
    st.cache_resource.clear()
