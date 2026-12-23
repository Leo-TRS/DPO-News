"""Stockage SQLite des fiches et requêtes du dashboard."""
import json
import sqlite3
import threading
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .filtre import meme_sujet

SCHEMA = """
CREATE TABLE IF NOT EXISTS fiches (
  id TEXT PRIMARY KEY, genre TEXT NOT NULL, titre TEXT NOT NULL, url TEXT, source TEXT,
  publie TEXT NOT NULL, jour TEXT NOT NULL, vu TEXT NOT NULL,
  statut TEXT, categorie TEXT, extrait TEXT, donnees TEXT, via TEXT, groupe TEXT, secteur TEXT,
  pays TEXT, comptes INTEGER, sensible INTEGER, banque INTEGER, doublon_de TEXT);
CREATE INDEX IF NOT EXISTS i_jour ON fiches (jour);
CREATE INDEX IF NOT EXISTS i_doublon ON fiches (doublon_de);
"""
CHAMPS = ("id genre titre url source publie jour vu statut categorie extrait donnees via groupe secteur pays "
          "comptes sensible banque doublon_de").split()
# Une source peut corriger une fiche (revendication confirmée, données ajoutées) sans effacer ce qu'elle ignore.
MAJ = """ON CONFLICT(id) DO UPDATE SET titre=excluded.titre, statut=excluded.statut,
  url=CASE WHEN excluded.url LIKE 'https://bonjourlafuite.eu.org/%' THEN url ELSE excluded.url END,
  extrait=COALESCE(NULLIF(excluded.extrait,''), extrait), via=COALESCE(NULLIF(excluded.via,''), via),
  donnees=CASE WHEN excluded.donnees='[]' THEN donnees ELSE excluded.donnees END,
  secteur=COALESCE(NULLIF(excluded.secteur,''), secteur), pays=COALESCE(NULLIF(excluded.pays,''), pays),
  comptes=COALESCE(excluded.comptes, comptes), sensible=MAX(sensible, excluded.sensible), banque=excluded.banque"""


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
            f = dict(r, donnees=json.loads(r["donnees"]))
            f["aussi"] = [dict(a) for a in self.lire("SELECT source, url FROM fiches WHERE doublon_de=?", (r["id"],))] if r["genre"] == "article" else []
            resultat.append(f)
        return {"total": total, "fiches": resultat}

    def statistiques(self, france=True):
        pays = "AND pays='FR'" if france else ""
        auj = date.today()

        def compte(condition, debut, fin):
            """Fiches dont le jour est dans ]auj-debut, auj-fin]."""
            return self.lire(f"SELECT COUNT(*) n FROM fiches WHERE {condition} {pays} AND jour>? AND jour<=?",
                             (str(auj - timedelta(days=debut)), str(auj - timedelta(days=fin))))[0]["n"]

        def indicateur(condition):
            return {"valeur": compte(condition, 30, 0), "avant": compte(condition, 60, 30)}

        fuite = "genre='fuite' AND statut='confirmee'"
        if france:  # Have I Been Pwned reprend des fuites déjà recensées : ne pas les compter deux fois
            fuite += " AND source='Bonjour la fuite'"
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
            "rancons": indicateur("genre='rancon'"),
            "banque": indicateur("genre<>'article' AND banque=1"),
            "mois": [{"mois": x, "n": par_mois.get(x, 0)} for x in mois],
            "types": [{"nom": k, "n": n} for k, n in types.most_common(7)], "fuites_90j": n_fuites,
            "groupes": [dict(g) for g in groupes],
        }
