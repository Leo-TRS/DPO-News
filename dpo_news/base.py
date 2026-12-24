"""Stockage SQLite des fiches et requêtes du dashboard."""
import json
import re
import sqlite3
import threading
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .filtre import meme_sujet
from .secteurs import ascii_, simplifier

SCHEMA = """
CREATE TABLE IF NOT EXISTS fiches (
  id TEXT PRIMARY KEY, genre TEXT NOT NULL, titre TEXT NOT NULL, url TEXT, source TEXT,
  publie TEXT NOT NULL, jour TEXT NOT NULL, vu TEXT NOT NULL,
  statut TEXT, categorie TEXT, extrait TEXT, donnees TEXT, via TEXT, groupe TEXT, secteur TEXT,
  pays TEXT, comptes INTEGER, sensible INTEGER, banque INTEGER, doublon_de TEXT, site TEXT, sources TEXT, volume TEXT);
CREATE TABLE IF NOT EXISTS icones (cle TEXT PRIMARY KEY, image BLOB, type TEXT, vu INTEGER);
CREATE TABLE IF NOT EXISTS presentations (cle TEXT PRIMARY KEY, contenu TEXT, vu INTEGER);
CREATE TABLE IF NOT EXISTS precisions (id TEXT PRIMARY KEY, contenu TEXT, vu INTEGER);
CREATE INDEX IF NOT EXISTS i_jour ON fiches (jour);
CREATE INDEX IF NOT EXISTS i_doublon ON fiches (doublon_de);
"""
CHAMPS = ("id genre titre url source publie jour vu statut categorie extrait donnees via groupe secteur pays "
          "comptes sensible banque doublon_de site sources volume").split()
# Une source peut corriger une fiche (revendication confirmée, données ajoutées) sans effacer ce qu'elle ignore.
MAJ = """ON CONFLICT(id) DO UPDATE SET titre=excluded.titre, statut=excluded.statut,
  url=CASE WHEN excluded.url LIKE 'https://bonjourlafuite.eu.org/%' THEN url ELSE excluded.url END,
  extrait=COALESCE(NULLIF(excluded.extrait,''), extrait), via=COALESCE(NULLIF(excluded.via,''), via),
  donnees=CASE WHEN excluded.donnees='[]' THEN donnees ELSE excluded.donnees END,
  secteur=COALESCE(NULLIF(excluded.secteur,''), secteur), pays=COALESCE(NULLIF(excluded.pays,''), pays),
  sources=CASE WHEN length(excluded.sources)<length(COALESCE(sources,'')) THEN sources ELSE excluded.sources END,
  volume=COALESCE(NULLIF(excluded.volume,''), volume), site=COALESCE(NULLIF(excluded.site,''), site), comptes=COALESCE(excluded.comptes, comptes), sensible=MAX(sensible, excluded.sensible), banque=excluded.banque"""


def jour_local(publie):
    if len(publie) == 10:
        return publie
    return datetime.fromisoformat(publie).astimezone().date().isoformat()


class Base:
    def __init__(self, chemin):
        if chemin != ":memory:":
            Path(chemin).parent.mkdir(parents=True, exist_ok=True)
        self.verrou = threading.RLock()
        self.cx = sqlite3.connect(chemin, check_same_thread=False)
        self.cx.row_factory = sqlite3.Row
        # LIKE de SQLite ignore la casse seulement en ASCII : « Île » doit trouver « île ».
        self.cx.create_function("contient", 2, lambda t, q: q in (t or "").casefold(), deterministic=True)
        self.cx.executescript(SCHEMA)
        presentes = {c["name"] for c in self.cx.execute("PRAGMA table_info(fiches)")}
        for colonne in {"site", "sources", "volume"} - presentes:  # base créée par une version plus ancienne
            self.cx.execute(f"ALTER TABLE fiches ADD COLUMN {colonne} TEXT")

    def lire(self, sql, params=()):
        with self.verrou:
            return self.cx.execute(sql, params).fetchall()

    def ajouter(self, fiches):
        """Insère ou met à jour ; renvoie le nombre de fiches nouvelles."""
        maintenant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        nouvelles = 0
        with self.verrou, self.cx:
            for f in fiches:
                f = {**dict.fromkeys(CHAMPS), **f, "vu": maintenant, "jour": jour_local(f["publie"])}
                f["donnees"] = json.dumps(f["donnees"] or [], ensure_ascii=False)
                f["sources"] = json.dumps(f["sources"] or [], ensure_ascii=False)
                f["sensible"], f["banque"] = int(bool(f["sensible"])), int(bool(f["banque"]))
                if not self.cx.execute("SELECT 1 FROM fiches WHERE id=?", (f["id"],)).fetchone():
                    nouvelles += 1
                    if f["genre"] == "article":
                        f["doublon_de"] = self._doublon(f)
                self.cx.execute(f"INSERT INTO fiches ({','.join(CHAMPS)}) VALUES ({','.join(':' + c for c in CHAMPS)}) {MAJ}", f)
        return nouvelles

    def _doublon(self, f):
        j = date.fromisoformat(f["jour"])
        for r in self.cx.execute(
                "SELECT id, titre FROM fiches WHERE genre='article' AND doublon_de IS NULL AND source<>? AND jour BETWEEN ? AND ?",
                (f["source"], str(j - timedelta(days=3)), str(j + timedelta(days=3)))):
            if meme_sujet(f["titre"], r["titre"]):
                return r["id"]
        return None

    def fiches(self, genre="", statut="", france=False, banque=False, sensible=False, q="", jours=0, limite=60, debut=0):
        ou, p = ["doublon_de IS NULL"], []
        for condition, sql, valeur in (
                (genre, "genre=?", genre), (statut, "statut=?", statut),
                (jours, "jour>=?", str(date.today() - timedelta(days=jours)))):
            if condition:
                ou.append(sql)
                p.append(valeur)
        ou += [sql for actif, sql in ((france, "pays='FR'"), (banque, "banque=1"), (sensible, "sensible=1")) if actif]
        for mot in q.casefold().split():
            ou.append("contient(titre||' '||COALESCE(via,'')||' '||COALESCE(groupe,'')||' '||COALESCE(extrait,'')||' '||donnees||' '||source, ?)")
            p.append(mot)
        filtre = " AND ".join(ou)
        total = self.lire(f"SELECT COUNT(*) n FROM fiches WHERE {filtre}", p)[0]["n"]
        lignes = self.lire(
            f"""SELECT * FROM fiches WHERE {filtre}
                ORDER BY jour DESC, CASE genre WHEN 'fuite' THEN 0 WHEN 'article' THEN 1 ELSE 2 END, publie DESC, titre
                LIMIT ? OFFSET ?""", (*p, limite, debut))
        resultat = []
        for r in lignes:
            f = self._ouvrir(r)
            f["aussi"] = [dict(a) for a in self.lire("SELECT source, url FROM fiches WHERE doublon_de=?", (r["id"],))] if r["genre"] == "article" else []
            resultat.append(f)
        return {"total": total, "fiches": resultat}

    @staticmethod
    def _ouvrir(r):
        return dict(r, donnees=json.loads(r["donnees"]), sources=json.loads(r["sources"] or "[]"))

    def fiche(self, id_fiche):
        """Une fiche avec ses articles de presse et ses incidents liés, ou None."""
        lignes = self.lire("SELECT * FROM fiches WHERE id=? AND genre<>'article'", (id_fiche,))
        if not lignes:
            return None
        f = self._ouvrir(lignes[0])
        champ = "via" if f["via"] else "groupe"
        f["liees"] = [dict(r) for r in self.lire(
            f"SELECT id, titre, jour, genre FROM fiches WHERE {champ}=? AND titre<>? AND genre=? ORDER BY jour DESC, titre",
            (f[champ], f["titre"], f["genre"]))] if f[champ] else []
        f["autres"] = [dict(r) for r in self.lire(
            "SELECT id, titre, jour, genre FROM fiches WHERE titre=? COLLATE NOCASE AND id<>? AND genre<>'article' ORDER BY jour DESC",
            (f["titre"], f["id"]))]
        f["presse"] = self._presse(f)
        f["societes"] = self._societes(f)
        return f

    def _societes(self, f):
        """Prestataire en cause et organisations touchées par lui, à 60 jours près."""
        def cle(nom):
            return re.sub(r"^groupe(?=.{4})", "", simplifier(nom))
        j = date.fromisoformat(f["jour"])
        proches = self.lire("SELECT id, titre, via, jour FROM fiches WHERE genre='fuite' AND via<>'' AND id<>? AND jour BETWEEN ? AND ? ORDER BY jour DESC, titre",
                            (f["id"], str(j - timedelta(days=60)), str(j + timedelta(days=60))))
        en_cause = f["via"] or f["titre"]  # la fiche peut être celle du prestataire lui-même
        clients = {r["titre"]: dict(id=r["id"], titre=r["titre"], jour=r["jour"]) for r in reversed(proches) if cle(r["via"]) == cle(en_cause)}
        clients.pop(f["titre"], None)
        propre = next((r["id"] for r in self.lire("SELECT id, titre FROM fiches WHERE genre<>'article' AND jour BETWEEN ? AND ?",
                       (str(j - timedelta(days=60)), str(j + timedelta(days=60)))) if cle(r["titre"]) == cle(f["via"])), "") if f["via"] else ""
        return {"prestataire": f["via"] or (f["titre"] if clients else ""), "prestataire_id": propre, "est_prestataire": bool(clients) and not f["via"],
                "clients": sorted(clients.values(), key=lambda c: (c["jour"], c["titre"]), reverse=True)}

    def _presse(self, f):
        """Articles dont le titre cite l'organisation ou son prestataire, à 45 jours près."""
        organisation = re.sub(r"^(commune|ville|mairie) (de |du |des |d')", "", ascii_(f["titre"]), flags=re.I)
        organisation = re.sub(r"^(www\.)?([a-z0-9-]{4,})\.[a-z]{2,4}$", r"\2", organisation, flags=re.I)  # isoskele.fr → isoskele
        noms = [organisation, ascii_(f["via"] or "")]
        # Un nom court est souvent un mot courant (Free, Quick) : on exige alors la même casse.
        motifs = [re.compile(rf"(?<!\w){re.escape(n)}(?!\w)", re.I if len(n) > 5 else 0) for n in noms if len(n) > 2]
        j = date.fromisoformat(f["jour"])
        articles = self.lire("SELECT titre, url, source, jour, extrait FROM fiches WHERE genre='article' AND jour BETWEEN ? AND ? ORDER BY jour DESC",
                             (str(j - timedelta(days=45)), str(j + timedelta(days=45))))
        return [dict(a, directe=True) for m in motifs[:1] for a in articles if m.search(ascii_(a["titre"]))][:6] or \
               [dict(a) for m in motifs[1:] for a in articles if m.search(ascii_(a["titre"]))][:6]

    @staticmethod
    def _confirmees(france):
        # Have I Been Pwned reprend des fuites françaises déjà recensées : ne pas les compter deux fois.
        return "genre='fuite' AND statut='confirmee'" + (" AND source='Bonjour la fuite'" if france else "")

    def frise(self, france=True, jours=60):
        """Un élément par incident, mêmes critères que les chiffres de `statistiques`."""
        lignes = self.lire(f"""SELECT id, titre, jour, genre, via, groupe, sensible FROM fiches
            WHERE (({self._confirmees(france)}) OR genre='rancon') {"AND pays='FR'" if france else ""} AND jour>? AND jour<=?
            ORDER BY jour, genre, via<>'', titre""", (str(date.today() - timedelta(days=jours)), str(date.today())))
        return [dict(r) for r in lignes]

    def statistiques(self, france=True):
        pays = "AND pays='FR'" if france else ""
        auj = date.today()

        def compte(condition, debut, fin):
            """Fiches dont le jour est dans ]auj-debut, auj-fin]."""
            return self.lire(f"SELECT COUNT(*) n FROM fiches WHERE {condition} {pays} AND jour>? AND jour<=?",
                             (str(auj - timedelta(days=debut)), str(auj - timedelta(days=fin))))[0]["n"]

        def indicateur(condition):
            return {"valeur": compte(condition, 30, 0), "avant": compte(condition, 60, 30)}

        # Hors de France, ransomware.live ne donne que les cas récents : pas de comparaison tant que l'historique manque.
        premier = self.lire("SELECT MIN(jour) j FROM fiches WHERE genre='rancon' AND pays<>'FR'")[0]["j"]
        partiel = premier if not france and premier and premier > str(auj - timedelta(days=60)) else None

        fuite = self._confirmees(france)
        # Douze mois glissants, mois sans fuite compris.
        mois, a, m = [], auj.year, auj.month
        for _ in range(12):
            mois.insert(0, f"{a}-{m:02}")
            a, m = (a, m - 1) if m > 1 else (a - 1, 12)
        par_mois = dict(tuple(r) for r in self.lire(
            f"SELECT substr(jour,1,7), COUNT(*) FROM fiches WHERE {fuite} {pays} AND jour>=? GROUP BY 1", (mois[0],)))
        depuis = str(auj - timedelta(days=90))
        types, n_fuites = Counter(), 0
        for r in self.lire(f"SELECT donnees FROM fiches WHERE {fuite} {pays} AND jour>?", (depuis,)):
            n_fuites += 1
            types.update({t[:1].upper() + t[1:] for t in json.loads(r["donnees"])})
        groupes = self.lire(f"""SELECT groupe nom, COUNT(*) n FROM fiches WHERE genre='rancon' {pays} AND jour>?
                                GROUP BY groupe ORDER BY n DESC, nom LIMIT 6""", (depuis,))
        return {
            "fuites": indicateur(fuite), "sensibles": indicateur(fuite + " AND sensible=1"),
            "rancons": {**indicateur("genre='rancon'"), "depuis": partiel},
            "banque": {**indicateur("genre<>'article' AND banque=1"), "depuis": partiel},
            "mois": [{"mois": x, "n": par_mois.get(x, 0)} for x in mois],
            "types": [{"nom": k, "n": n} for k, n in types.most_common(7)], "fuites_90j": n_fuites,
            "groupes": [dict(g) for g in groupes],
        }
