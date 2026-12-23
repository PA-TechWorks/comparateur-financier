"""Les ratios affichés, avec leur sens de lecture.

sens = +1 : plus c'est haut, mieux c'est en général
sens = -1 : plus c'est bas, mieux c'est en général
sens =  0 : dépend du contexte, on ne juge pas
"""
from typing import NamedTuple


class Ratio(NamedTuple):
    libelle: str
    unite: str
    sens: int
    lecture: str


RATIOS = {
    "marge_ebe": Ratio("Marge d'EBE", "%", 1,
        "Part du chiffre d'affaires restant après les charges d'exploitation courantes."),
    "resultat_courant_avant_impots_sur_ca": Ratio("Résultat courant / CA", "%", 1,
        "Rentabilité de l'activité courante, résultat financier compris."),
    "caf_sur_ca": Ratio("CAF / CA", "%", 1,
        "Capacité de l'activité à dégager des ressources internes."),
    "autonomie_financiere": Ratio("Autonomie financière", "%", 1,
        "Poids des capitaux propres dans le financement."),
    "taux_d_endettement": Ratio("Taux d'endettement", "%", -1,
        "Poids de la dette. Trompeur si les capitaux propres sont négatifs."),
    "ratio_de_liquidite": Ratio("Liquidité", "%", 1,
        "Capacité à couvrir les dettes à court terme."),
    "capacite_de_remboursement": Ratio("Capacité de remboursement", "ans", -1,
        "Dette rapportée à la CAF. Sans signification si la CAF est négative."),
    "poids_bfr_exploitation_sur_ca_jours": Ratio("BFR d'exploitation", "j de CA", 0,
        "Besoin de trésorerie lié au cycle d'exploitation. Dépend du modèle économique."),
    "credit_clients_jours": Ratio("Crédit clients", "j", -1,
        "Délai moyen de paiement des clients."),
    "rotation_des_stocks_jours": Ratio("Rotation des stocks", "j", 0,
        "Durée moyenne de détention des stocks, calculée ici sur le chiffre d'affaires."),
    "ratio_de_vetuste": Ratio("Vétusté", "%", 0,
        "Part non amortie des immobilisations : plus c'est bas, plus elles sont anciennes."),
}
