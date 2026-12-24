"""Calculs purs : aucun accès réseau, tout est testable."""
import csv
import io
import json
import math
import re
from datetime import date
from functools import cache
from itertools import pairwise
from pathlib import Path

from .ratios import RATIOS

QUANTILES = (10, 25, 50, 75, 90)


def nettoyer_siren(texte):
    """Renvoie les 9 chiffres du SIREN, ou lève ValueError."""
    siren = re.sub(r"\s", "", str(texte))
    if not re.fullmatch(r"[0-9]{9}", siren):
        raise ValueError("Un SIREN contient exactement 9 chiffres.")
    total = 0
    for i, c in enumerate(reversed(siren)):  # clé de Luhn
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    if total % 10:
        raise ValueError("Ce SIREN est invalide (clé de contrôle incorrecte).")
    return siren


def lire_recherche(texte):
    """Distingue un numéro d'un nom : renvoie (siren, None) ou (None, nom)."""
    texte = " ".join(str(texte).split())
    chiffres = re.sub(r"[ .\-]", "", texte)
    if re.fullmatch(r"(?i)FR[0-9A-Z]{2}[0-9]{9}", chiffres):  # numéro de TVA : les 9 derniers chiffres
        chiffres = chiffres[4:]
    if re.fullmatch(r"[0-9]+", chiffres):
        return nettoyer_siren(chiffres[:9] if len(chiffres) == 14 else chiffres), None  # 14 chiffres : SIRET
    if len(texte) < 3:
        raise ValueError("Saisissez au moins 3 caractères, ou un SIREN à 9 chiffres.")
    return None, texte


def nombre(valeur):
    """Convertit en float ; renvoie None si la donnée est absente."""
    if valeur is None:
        return None
    try:
        x = float(str(valeur).replace(",", "."))
    except ValueError:
        return None
    return x if math.isfinite(x) else None


@cache
def _table_naf():
    return json.loads(Path(__file__).with_name("naf2025.json").read_text(encoding="utf-8"))["codes"]


def ancien_naf(naf):
    """Ramène un code NAF 2025 à l'ancien code (NAF rév. 2) des données sectorielles.

    Renvoie (code, précis). Les deux nomenclatures se distinguent par la lettre finale :
    A à F et Z pour l'ancienne, d'autres lettres pour la NAF 2025, en vigueur le 1er janvier 2027.
    Les mêmes chiffres peuvent y désigner des activités différentes : sans correspondance connue,
    on ne garde que la division (2 chiffres)."""
    code = re.sub(r"[^0-9A-Z]", "", str(naf or "").upper())
    if not re.fullmatch(r"\d{4}[A-Z]", code) or code[-1] in "ABCDEFZ":
        return naf, True
    ancien = _table_naf().get(code, code[:2])
    return ancien, len(ancien) == 5


def codes_naf(naf):
    """Du code le plus précis au plus large : 43.21A -> 4321A, 4321, 432, 43."""
    code = re.sub(r"[^0-9A-Z]", "", str(naf).upper())
    if not re.fullmatch(r"\d{2,4}[A-Z]?", code):
        return []
    chiffres = code.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    suite = [code] + [chiffres[:n] for n in range(len(chiffres), 1, -1)]
    return list(dict.fromkeys(suite))


def bornes_tranche(libelle):
    """Lit '2M-10M', '<2M' ou '>50M'. Renvoie (min, max) en euros, sinon None."""
    texte = str(libelle).upper().replace(" ", "").replace("€", "")
    unites = {"": 1, "K": 1e3, "M": 1e6, "MD": 1e9}
    valeurs = [float(n.replace(",", ".")) * unites[u]
               for n, u in re.findall(r"(\d+(?:[.,]\d+)?)(MD|M|K|)", texte)]
    if len(valeurs) == 2:
        return min(valeurs), max(valeurs)
    if len(valeurs) == 1 and re.match(r"[<≤]", texte):
        return -math.inf, valeurs[0]
    if len(valeurs) == 1 and re.match(r"[>≥]", texte):
        return valeurs[0], math.inf
    return None


def position(valeur, quantiles):
    """Situe une valeur entre les percentiles connus (q10, q25, q50, q75, q90)."""
    if valeur is None or any(q is None for q in quantiles):
        return None
    q10, q25, q50, q75, q90 = quantiles
    if valeur < q10:
        return "10 % les plus bas"
    if valeur < q25:
        return "Bas"
    if valeur <= q75:
        return "Dans la moitié centrale"
    if valeur <= q90:
        return "Haut"
    return "10 % les plus hauts"


def rang(valeur, quantiles):
    """Place estimée de 0 à 100 dans le secteur, par interpolation entre les percentiles connus.

    Au-delà des 10 % extrêmes, la source ne dit rien de plus : la place est fixée à 5 ou 95."""
    if valeur is None or any(q is None for q in quantiles):
        return None
    if valeur < quantiles[0]:
        return 5.0
    if valeur > quantiles[-1]:
        return 95.0
    if quantiles[1] <= valeur <= quantiles[3] and quantiles[1] == quantiles[3]:
        return 50.0
    for (p1, q1), (p2, q2) in pairwise(zip(QUANTILES, quantiles, strict=True)):
        if q1 <= valeur <= q2:
            return float(p2 if q1 == q2 else p1 + (p2 - p1) * (valeur - q1) / (q2 - q1))
    return None


SUR_CA = ("marge_ebe", "resultat_courant_avant_impots_sur_ca", "caf_sur_ca",
          "poids_bfr_exploitation_sur_ca_jours")
ZEROS_DOUTEUX = ("ratio_de_liquidite", "credit_clients_jours", "taux_d_endettement",
                 "capacite_de_remboursement")


def exercice_precedent(bilans, bilan):
    """Bilan de même type clos environ un an plus tôt, sinon None."""
    fin = date.fromisoformat(bilan["date_cloture_exercice"][:10])
    for b in bilans:
        ecart = (fin - date.fromisoformat(b["date_cloture_exercice"][:10])).days
        if b.get("type_bilan") == bilan.get("type_bilan") and 350 <= ecart <= 380:
            return b
    return None


def autonomie_simplifiee(bilan):
    """Autonomie habituelle (142 / 180) d'un bilan simplifié, en %.

    La source donne (156 + 169) / 180 et (156 + 169) / 142 : leur rapport vaut 142 / 180.
    Avec une dette trop faible, les arrondis rendraient le résultat faux : on renvoie None."""
    dettes_total, dettes_cp = nombre(bilan.get("autonomie_financiere")), nombre(bilan.get("taux_d_endettement"))
    if not est_simplifie(bilan) or not dettes_total or not dettes_cp or min(dettes_total, abs(dettes_cp)) < 0.5:
        return None
    return 100 * dettes_total / dettes_cp


def est_simplifie(bilan):
    return str(bilan.get("type_bilan")).upper() == "S"


def signal(cle, bilan, quantiles, sens):
    """Avis sur un ratio, sauf si sa valeur n'a pas de sens économique.

    Un endettement négatif vient de capitaux propres négatifs, et une capacité de
    remboursement négative d'une CAF négative : les juger « favorables » serait un contresens.
    Pour un bilan simplifié, la source calcule l'autonomie avec les dettes (156 + 169) / 180,
    et non avec les capitaux propres (142) : la valeur se lit à l'envers.
    """
    valeur = nombre(bilan.get(cle))
    ca = nombre(bilan.get("chiffre_d_affaires"))
    autonomie = nombre(bilan.get("autonomie_financiere"))
    caf = nombre(bilan.get("caf_sur_ca"))
    if valeur is not None and (
        (cle == "autonomie_financiere" and est_simplifie(bilan))
        or (cle in SUR_CA and (ca is None or ca <= 0))
        or (cle == "taux_d_endettement" and (valeur < 0 or (autonomie is not None and autonomie < 0)))
        or (cle == "capacite_de_remboursement" and (valeur < 0 or (caf is not None and caf < 0)))
    ):
        return "non interprétable"
    if cle in SUR_CA and cle != "poids_bfr_exploitation_sur_ca_jours" and valeur is not None and valeur > 100:
        return "non interprétable"  # l'essentiel du résultat ne vient pas du CA : holding, produits exceptionnels
    if valeur == 0 and cle == "rotation_des_stocks_jours" and str(bilan.get("type_bilan")).upper() == "K":
        return "à vérifier"  # le plus souvent non renseigné dans les comptes consolidés
    if valeur == 0 and cle in ZEROS_DOUTEUX and bilan.get("type_bilan") != "FEC":
        return "à vérifier"
    return avis(valeur, quantiles, sens)


def avis(valeur, quantiles, sens):
    """Traduit la position en signal : 'favorable', 'à surveiller' ou 'neutre'."""
    if valeur is None or any(q is None for q in quantiles):
        return "indisponible"
    if sens == 0 or quantiles[1] <= valeur <= quantiles[3]:
        return "neutre"
    haut = valeur > quantiles[3]
    return "favorable" if haut == (sens > 0) else "à surveiller"


def alertes(bilan):
    """Pièges de lecture à signaler avant toute conclusion."""
    v = {k: nombre(x) for k, x in bilan.items()}
    messages = []
    if str(bilan.get("confidentiality") or "Public").lower() != "public":
        messages.append("Une partie des comptes est confidentielle : des ratios peuvent manquer.")
    if not v.get("chiffre_d_affaires") or v["chiffre_d_affaires"] <= 0:
        messages.append("Chiffre d'affaires absent ou nul : les ratios rapportés au CA ne sont pas fiables.")
    if (v.get("taux_d_endettement") or 0) < 0 or (v.get("autonomie_financiere") or 0) < 0:
        messages.append("Capitaux propres négatifs : le taux d'endettement devient trompeur.")
    if v.get("caf_sur_ca") is not None and v["caf_sur_ca"] < 0:
        messages.append("CAF négative : la capacité de remboursement n'a pas de sens.")
    if est_simplifie(bilan) and v.get("autonomie_financiere") is not None:
        messages.append("Comptes simplifiés : la source calcule l'autonomie financière avec les dettes, "
                        "et non les capitaux propres. Ce ratio n'est donc pas jugé."
                        + (f" L'autonomie habituelle serait d'environ {vraie:.0f} %."
                           if (vraie := autonomie_simplifiee(bilan)) is not None else ""))
    ca, rn = v.get("chiffre_d_affaires"), v.get("resultat_net")
    if ca and rn and ca > 0 and rn > ca:
        messages.append("Résultat net supérieur au CA : profil de holding probable, "
                        "la comparaison sectorielle est peu pertinente.")
    if str(bilan.get("type_bilan")).upper() == "K":
        messages.append("Comptes consolidés : le secteur retenu est celui de la société mère, pas du groupe.")
    zeros = [RATIOS[k].libelle.lower() for k in ZEROS_DOUTEUX
             if v.get(k) == 0 and bilan.get("type_bilan") != "FEC"]
    if zeros:
        messages.append("Valeur 0 pour " + ", ".join(zeros)
                        + " : dans cette source, un zéro peut cacher une donnée manquante.")
    return messages


def synthese(lignes):
    """Phrases de synthèse. lignes : dicts avec Ratio, Entreprise, Médiane du secteur, Signal."""
    def phrase(x):
        return f"{x['Ratio']} : {x['Entreprise']}, contre {x['Médiane du secteur']} en médiane."
    return ([phrase(x) for x in lignes if x["Signal"] == "à surveiller"],
            [phrase(x) for x in lignes if x["Signal"] == "favorable"])


def cellule_sure(valeur):
    """Empêche un tableur d'interpréter un texte comme une formule."""
    texte = str(valeur)
    est_nombre = re.fullmatch(r"-\d[\d\s.,]*(?:%|€|[kM]€|Md€|ans|j|j de CA)?", texte)
    commence_mal = texte.lstrip()[:1] in ("=", "+", "-", "@") or texte[:1] in ("\t", "\r", "\n")
    return "'" + texte if commence_mal and not est_nombre else texte


def texte_brut(texte):
    """Affiche tel quel un nom venu d'une source externe, sans mise en forme ni lien caché."""
    return re.sub(r"([\\`*_\[\]$:#<>~|])", r"\\\1", " ".join(str(texte).split()))


def export_csv(entete, lignes):
    """CSV lisible directement par Excel en français (UTF-8 avec BOM, point-virgule)."""
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    for cle, valeur in entete.items():
        w.writerow([cellule_sure(cle), cellule_sure(valeur)])
    w.writerow([])
    if lignes:
        w.writerow(lignes[0])
        for x in lignes:
            w.writerow([cellule_sure(v) for v in x.values()])
    return sortie.getvalue().encode("utf-8-sig")
