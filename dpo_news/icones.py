"""Icônes des organisations, récupérées par le serveur puis gardées en base.

Le navigateur ne contacte jamais de service tiers. Seul le nom public de l'organisation est envoyé.
"""
import json
import re
import threading
import time
import urllib.error
from urllib.parse import quote, urlencode

from .secteurs import simplifier
from .sources import SOURCES, telecharger

JOUR = 86400
TYPES = {b"\x89PNG": "image/png", b"\x00\x00\x01\x00": "image/x-icon", b"\xff\xd8\xff": "image/jpeg",
         b"GIF8": "image/gif", b"RIFF": "image/webp"}  # pas de SVG, qui peut contenir du script
# Noms ambigus ou dont le site porte un autre nom.
CONNUS = {"emma": "emma-matelas.fr", "sumeria": "sumeria.eu", "floa": "floa.fr", "molotov": "molotov.tv",
          "cooperativeu": "magasins-u.com", "systemeu": "magasins-u.com", "bpce": "groupebpce.com",
          "alternativeseconomiques": "alternatives-economiques.fr", "francetravail": "francetravail.fr"}
_MAIRIE = re.compile(r"^(?:commune|ville|mairie) (?:de |du |des |d['’])?(.+)$", re.I)
_places = threading.Semaphore(6)


def domaine(texte):
    """Nom de domaine contenu dans une adresse, ou '' si ce n'en est pas une."""
    d = re.sub(r"^(https?://)?(www\.)?", "", (texte or "").strip().lower()).split("/")[0]
    return d if re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", d) and not d.endswith(".onion") else ""


def choisir(nom, propositions):
    """Domaine dont le nom ET l'adresse correspondent exactement ; '' au moindre doute."""
    cle = simplifier(nom)
    exacts = [d for d in (p["domain"] for p in propositions if simplifier(p["name"]) == cle)
              if simplifier(d.rsplit(".", 1)[0]) == cle]
    for fin in (".fr", ".com"):
        for d in exacts:
            if d.endswith(fin):
                return d
    return exacts[0] if len(exacts) == 1 else ""


def _site_mairie(commune):
    requete = urlencode({"select": "nom,site_internet", "limit": 5, "where": f'nom="Mairie - {commune}"'.replace("\\", "")})
    contenu = telecharger("https://api-lannuaire.service-public.gouv.fr/api/explore/v2.1/catalog/datasets/"
                          f"api-lannuaire-administration/records?{requete}")[0]
    trouves = json.loads(contenu)["results"]
    if len(trouves) != 1 or not trouves[0].get("site_internet"):  # communes homonymes : ne pas deviner
        return ""
    return domaine(json.loads(trouves[0]["site_internet"])[0]["valeur"])


def trouver_domaine(nom):
    cle = simplifier(nom)
    if cle in CONNUS:
        return CONNUS[cle]
    if domaine(nom):
        return domaine(nom)
    if m := _MAIRIE.match(nom):
        return _site_mairie(m[1].replace('"', ""))
    if not cle:
        return ""
    contenu = telecharger(f"https://autocomplete.clearbit.com/v1/companies/suggest?query={quote(nom)}")[0]
    return choisir(nom, json.loads(contenu))


def type_image(contenu):
    return next((t for debut, t in TYPES.items() if contenu.startswith(debut)), None)


class Icones:
    def __init__(self, base):
        self.base = base
        self.medias = {s.nom: domaine(s.site) for s in SOURCES}

    def obtenir(self, id_fiche):
        """(image, type) de la fiche, ou None."""
        lignes = self.base.lire("SELECT genre, titre, source, site FROM fiches WHERE id=?", (id_fiche,))
        if not lignes:
            return None
        f = lignes[0]
        site = self.medias.get(f["source"], "") if f["genre"] == "article" else domaine(f["site"])
        cle = site or "nom:" + simplifier(f["titre"])
        with _places:
            connue = self.base.lire("SELECT image, type, vu FROM icones WHERE cle=?", (cle,))
            if connue and time.time() - connue[0]["vu"] < (90 if connue[0]["image"] else 7) * JOUR:
                return (connue[0]["image"], connue[0]["type"]) if connue[0]["image"] else None
            try:
                image = self._telecharger(site or trouver_domaine(f["titre"]))
            except (OSError, ValueError, KeyError, IndexError):
                return None  # panne passagère : on réessaiera à la prochaine demande
            type_ = type_image(image) if image else None
            with self.base.verrou, self.base.cx:
                self.base.cx.execute("REPLACE INTO icones VALUES (?,?,?,?)",
                                     (cle, image if type_ else None, type_, int(time.time())))
        return (image, type_) if type_ else None

    @staticmethod
    def _telecharger(site):
        if not site:
            return None
        for service in ("https://icons.duckduckgo.com/ip3/{}.ico", "https://www.google.com/s2/favicons?sz=64&domain={}"):
            try:
                contenu = telecharger(service.format(site))[0]
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    continue
                raise
            if len(contenu) < 300_000 and type_image(contenu):
                return contenu
        return None
