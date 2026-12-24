"""Lecture de fichiers des écritures comptables (FEC), uniquement en mémoire.

Confidentialité : ce module n'accède ni au réseau ni au disque. Il ne charge que les colonnes
utiles aux calculs, jamais les libellés ni les noms de tiers, et ne garde que des totaux.
Ses messages d'erreur ne citent jamais le contenu d'un fichier.
"""
import io
import re
from datetime import date

import pandas as pd

COLONNES = ("journalcode", "ecriturenum", "ecrituredate", "comptenum", "debit", "credit", "montant", "sens")


class FecIllisible(Exception):
    """Message destiné à l'utilisateur, sans donnée du fichier."""


def _decoder(contenu):
    if contenu[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    try:
        contenu.decode("utf-8")
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "iso-8859-15"


def _nom_colonne(nom):
    return re.sub(r"[^a-z]", "", str(nom).lower())


def _centimes(serie):
    """Montants en centimes entiers, pour des totaux exacts. Renvoie aussi les lignes illisibles."""
    texte = serie.fillna("").str.replace(r'[\s"\u202f\u00a0]', "", regex=True)
    milliers = texte.str.contains(",", regex=False) & texte.str.contains(".", regex=False)  # 1.234,56
    texte = texte.where(~milliers, texte.str.replace(".", "", regex=False)).str.replace(",", ".", regex=False)
    valeurs = pd.to_numeric(texte.where(texte != "", "0"), errors="coerce")
    valeurs = valeurs.where(valeurs.abs() < 1e13)  # écarte aussi l'infini
    return (valeurs.fillna(0) * 100).round().astype("int64"), valeurs.isna()


def _dates(serie):
    """Dates au format de la norme (AAAAMMJJ), sinon AAAA-MM-JJ ou JJ/MM/AAAA."""
    texte = serie.fillna("").str.strip(' "')
    jours = pd.to_datetime(texte, format="%Y%m%d", errors="coerce")
    for autre in ("%Y-%m-%d", "%d/%m/%Y"):
        jours = jours.fillna(pd.to_datetime(texte, format=autre, errors="coerce"))
    return jours


def lire_fec(contenu, nom=""):
    """Renvoie {'siren', 'ouverture', 'cloture', 'mois', 'soldes', 'tva', 'controles'} depuis les octets d'un FEC."""
    if not contenu:
        raise FecIllisible("Fichier vide.")
    encodage = _decoder(contenu)
    try:
        entete = contenu[:8192].decode(encodage, errors="ignore").splitlines()[0]
        separateur = max("\t|;", key=entete.count)
        df = pd.read_csv(io.BytesIO(contenu), sep=separateur, dtype=str, encoding=encodage, quoting=3,
                         index_col=False,  # sinon un séparateur en fin de ligne décale toutes les colonnes
                         usecols=lambda c: _nom_colonne(c) in COLONNES)
    except (ValueError, IndexError, pd.errors.ParserError):
        raise FecIllisible("Ce fichier n'a pas la structure d'un FEC.") from None
    df.columns = [_nom_colonne(c) for c in df.columns]
    if "debit" not in df and {"montant", "sens"} <= set(df.columns):  # variante admise par la norme
        sens = df["sens"].fillna("").str.strip(' "').str.upper()
        df["debit"] = df["montant"].where(sens.isin(["D", "+1", "1"]))
        df["credit"] = df["montant"].where(sens.isin(["C", "-1"]))
    absentes = [c for c in COLONNES[:6] if c not in df]
    if absentes:
        raise FecIllisible("Colonnes obligatoires absentes : " + ", ".join(absentes) + ".")
    if df.empty:
        raise FecIllisible("Ce FEC ne contient aucune écriture.")

    df["debit"], faux_debit = _centimes(df["debit"])
    df["credit"], faux_credit = _centimes(df["credit"])
    df["solde"] = df["debit"] - df["credit"]
    df["comptenum"] = df["comptenum"].fillna("").str.strip(' "')
    jours = _dates(df["ecrituredate"])

    trouve = re.search(r"(\d{9})FEC(\d{8})", str(nom), re.IGNORECASE)
    siren, cloture = (trouve.group(1), _jour(trouve.group(2))) if trouve else (None, None)
    controles = []
    if jours.isna().all():
        raise FecIllisible("Aucune date d'écriture lisible.")
    if cloture is None or not _dans_exercice(jours, cloture).any():
        controles.append("Nom de fichier non conforme (SIREN + FEC + date) : clôture déduite des écritures."
                         if cloture is None else
                         "La date du nom de fichier ne correspond pas aux écritures : clôture déduite des écritures.")
        cloture = (jours.max() + pd.offsets.MonthEnd(0)).date()
    debut = jours[_dans_exercice(jours, cloture)].min()
    mois = (cloture.year - debut.year) * 12 + cloture.month - debut.month + 1

    # Un groupe par écriture ; le journal suffit à distinguer deux numérotations.
    ecritures = df[df["ecriturenum"].notna()].groupby(["journalcode", "ecriturenum"], dropna=False)["solde"].sum()
    # TVA collectée : celle des écritures de vente, pour ne pas compter les déclarations de TVA.
    vente = df["comptenum"].str.startswith("70").groupby([df["journalcode"], df["ecriturenum"]], dropna=False)
    tva = -int(df.loc[vente.transform("any") & df["comptenum"].str.startswith(("4457", "4458")), "solde"].sum()) / 100
    comptes = df.groupby("comptenum")["solde"].sum()
    soldes = {str(c): int(v) / 100 for c, v in comptes.items() if v}
    controles += _controles(df, jours, cloture, mois, faux_debit | faux_credit, int((ecritures != 0).sum()), soldes)
    return {"siren": siren, "ouverture": debut.date().isoformat(), "cloture": cloture.isoformat(), "mois": mois,
            "soldes": soldes, "tva": max(tva, 0), "controles": controles}


def _jour(texte):
    try:
        return date(int(texte[:4]), int(texte[4:6]), int(texte[6:]))
    except ValueError:
        return None


def _dans_exercice(jours, cloture):
    """Un exercice dure 24 mois au plus : les autres dates sont des erreurs de saisie."""
    fin = pd.Timestamp(cloture)
    return (jours <= fin) & (jours > fin - pd.DateOffset(months=24))


def _premiere_ligne(masque):
    return f"la première vers la ligne {int(masque.idxmax()) + 2}"  # l'en-tête est la ligne 1


def _controles(df, jours, cloture, mois, illisibles, desequilibrees, soldes):
    messages = []
    ecart = int(df["solde"].sum())
    if ecart:
        messages.append("Total débit et total crédit différents : écart de "
                        + f"{abs(ecart) / 100:,.2f}".replace(",", "\u202f").replace(".", ",")
                        + "\u00a0€. Vérifiez l'export, les ratios ne sont pas fiables.")
    if desequilibrees:
        messages.append(f"{desequilibrees} écriture(s) déséquilibrée(s).")
    if illisibles.any():
        messages.append(f"{int(illisibles.sum())} ligne(s) avec un montant illisible, compté pour zéro "
                        f"({_premiere_ligne(illisibles)}).")
    if jours.isna().any():
        messages.append(f"{int(jours.isna().sum())} date(s) d'écriture illisible(s) "
                        f"({_premiere_ligne(jours.isna())}).")
    hors = jours.notna() & ~_dans_exercice(jours, cloture)
    if hors.any():
        messages.append(f"{int(hors.sum())} ligne(s) datée(s) hors de l'exercice ({_premiere_ligne(hors)}).")
    if mois != 12:
        messages.append(f"Exercice de {mois} mois environ : les ratios en jours, la capacité de remboursement et la "
                        "tranche de CA sont ramenés à 12 mois.")
    if not any(c.startswith(("6", "7")) for c in soldes):
        messages.append("Comptes de charges et de produits soldés ou absents : résultat et marges non calculables.")
    if not any(c.startswith("10") for c in soldes):
        messages.append("Aucun solde en compte 10 (capital) : à-nouveaux sans doute absents, "
                        "ratios de bilan non fiables.")
    return messages


def _division(haut, bas, facteur=100):
    return round(facteur * haut / bas, 3) if bas else None


def bilan_depuis_fec(fec):
    """Ratios de même définition que la source INPI/BCE, à partir des soldes des comptes.

    La liasse fiscale demande des retraitements qu'un FEC ne contient pas (compensations par tiers,
    échéances) : de légers écarts avec les comptes déposés sont normaux."""
    soldes = fec["soldes"]
    pcg_2025 = fec["ouverture"] >= "2025-01-01"  # comptes 657, 747 et 757 du nouveau plan comptable
    annee = fec["mois"] / 12  # la source suppose des exercices de 12 mois

    def choisis(prefixes, sauf):
        return [v for c, v in soldes.items() if c.startswith(prefixes) and not c.startswith(tuple(sauf))]

    def s(*prefixes, sauf=()):  # solde débiteur net
        return sum(choisis(prefixes, sauf))

    def debiteurs(*prefixes, sauf=()):
        return sum(v for v in choisis(prefixes, sauf) if v > 0)

    def crediteurs(*prefixes, sauf=()):
        return -sum(v for v in choisis(prefixes, sauf) if v < 0)

    gestion = any(c.startswith(("6", "7")) for c in soldes)
    quote_part = s("747") if pcg_2025 else 0
    ca = -s("70")
    subventions = -(s("74") - quote_part)
    ebe = ca + subventions - s("71", "72") - s("60", "61", "62", "63", "64")
    resultat = -s("6", "7")
    courant = resultat + s("67", "77", "687", "787", "69")
    caf = resultat + s("68", "78", "79", "675", "775", "777")  # sans les transferts de charges, comme la source
    if pcg_2025:
        caf += s("657", "757", "747")

    capitaux = -s("10", "11", "12", "13", "14") + resultat
    emprunts = crediteurs("16", "17", "45")
    concours = crediteurs("51")
    dettes_court_terme = crediteurs("4", sauf=("45", "487", "49"))
    produits_avance = crediteurs("487")
    passif = capitaux - s("15") + emprunts + concours + dettes_court_terme + produits_avance
    stocks = s("3")
    creances = debiteurs("4", sauf=("49",)) + s("49")
    tresorerie = debiteurs("5", sauf=("59",)) + s("59")
    immobilisations = s("21", "22", "23", sauf=("232", "237"))

    bilan = {
        "date_cloture_exercice": fec["cloture"], "type_bilan": "FEC", "confidentiality": "Public",
        "mois": fec["mois"],
        "autonomie_financiere": _division(capitaux, passif),
        "taux_d_endettement": _division(emprunts + concours, capitaux),
        "ratio_de_liquidite": _division(
            stocks + creances - debiteurs("486") + tresorerie, dettes_court_terme + concours),
        "ratio_de_vetuste": _division(immobilisations + s("281", "282", "291", "292", "293"), immobilisations),
    }
    if gestion:
        bilan |= {
            "chiffre_d_affaires": round(ca, 2), "ca_annuel": round(ca / annee, 2),
            "ebe": round(ebe, 2), "resultat_net": round(resultat, 2),
            "marge_ebe": _division(ebe, ca + subventions),
            "resultat_courant_avant_impots_sur_ca": _division(courant, ca + subventions),
            "caf_sur_ca": _division(caf, ca + subventions),
            "capacite_de_remboursement": _division(emprunts, caf / annee, 1),
            "poids_bfr_exploitation_sur_ca_jours": _division(
                stocks + creances - dettes_court_terme - produits_avance, ca, 360 * annee),
            "credit_clients_jours": _division(debiteurs("41"), ca + fec["tva"], 360 * annee),
            "rotation_des_stocks_jours": _division(s("3", sauf=("39",)), ca, 360 * annee),
        }
    return bilan


def regrouper(fecs):
    """Réunit les exercices d'une même entreprise. Renvoie une liste de dossiers, sans nom réel."""
    dossiers = {}
    for n, fec in enumerate(fecs):
        vide = {"siren": fec["siren"], "bilans": {}, "controles": {}}
        d = dossiers.setdefault(fec["siren"] or f"sans numéro {n + 1}", vide)
        d["controles"][fec["cloture"]] = list(fec["controles"])
        if fec["cloture"] in d["bilans"]:
            d["controles"][fec["cloture"]].append("Deux fichiers pour cet exercice : seul le dernier est utilisé.")
        d["bilans"][fec["cloture"]] = bilan_depuis_fec(fec)
    return [{"nom": f"Dossier {i}", "siren": d["siren"], "controles": d["controles"],
             "bilans": [d["bilans"][c] for c in sorted(d["bilans"], reverse=True)]}
            for i, d in enumerate(dossiers.values(), 1)]
