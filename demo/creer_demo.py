"""Régénère les données fictives de démonstration : python demo/creer_demo.py"""
import csv
import json
from pathlib import Path

ICI = Path(__file__).parent
# q10, q25, q50, q75, q90 inventés
R = {
    "1071C": {"marge_ebe": (-2, 4, 10, 16, 23), "resultat_courant_avant_impots_sur_ca": (-6, 1, 5, 11, 17),
              "caf_sur_ca": (-3, 3, 8, 13, 19), "autonomie_financiere": (-15, 8, 28, 48, 65),
              "taux_d_endettement": (0, 15, 70, 190, 420), "ratio_de_liquidite": (40, 80, 130, 210, 340),
              "capacite_de_remboursement": (0, .4, 1.9, 4.5, 9),
              "poids_bfr_exploitation_sur_ca_jours": (-45, -28, -14, -3, 9),
              "credit_clients_jours": (0, 0, 2, 7, 16), "rotation_des_stocks_jours": (2, 4, 8, 14, 24)},
    "70": {"marge_ebe": (-30, 1, 11, 28, 52), "resultat_courant_avant_impots_sur_ca": (-25, 2, 12, 30, 60),
           "caf_sur_ca": (-20, 3, 12, 28, 55), "autonomie_financiere": (2, 25, 50, 74, 89),
           "taux_d_endettement": (0, 1, 15, 75, 220), "ratio_de_liquidite": (80, 135, 220, 420, 900),
           "capacite_de_remboursement": (0, 0, .5, 2.8, 8),
           "poids_bfr_exploitation_sur_ca_jours": (-60, -8, 28, 80, 170),
           "credit_clients_jours": (0, 25, 62, 105, 190), "rotation_des_stocks_jours": (0, 0, 0, 0, 5)},
}


def bilan(date, ca, ebe, rn, valeurs, genre="C"):
    return dict(zip(R["70"], valeurs, strict=True), date_cloture_exercice=date, type_bilan=genre,
                confidentiality="Public",
                chiffre_d_affaires=ca, ebe=ebe, resultat_net=rn, marge_ebe=round(100 * ebe / ca, 1))


ENTREPRISES = {
    "000000018": {"nom": "Boulangerie Exemple (fictive)", "naf": "10.71C", "bilans": [
        bilan("2023-12-31", 640000, 38400, 9000, (6, 2.1, 4.2, 12, 260, 71, 6.8, -9, 3, 19), "S"),
        bilan("2022-12-31", 610000, 67100, 31000, (11, 6.4, 8.8, 21, 150, 104, 3.1, -13, 2, 11), "S")]},
    "000000026": {"nom": "Conseil Exemple (fictive)", "naf": "70.22Z", "bilans": [
        bilan("2023-12-31", 3200000, 1120000, 760000, (35, 33.8, 27.5, 78, 4, 390, .2, 96, 121, 0))]},
}

if __name__ == "__main__":
    (ICI / "entreprises.json").write_text(json.dumps(ENTREPRISES, ensure_ascii=False, indent=1), encoding="utf-8")
    noms = [f"{r}_q{q}" for r in R["70"] for q in (10, 25, 50, 75, 90)]
    with (ICI / "secteurs.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["code_naf", "tranche_ca", "exercice", *noms])
        for naf, tranche in (("1071C", "<2M"), ("70", "2M-10M")):
            for an in (2021, 2022):
                w.writerow([naf, tranche, an, *(x for r in R["70"] for x in R[naf][r])])
