"""Sources : téléchargement et conversion en fiches homogènes.

Une fiche est un dict : id, genre (fuite | rancon | article), titre, url, source, publie,
et selon le genre statut, donnees, via, groupe, secteur, pays, site, sources, categorie, extrait, comptes.
"""
import base64
import calendar
import html
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import quote, urljoin, urlsplit

import feedparser

from . import filtre
from .secteurs import RANSOMWARE, secteur as deviner_secteur

AGENT = "Mozilla/5.0 (compatible; DPO-News RSS reader)"
TAILLE_MAX = 15_000_000
ANCIENNETE_ARTICLES = timedelta(days=60)
ANCIENNETE_HIBP = timedelta(days=365)


@dataclass(frozen=True)
class Source:
    nom: str
    url: str
    lire: Callable
    minutes: int
    francaise: bool = True
    site: str = ""


def telecharger(url, etag=None, modifie=None):
    """Renvoie (contenu, etag, last_modified) ; contenu vaut None si rien n'a changé."""
    entetes = {"User-Agent": AGENT}
    if etag:
        entetes["If-None-Match"] = etag
    if modifie:
        entetes["If-Modified-Since"] = modifie
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=entetes), timeout=25) as r:
            contenu = r.read(TAILLE_MAX + 1)
            if len(contenu) > TAILLE_MAX:
                raise ValueError("réponse trop volumineuse")
            return contenu, r.headers.get("ETag"), r.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, etag, modifie
        raise


def texte_brut(fragment):
    sans_balises = re.sub(r"<[^>]+>", " ", fragment or "")
    return re.sub(r"\s+", " ", html.unescape(sans_balises)).strip()


def couper(texte, longueur=240):
    if len(texte) <= longueur:
        return texte
    return texte[:longueur].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def lien_sur(url):
    """N'accepte que http(s), et jamais un site .onion."""
    p = urlsplit(url or "")
    if p.scheme in ("http", "https") and p.hostname and not p.hostname.endswith(".onion"):
        return url
    return ""


def iso(d):
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- Bonjour la fuite -------------------------------------------------------------------

BLF = "https://bonjourlafuite.eu.org/"
_PASTILLES = {"🟢": "confirmee", "🟠": "revendiquee", "🔴": "douteuse"}
_STATUTS = {"confirmed": "confirmee", "claimed": "revendiquee", "untrusted": "douteuse"}


def _fiche_blf(titre, date, statut, donnees, via="", sensible=False, liens=(), volume=""):
    ancre = f"{BLF}#{quote(f'{titre}-{date}')}"
    # Preuves citées par le site : communiqués, articles, ou capture du message envoyé aux clients.
    sources = [{"nom": "Bonjour la fuite", "url": ancre}]
    captures = 0
    for lien in filter(None, map(lien_sur, liens)):
        if lien.startswith(BLF):
            captures += 1
            sources.append({"nom": "Capture de l'avis" + (f" ({captures})" if captures > 1 else ""), "url": lien})
        else:
            sources.append({"nom": urlsplit(lien).hostname.removeprefix("www."), "url": lien})
    externe = next((s["url"] for s in sources if not s["url"].startswith(BLF)), "")
    return dict(id=f"blf:{titre}-{date}", genre="fuite", titre=titre, url=externe or ancre, sources=sources,
                secteur=deviner_secteur(titre),
                source="Bonjour la fuite", publie=date, statut=statut, volume=volume, donnees=donnees, via=via, pays="FR",
                sensible=sensible or filtre.est_sensible(donnees), banque=filtre.est_banque(titre))


def lire_blf_page(contenu, source):
    """Historique complet : chaque fuite est un bloc .timeline-entry décrit par ses attributs data-*."""
    fiches = []
    for bloc in contenu.decode("utf-8", "replace").split('class="timeline-entry')[1:]:
        attr = {k: html.unescape(v) for k, v in re.findall(r'data-([a-z]+)="([^"]*)"', bloc)}
        if not attr.get("title") or not re.fullmatch(r"\d{4}-\d\d-\d\d", attr.get("date", "")):
            continue
        donnees = [texte_brut(d) for d in re.findall(r'class="leak-data-tag">(.*?)</span>', bloc, re.S)]
        liens = [urljoin(BLF, html.unescape(u)) for u in re.findall(r'<a href="([^"#][^"]*)" target="_blank">', bloc)]
        m = re.search(r'class="leak-volume[^>]*>(.*?)</div>', bloc, re.S)
        volume = re.sub(r"(?<=\d)\.(?=\d)", ",", texte_brut(m[1])) if m else ""
        volume = volume if re.search(r"[a-zà-ÿ]{2}", volume, re.I) else ""  # « 1 » seul ne dit rien
        fiches.append(_fiche_blf(attr["title"], attr["date"], _STATUTS.get(attr.get("status"), "revendiquee"),
                                 donnees, attr.get("subcontractor", ""), "sensitive" in attr.get("category", ""), liens, volume))
    if not fiches:
        raise ValueError("aucune fuite trouvée : la page a changé de structure")
    return fiches


def lire_blf_flux(contenu, source):
    fiches = []
    for e in feedparser.parse(contenu).entries:
        m = re.fullmatch(r"(\S+)\s+(.+)", e.title.strip(), re.S)
        date = e.get("id", "")[-10:]
        if not m or m[1] not in _PASTILLES or not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
            continue
        donnees = [texte_brut(d) for d in re.findall(r"<li>(.*?)</li>", e.get("description", ""), re.S)]
        sensible = any(t.term == "sensitive" for t in e.get("tags", []))
        fiches.append(_fiche_blf(m[2], date, _PASTILLES[m[1]], donnees, sensible=sensible))
    return fiches


# --- ransomware.live --------------------------------------------------------------------

def lire_ransomware(contenu, source):
    """Revendications de groupes. On ne garde ni le lien .onion ni le descriptif rédigé par l'attaquant."""
    victimes = json.loads(contenu)
    if not isinstance(victimes, list):
        raise ValueError("réponse inattendue (limite d'appels ?)")
    fiches = []
    for v in victimes:
        nom = (v.get("victim") or v.get("post_title") or "").strip()
        groupe = (v.get("group") or v.get("group_name") or "").strip()
        vu = v.get("discovered") or v.get("published") or v.get("attackdate")
        if not nom or not vu:
            continue
        d = datetime.fromisoformat(vu)
        secteur = v.get("activity") or ""
        cle = base64.b64encode(f"{nom}@{groupe}".encode()).decode()
        fiches.append(dict(
            id=f"rl:{groupe.lower()}:{nom.lower()}", genre="rancon", titre=nom,
            url=f"https://www.ransomware.live/id/{cle}", source="ransomware.live",
            publie=iso(d if d.tzinfo else d.replace(tzinfo=timezone.utc)), statut="revendiquee",
            site=v.get("domain") or v.get("website") or "", groupe=groupe,
            secteur=RANSOMWARE.get(secteur) or deviner_secteur(nom),
            sources=[{"nom": "ransomware.live", "url": f"https://www.ransomware.live/id/{cle}"}], pays=(v.get("country") or "").upper(),
            banque=filtre.est_banque(nom, secteur)))
    return fiches


# --- Have I Been Pwned ------------------------------------------------------------------

# HIBP publie en anglais : on reprend les libellés de Bonjour la fuite pour que les statistiques s'additionnent.
TRADUCTIONS = {
    "Email addresses": "Adresse email", "Names": "Nom, prénom", "Phone numbers": "Numéro de téléphone",
    "Physical addresses": "Adresse postale", "Dates of birth": "Date de naissance", "Passwords": "Mots de passe",
    "Usernames": "Nom d'utilisateur", "IP addresses": "Adresse IP", "Genders": "Genre", "Purchases": "Détails des commandes",
    "Geographic locations": "Localisation", "Government issued IDs": "Pièces d'identité", "Job titles": "Fonction",
    "Employers": "Employeur", "Partial credit card data": "Données partielles de carte bancaire",
    "Credit cards": "Données de carte bancaire", "Bank account numbers": "Numéro de compte bancaire",
    "Social security numbers": "Numéro de sécurité sociale", "Passport numbers": "Numéro de passeport",
    "Health information": "Données de santé", "Personal health data": "Données de santé", "Private messages": "Messages privés",
    "Support tickets": "Échanges avec le support", "Nationalities": "Nationalité", "Social media profiles": "Profils de réseaux sociaux",
    "Device information": "Informations sur l'appareil", "Browser user agent details": "Navigateur utilisé",
    "Salutations": "Civilité", "Ages": "Âge", "Avatars": "Photo de profil", "Profile photos": "Photo de profil",
    "Income levels": "Revenus", "Account balances": "Solde du compte", "Marital statuses": "Situation familiale",
    "Sexual orientations": "Orientation sexuelle", "Education levels": "Niveau d'études", "Spoken languages": "Langues parlées",
}


def lire_hibp(contenu, source):
    limite = iso(datetime.now(timezone.utc) - ANCIENNETE_HIBP)
    fiches = []
    for b in json.loads(contenu):
        if b["AddedDate"] < limite or b.get("IsFabricated") or b.get("IsSpamList"):
            continue
        donnees = [TRADUCTIONS.get(d, d) for d in b["DataClasses"]]
        fiches.append(dict(
            id=f"hibp:{b['Name']}", genre="fuite", titre=b["Title"],
            url=f"https://haveibeenpwned.com/Breach/{quote(b['Name'])}", source="Have I Been Pwned",
            publie=b["AddedDate"], statut="confirmee" if b["IsVerified"] else "douteuse",
            donnees=donnees, comptes=b["PwnCount"], site=b.get("Domain", ""),
            secteur=deviner_secteur(b["Title"]),
            sources=[{"nom": "Have I Been Pwned", "url": f"https://haveibeenpwned.com/Breach/{quote(b['Name'])}"}],
            pays="FR" if b.get("Domain", "").endswith(".fr") else "",
            sensible=b.get("IsSensitive") or filtre.est_sensible(donnees),
            banque=filtre.est_banque(b["Title"])))
    return fiches


# --- Presse et autorités (RSS) ----------------------------------------------------------

def lire_rss(contenu, source):
    flux = feedparser.parse(contenu)
    if not flux.entries:
        raise ValueError("flux vide ou illisible")
    maintenant = datetime.now(timezone.utc)
    fiches = []
    for e in flux.entries:
        titre, lien = texte_brut(e.get("title")), lien_sur(e.get("link"))
        quand = e.get("published_parsed") or e.get("updated_parsed")
        if not titre or not lien or not quand:
            continue
        date = min(datetime.fromtimestamp(calendar.timegm(quand), timezone.utc), maintenant)
        extrait = texte_brut(e.get("summary"))
        cat = "faille" if source.nom == "CERT-FR" else filtre.categorie(titre)
        if maintenant - date > ANCIENNETE_ARTICLES or not cat:
            continue
        fiches.append(dict(
            id=f"rss:{lien}", genre="article", titre=titre, url=lien, source=source.nom, publie=iso(date),
            categorie=cat, extrait=couper(extrait), pays="FR" if source.francaise else "",
            banque=filtre.est_banque(titre)))
    return fiches


SOURCES = [
    # Sur un même site, l'historique passe en premier : les statistiques sont justes dès le démarrage.
    Source("Bonjour la fuite (historique)", BLF, lire_blf_page, 360, site=BLF),
    Source("Bonjour la fuite", BLF + "feed.xml", lire_blf_flux, 5, site=BLF),
    # L'API gratuite n'accepte qu'un appel par minute : le collecteur espace ces deux sources.
    Source("ransomware.live (France)", "https://api.ransomware.live/v2/countryvictims/FR", lire_ransomware, 360, site="https://www.ransomware.live"),
    Source("ransomware.live", "https://api.ransomware.live/v2/recentvictims", lire_ransomware, 10, False, "https://www.ransomware.live"),
    Source("Have I Been Pwned", "https://haveibeenpwned.com/api/v3/breaches", lire_hibp, 60, False, "https://haveibeenpwned.com"),
    Source("ZATAZ", "https://www.zataz.com/feed/", lire_rss, 5, site="https://www.zataz.com"),
    Source("Cyberattaque.org", "https://www.cyberattaque.org/feed/", lire_rss, 10, site="https://www.cyberattaque.org"),
    Source("CERT-FR", "https://www.cert.ssi.gouv.fr/alerte/feed/", lire_rss, 15, site="https://www.cert.ssi.gouv.fr"),
    Source("CNIL", "https://www.cnil.fr/fr/rss.xml", lire_rss, 15, site="https://www.cnil.fr"),
    Source("Next", "https://next.ink/feed/", lire_rss, 10, site="https://next.ink"),
    Source("Le Monde Informatique", "https://www.lemondeinformatique.fr/flux-rss/thematique/securite/rss.xml", lire_rss, 10, site="https://www.lemondeinformatique.fr"),
    Source("BleepingComputer", "https://www.bleepingcomputer.com/feed/", lire_rss, 5, False, "https://www.bleepingcomputer.com"),
    Source("The Record", "https://therecord.media/feed", lire_rss, 5, False, "https://therecord.media"),
    Source("The Hacker News", "https://feeds.feedburner.com/TheHackersNews", lire_rss, 10, False, "https://thehackernews.com"),
    Source("DataBreaches.net", "https://databreaches.net/feed/", lire_rss, 10, False, "https://databreaches.net"),
]
