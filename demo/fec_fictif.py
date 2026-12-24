"""FEC entièrement fictifs, fabriqués en mémoire pour l'exemple et les tests."""

COLONNES = ("JournalCode", "JournalLib", "EcritureNum", "EcritureDate", "CompteNum", "CompteLib", "CompAuxNum",
            "CompAuxLib", "PieceRef", "PieceDate", "EcritureLib", "Debit", "Credit", "EcritureLet", "DateLet",
            "ValidDate", "Montantdevise", "Idevise")


def creer(siren="000000018", annee=2023, ventes=400_000, achats=160_000, services=60_000, salaires=100_000,
          separateur="\t", encodage="utf-8", taux_tva=0.2):
    """Renvoie (nom de fichier, octets) d'un FEC équilibré, à-nouveaux compris."""
    tva_ventes, tva_achats = taux_tva * ventes, 0.2 * (achats + services)
    ecritures = [
        ("AN", "0101", {"101300": -50_000, "106100": -5_000, "164000": -60_000, "215400": 100_000, "281540": -20_000,
                        "370000": 15_000, "411000": 30_000, "401000": -25_000, "512000": 15_000}),
        ("VE", "0630", {"411000": ventes + tva_ventes, "707000": -ventes, "445710": -tva_ventes}),
        ("AC", "0630", {"607000": achats, "613000": services, "445660": tva_achats,
                        "401000": -(achats + services + tva_achats)}),
        ("OD", "1231", {"641000": salaires, "645000": 0.4 * salaires, "431000": -0.4 * salaires, "512000": -salaires}),
        ("BQ", "1031", {"512000": ventes + tva_ventes, "411000": -(ventes + tva_ventes)}),
        ("BQ", "1130", {"401000": achats + services + tva_achats, "512000": -(achats + services + tva_achats)}),
        ("BQ", "1215", {"445710": tva_ventes, "445660": -tva_achats, "512000": tva_achats - tva_ventes}),
        ("BQ", "1231", {"164000": 10_000, "661000": 2_000, "512000": -12_000}),
        ("OD", "1231", {"681000": 10_000, "281540": -10_000}),
    ]
    lignes = [separateur.join(COLONNES)]
    for n, (journal, jour, comptes) in enumerate(ecritures, 1):
        for compte, montant in comptes.items():
            debit, credit = (f"{max(x, 0):.2f}".replace(".", ",") for x in (montant, -montant))
            lignes.append(separateur.join([journal, "Journal", str(n), f"{annee}{jour}", compte, "Compte", "AUX1",
                                           "NOM DE TIERS FICTIF", f"P{n}", f"{annee}{jour}", "LIBELLÉ FICTIF",
                                           debit, credit, "", "", f"{annee}1231", "", ""]))
    return f"{siren}FEC{annee}1231.txt", "\r\n".join(lignes).encode(encodage)


def exemples():
    """Deux entreprises fictives, dont une sur trois exercices."""
    return [creer(annee=2021, ventes=360_000), creer(annee=2022, ventes=385_000), creer(annee=2023),
            creer(siren="000000026", annee=2023, ventes=900_000, achats=520_000, salaires=190_000)]
