"""Qui est l'organisation ? Présentation courte, toujours reprise d'une source citée.

Wikipédia d'abord, si le nom est exact et que la page décrit bien une organisation ;
sinon la description que l'organisation publie sur son propre site ; sinon rien.
"""
import html
import json
import re
import threading
import time
import urllib.error
from urllib.parse import urlencode

from .icones import JOUR, _MAIRIE, domaine, trouver_domaine
from .secteurs import simplifier
from .sources import couper, telecharger, texte_brut
from .web import lire_page

_ORGANISATION = re.compile(
    r"entreprise|soci[ée]t[ée]|\bgroupe\b|cha[îi]ne de|marque|enseigne|banque|assur|mutuelle|associati|f[ée]d[ée]ration|organis|"
    r"[ée]tablissement|universit|[ée]cole|lyc[ée]e|h[ôo]pita|hospitali|clinique|[ée]diteur|fabricant|constructeur|distribut|op[ée]rateur|"
    r"plate-?forme|site (web|internet|de|d')|magazine|journal|quotidien|m[ée]dia|agence|administration|institut|minist[èe]re|collectivit|"
    r"commune fran|d[ée]partement|r[ée]gion|intercommunal|syndicat|\bclub\b|mus[ée]e|service|start-?up|fintech|magasin|r[ée]seau|"
    r"compagnie|coop[ée]rative|fondation|organisme|logiciel|application|cabinet|laboratoire|parc d", re.I)
_AUTRE = re.compile(
    r"homonymie|\bfilm|album|chanson|\broman\b|t[ée]l[ée]film|s[ée]rie|pr[ée]nom|patronyme|nom de famille|personnage|jeu vid[ée]o|esp[èe]ce|"
    r"groupe (de (musique|rock|metal|rap|pop)|musical|ethnique)|chant(eu|re)|act(eur|rice)|village|localit[ée]|mythologi|divinit|m[ée]tier|"
    r"n[ée]e? (le|en|à) |homme |femme |fondat(eur|rice) d", re.I)
_SANS_NOM = re.compile(r"^(unknown|company #|n/?a$|confidential)|\*{2,}", re.I)
_PAGE_VIDE = re.compile(r"just a moment|domain (name )?(is )?for sale|domaine .{0,20}à vendre|access denied|captcha|enable javascript|"
                        r"lorem ipsum|wordpress site|404|403|coming soon|page introuvable", re.I)


# Prestataires fréquents, absents de Wikipédia en français et dont le site est en anglais : résumé de ce site.
_RESUMES = {"yotpo": ("Yotpo édite des logiciels pour les boutiques en ligne : collecte d'avis clients et programmes de fidélité. "
                      "Les marques lui confient donc les coordonnées et des informations d'achat de leurs clients.", "yotpo.com")}


# --- Wikipédia et Wikidata ---
_tour = threading.Lock()
_prochain = 0.0


def _api(site, **params):
    """Un seul appel à la fois, espacés, et une vraie pause si Wikimédia la demande."""
    global _prochain
    with _tour:
        attente = _prochain - time.monotonic()
        if attente > 5:
            raise OSError("Wikimédia demande une pause")
        time.sleep(max(0, attente))
        _prochain = time.monotonic() + 0.6
        try:
            return json.loads(telecharger(f"https://{site}/w/api.php?{urlencode({'format': 'json', 'formatversion': 2, **params})}")[0])
        except urllib.error.HTTPError as e:
            if e.code in (429, 503):
                delai = e.headers.get("Retry-After", "")
                _prochain = time.monotonic() + (int(delai) if delai.isdigit() else 60)
            raise


def nettoyer(texte, longueur=480):
    """Premières phrases, sans prononciation ni parenthèse vide."""
    texte = re.sub(r"\s*\([^()]*[/\[][^()]*[ˈəɛɔʁʃʒɑ̃œøɲŋɪʊː][^()]*\)|\s*\[[^\]]*\]|\s*/[^/\s]*[ˈəɛɔʁʃʒɪʊ][^/]*/", "", texte)
    texte = re.sub(r"\(\s*[,;]?\s*\)", "", texte)
    texte = re.sub(r"\s+", " ", texte).replace(" ,", ",").strip()
    garde = ""
    for phrase in re.split(r"(?<=[\w)»%]{2}\.)\s+(?=[A-ZÀ-ÝŒ«])", texte):
        if garde and len(garde) + len(phrase) > longueur:
            break
        garde = f"{garde} {phrase}".strip()
    return couper(garde, longueur + 150)


def convient(page, nom, commune=False):
    """La page porte-t-elle ce nom exact et parle-t-elle bien d'une organisation (ou d'une commune) ?"""
    if page.get("missing") or "disambiguation" in page.get("pageprops", {}) or not page.get("extract"):
        return False
    titre = re.sub(r"\s*\([^)]*\)$", "", page["title"])
    if simplifier(nom) not in {simplifier(titre), *map(simplifier, page.get("alias", []))}:
        return False
    description = page.get("description") or page["extract"][:200]
    if commune:
        return bool(re.search(r"commune fran|ville .*fran", description, re.I))
    return bool(_ORGANISATION.search(description)) and not _AUTRE.search(description)


def _pages(nom, commune):
    """Pages candidates, de la plus précise à la moins précise."""
    commun = dict(action="query", prop="extracts|pageprops|description|info", inprop="url", exintro=1, explaintext=1, exlimit="max")
    titres = [nom] if commune else [f"{nom} (entreprise)", nom]
    r = _api("fr.wikipedia.org", titles="|".join(titres), redirects=1, **commun).get("query", {})
    par_titre = {p["title"]: p for p in r.get("pages", [])}
    vers = {x["from"]: x["to"] for x in r.get("normalized", []) + r.get("redirects", [])}
    for t in titres:
        depart = t
        while t in vers and vers[t] != t:
            t = vers.pop(t)
        if t in par_titre:
            yield {**par_titre[t], "alias": [re.sub(r" \(entreprise\)$", "", depart)]}
    if not commune:
        r = _api("fr.wikipedia.org", generator="search", gsrsearch=nom, gsrlimit=4, **commun).get("query", {})
        yield from sorted(r.get("pages", []), key=lambda p: p["index"])


def _valeurs(entite, propriete):
    """Valeurs en vigueur d'une propriété, la plus récente d'abord."""
    lignes = [d for d in entite.get("claims", {}).get(propriete, [])
              if d["rank"] != "deprecated" and "P582" not in d.get("qualifiers", {}) and "datavalue" in d["mainsnak"]]
    lignes = [d for d in lignes if d["rank"] == "preferred"] or lignes

    def annee(d):
        q = d.get("qualifiers", {}).get("P585", [{}])[0].get("datavalue")
        return q["value"]["time"][1:5] if q else ""
    return [(d["mainsnak"]["datavalue"]["value"], annee(d)) for d in sorted(lignes, key=annee, reverse=True)]


def lire_reperes(entite, noms, commune=False):
    """[(libellé, valeur)] à partir d'une entité Wikidata et des noms de ses entités liées."""
    faits = []
    if (v := _valeurs(entite, "P571")) and v[0][0]["precision"] >= 9 and not commune:
        faits.append(["Création", v[0][0]["time"][1:5]])
    for propriete, libelle in (() if commune else (("P159", "Siège"), ("P749", "Maison mère"), ("P452", "Activité"))):
        trouves = [noms[x["id"]] for x, _ in _valeurs(entite, propriete) if x["id"] in noms][:2]
        if trouves:
            faits.append([libelle, ", ".join(trouves)])
    propriete, libelle = ("P1082", "Habitants") if commune else ("P1128", "Salariés")
    if v := _valeurs(entite, propriete):
        valeur, an = v[0]
        faits.append([libelle, f"{int(float(valeur['amount'])):,}".replace(",", "\u202f") + (f" ({an})" if an else "")])
    return faits


def _wikipedia(nom, site, commune):
    for page in _pages(nom, commune):
        if not convient(page, nom, commune):
            continue
        q, entite = page.get("pageprops", {}).get("wikibase_item"), {}
        if q:
            entite = _api("www.wikidata.org", action="wbgetentities", ids=q, props="claims")["entities"][q]
        officiels = [domaine(v) for v, _ in _valeurs(entite, "P856")]
        # Quand la source donne le site de la victime, il doit confirmer l'identité : les noms se ressemblent trop.
        if site and simplifier(site.rsplit(".", 1)[0]) not in {simplifier(d.rsplit(".", 1)[0]) for d in officiels if d}:
            continue
        lies = [x["id"] for p in ("P159", "P749", "P452") for x, _ in _valeurs(entite, p)][:20]
        noms = {}
        if lies:
            r = _api("www.wikidata.org", action="wbgetentities", ids="|".join(dict.fromkeys(lies)), props="labels", languages="fr")
            noms = {k: e["labels"]["fr"]["value"] for k, e in r["entities"].items() if "fr" in e.get("labels", {})}
        return {"texte": nettoyer(page["extract"]), "faits": lire_reperes(entite, noms, commune),
                "source": f"Wikipédia, « {page['title']} »", "url": page["fullurl"], "origine": "wikipedia"}
    return None


# --- Site officiel ---
def lire_site(page):
    """Description déclarée dans l'en-tête d'une page web, ou ''."""
    trouvees = {}
    for balise in re.findall(r"<meta\b[^>]*>", page, re.I):
        a = {k.lower(): v1 or v2 for k, v1, v2 in re.findall(r"([\w:-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", balise)}
        trouvees.setdefault((a.get("name") or a.get("property") or "").lower(), a.get("content", ""))
    for cle in ("description", "og:description"):
        texte = texte_brut(html.unescape(trouvees.get(cle, "")))
        if len(texte) >= 50 and not _PAGE_VIDE.search(texte):
            return couper(texte, 400)
    return ""


def _site_officiel(site):
    if not site:
        return None
    for hote in (site, f"www.{site}"):
        url = f"https://{hote}/"
        try:
            texte = lire_site(lire_page(url, 400_000))
        except (OSError, ValueError):
            continue
        return {"texte": texte, "faits": [], "source": f"Site officiel, {site}", "url": url, "origine": "site"} if texte else None
    return None


def chercher(nom, site=""):
    if _SANS_NOM.search(nom):
        return None
    if resume := _RESUMES.get(simplifier(nom)):
        return {"texte": resume[0], "faits": [], "source": f"Site officiel, {resume[1]}", "url": f"https://www.{resume[1]}/", "origine": "resume"}
    commune = _MAIRIE.match(nom)
    court = commune[1] if commune else nom
    if domaine(nom):  # « isoskele.fr » : le nom est l'adresse
        site, court = site or domaine(nom), domaine(nom).rsplit(".", 1)[0]
    court = re.sub(r"\s*\([^)]*\)$", "", court)
    if len(simplifier(court)) < 2:
        return None
    if trouve := _wikipedia(court, "" if commune else site, bool(commune)):
        return trouve
    return None if commune else _site_officiel(site or trouver_domaine(nom))


class Presentations:
    """Présentations gardées en base : 90 jours si trouvées, 7 jours sinon."""

    def __init__(self, base):
        self.base = base
        self.places = threading.Semaphore(3)

    def obtenir(self, nom, site=""):
        """{'etat': 'trouvee' | 'aucune' | 'indisponible', ...}"""
        cle = f"{simplifier(nom)}|{site}"
        with self.places:
            connue = self._connue(cle)
            if connue:
                return connue
            try:
                trouve = chercher(nom, site)
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                return {"etat": "indisponible"}  # panne ou pause demandée : on réessaiera plus tard
            r = {"etat": "trouvee", **trouve} if trouve else {"etat": "aucune"}
            with self.base.verrou, self.base.cx:
                self.base.cx.execute("REPLACE INTO presentations VALUES (?,?,?)", (cle, json.dumps(r, ensure_ascii=False), int(time.time())))
        return r

    def _connue(self, cle):
        lignes = self.base.lire("SELECT contenu, vu FROM presentations WHERE cle=?", (cle,))
        if lignes:
            r = json.loads(lignes[0]["contenu"])
            if time.time() - lignes[0]["vu"] < (90 if r["etat"] == "trouvee" else 7) * JOUR:
                return r
        return None

    def preparer(self, arret):
        """Prépare en douceur, une par minute, les présentations des derniers incidents."""
        while not arret.wait(60):
            for f in self.base.lire("SELECT titre, via, site FROM fiches WHERE genre<>'article' AND pays='FR' ORDER BY jour DESC, titre LIMIT 60"):
                manquants = [(n, s) for n, s in ((f["titre"], domaine(f["site"])), (f["via"], "")) if n and not self._connue(f"{simplifier(n)}|{s}")]
                if manquants:
                    self.obtenir(*manquants[0])
                    break
