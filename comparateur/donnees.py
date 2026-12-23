"""Accès aux données publiques et au mode démo."""
import json
import re
import ssl
import time
from datetime import date
from pathlib import Path

import duckdb
import requests
import truststore
from requests.adapters import HTTPAdapter

from .analyse import QUANTILES, ancien_naf, bornes_tranche, codes_naf, nombre

RACINE = Path(__file__).resolve().parent.parent
DEMO = RACINE / "demo"
CACHE = RACINE / "data" / "secteurs.csv"

TAILLE_MAX = 100_000_000  # octets ; le fichier sectoriel en fait environ 12 millions
AGE_MAX = 180 * 24 * 3600  # le fichier sectoriel est rafraîchi tous les six mois

URL_RATIOS = "https://data.economie.gouv.fr/api/records/1.0/search/"
URL_SECTEURS = ("https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
                "ratios_inpi_bce_sectors/exports/csv?delimiter=%3B")
URL_ANNUAIRE = "https://recherche-entreprises.api.gouv.fr/search"


class DonneesIndisponibles(Exception):
    """Message destiné à l'utilisateur."""


class _CertificatsDuSysteme(HTTPAdapter):
    """Vérifie les connexions avec les certificats de Windows ou macOS.

    Des antivirus et des réseaux d'entreprise ajoutent leur certificat au système :
    sans cela, Python refuserait toutes les connexions."""

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        super().init_poolmanager(*args, **kwargs)


def _get(url, **options):
    session = requests.Session()
    session.mount("https://", _CertificatsDuSysteme())
    return session.get(url, **options)


def _json(url, params):
    try:
        r = _get(url, params=params, timeout=20)
        r.raise_for_status()
        reponse = r.json()
        if not isinstance(reponse, dict):
            raise ValueError("réponse inattendue")
        return reponse
    except (requests.RequestException, ValueError) as e:
        raise DonneesIndisponibles(f"Le service public ne répond pas ({type(e).__name__}).") from e


def _date_valide(texte):
    try:
        return bool(date.fromisoformat(str(texte)[:10]))
    except ValueError:
        return False


def rechercher(texte):
    """Entreprises correspondant à un nom ou à un SIREN : (liste de fiches, nombre total)."""
    rep = _json(URL_ANNUAIRE, {"q": texte, "per_page": 20})
    fiches = [{"siren": x["siren"], "nom": x.get("nom_complet") or x["siren"],
               "naf": x.get("activite_principale") or "",
               "commune": (x.get("siege") or {}).get("libelle_commune") or "",
               "fermee": x.get("etat_administratif") == "C"}
              for x in rep.get("results") or [] if x.get("siren")]
    return fiches, rep.get("total_results") or len(fiches)


def charger_entreprise(siren, demo=False, fiche=None):
    """Renvoie {'nom', 'naf', 'bilans'} ; bilans triés du plus récent au plus ancien."""
    if demo:
        entreprises = json.loads((DEMO / "entreprises.json").read_text(encoding="utf-8"))
        if siren not in entreprises:
            raise DonneesIndisponibles("Ce SIREN n'existe pas dans la démo.")
        e = entreprises[siren]
    else:
        fiche = fiche or next((x for x in rechercher(siren)[0] if x["siren"] == siren), None)
        if fiche is None:
            raise DonneesIndisponibles("Entreprise introuvable.")
        rep = _json(URL_RATIOS, {"dataset": "ratios_inpi_bce", "q": f"siren:{siren}", "rows": 50})
        e = {"nom": fiche["nom"], "naf": fiche["naf"],
             "bilans": [x.get("fields") or {} for x in rep.get("records") or []]}
    bilans = sorted((b for b in e["bilans"] if _date_valide(b.get("date_cloture_exercice"))),
                    key=lambda b: b["date_cloture_exercice"], reverse=True)
    if not bilans:
        raise DonneesIndisponibles("Aucun compte public : ils sont absents ou confidentiels.")
    return {**e, "bilans": bilans}


def fichier_secteurs(demo=False):
    """Chemin du CSV sectoriel ; environ 12 Mo, gardé en cache.

    Si le rafraîchissement échoue, l'ancienne copie continue de servir."""
    if demo:
        return DEMO / "secteurs.csv"
    if not CACHE.exists() or time.time() - CACHE.stat().st_mtime > AGE_MAX:
        CACHE.parent.mkdir(exist_ok=True)
        partiel = CACHE.with_suffix(".part")
        try:
            with _get(URL_SECTEURS, timeout=60, stream=True) as r:
                r.raise_for_status()
                recu = 0
                with partiel.open("wb") as f:
                    for bloc in r.iter_content(1 << 16):
                        recu += len(bloc)
                        if recu > TAILLE_MAX:
                            raise DonneesIndisponibles("Fichier sectoriel anormalement gros.")
                        f.write(bloc)
            Secteurs(partiel)  # un fichier illisible ne remplace jamais le cache
            partiel.replace(CACHE)
        except (requests.RequestException, OSError, DonneesIndisponibles) as e:
            partiel.unlink(missing_ok=True)
            if not CACHE.exists():
                raise DonneesIndisponibles("Données sectorielles indisponibles pour le moment.") from e
    return CACHE


def _id(nom):
    """Protège un nom de colonne venu du fichier avant de l'insérer en SQL."""
    return '"' + nom.replace('"', '""') + '"'


class Secteurs:
    """Interroge en SQL les percentiles par secteur, tranche de CA et exercice."""

    def __init__(self, chemin):
        self.db = duckdb.connect()
        try:
            self.db.execute("CREATE TABLE s AS SELECT * FROM read_csv(?, all_varchar=true, header=true)",
                            [str(chemin)])
        except duckdb.Error as e:
            raise DonneesIndisponibles("Le fichier sectoriel est illisible.") from e
        self.colonnes = [c[0] for c in self.db.execute("DESCRIBE s").fetchall()]
        # Les colonnes d'identification sont reconnues par leur contenu :
        # leur nom exact n'est pas documenté sur la fiche du jeu de données.
        ids = [c for c in self.colonnes if not re.search(r"_q\d+$", c)]
        self.col_annee = next((c for c in ids if "exercice" in c.lower()), None)
        self.col_tranche = self._trouver(ids, lambda v: bornes_tranche(v) is not None
                                         and bool(re.search(r"[<>≤≥\-]", v)), 0.3)
        self.col_naf = self._trouver([c for c in ids if c not in (self.col_annee, self.col_tranche)],
                                     lambda v: v == "*" or bool(codes_naf(v)), 0.8, prefere="naf")
        if not (self.col_annee and self.col_naf):
            raise DonneesIndisponibles("Format du fichier sectoriel non reconnu. Colonnes : "
                                       + ", ".join(ids))

    def _trouver(self, colonnes, test, seuil, prefere=None):
        if prefere:
            colonnes = sorted(colonnes, key=lambda c: prefere not in c.lower())
        for c in colonnes:
            vals = [x[0] for x in self.db.execute(
                f"SELECT DISTINCT {_id(c)} FROM s WHERE {_id(c)} IS NOT NULL LIMIT 500").fetchall()]  # noqa: S608
            if vals and sum(map(test, vals)) / len(vals) >= seuil:
                return c
        return None

    def cohorte(self, naf, ca, annee):
        """Cherche la cohorte la plus proche : NAF précis d'abord, puis exercice le plus proche.

        Sans CA connu (souvent confidentiel, et noté 0 dans la source) ou sans groupe de même
        taille, on se rabat sur le groupe « toutes tailles » du secteur, noté '*'."""
        naf = ancien_naf(naf)[0]
        if ca is not None and ca > 0:
            trouvee = self._chercher(naf, annee, lambda t: (b := bornes_tranche(t)) is not None
                                     and b[0] <= ca < b[1])
            if trouvee:
                return trouvee
        return self._chercher(naf, annee, lambda t: t == "*")

    def _chercher(self, naf, annee, convient):
        naf_sql, annee_sql = _id(self.col_naf), _id(self.col_annee)
        for code in codes_naf(naf):
            curseur = self.db.cursor().execute(  # un curseur par recherche : Streamlit peut en lancer plusieurs
                f"""SELECT * FROM s
                    WHERE upper(replace({naf_sql}, '.', '')) = ?
                      AND TRY_CAST(left({annee_sql}, 4) AS INTEGER) IS NOT NULL
                    ORDER BY abs(TRY_CAST(left({annee_sql}, 4) AS INTEGER) - ?) NULLS LAST,
                             {annee_sql} DESC""",  # noqa: S608
                [code, annee])
            noms = [d[0] for d in curseur.description]  # casse d'origine, utile pour les colonnes d'identification
            for ligne in (dict(zip(noms, x, strict=True)) for x in curseur.fetchall()):
                tranche = str(ligne[self.col_tranche]).strip() if self.col_tranche else "*"
                if self.col_tranche and not convient(tranche):
                    continue
                return {"code": code, "annee": int(ligne[self.col_annee][:4]),
                        "tranche": "toutes tailles" if tranche == "*" else tranche,
                        "taille": nombre(ligne.get("cohorte")),
                        "ligne": ligne}
        return None


def quantiles(cohorte, ratio):
    ligne = {k.lower(): v for k, v in cohorte["ligne"].items()}
    return tuple(nombre(ligne.get(f"{ratio}_q{q}")) for q in QUANTILES)
