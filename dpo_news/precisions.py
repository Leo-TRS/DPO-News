"""Volume, notification à la CNIL et plainte : ce que disent les pages citées en source.

Chaque réponse garde la phrase d'origine et son lien, pour pouvoir vérifier. Sans phrase claire, rien n'est affirmé.
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from .icones import JOUR
from .secteurs import ascii_
from .sources import BLF, couper, texte_brut
from .web import lire_page

_CNIL = re.compile(r"\bCNIL\b|Commission nationale (de l['’])?informatique", re.I)
_DEMARCHE = re.compile(r"notifi|d[ée]clar|signal|inform[ée]|saisi|averti|alert[ée]|pr[ée]venu", re.I)
# Conseils aux lecteurs, rappels de la loi et annonces : pas une information sur l'incident.
_GENERAL = re.compile(r"\b(pouvez|pourrez|peut|peuvent|doit|doivent|devez|devra|laisse|impose|oblige|r[ée]clamation|introduire|vos droits|si vous|"
                      r"sera|seront|sanction\w*|amende|mises? en demeure|rappelle|recommande|conseille|selon la cnil|recommandations?|sans (dire|pr[ée]ciser)|ne (dit|pr[ée]cise)|ignor\w*|si la (cnil|commission)|interrog[ée]\w*|il s['’]agit de la)\b", re.I)
_NEGATION = re.compile(r"\baucune?\b|\bn['’](a|ont|est|avait|aurait)\b.{0,45}\b(pas|jamais)\b|personne ne|\bsans (d[ée]clar|notif|signal)|\bni (à|a) la cnil", re.I)
_PLAINTE = re.compile(r"plaintes?\b.{0,40}\bd[ée]pos[ée]e|\bd[ée]pos[ée] (une )?plainte|\bport[ée] plainte|d[ée]p[ôo]t d['’]une? plainte|plainte d[ée]pos[ée]e", re.I)
_CONTRE = re.compile(r"plainte contre (?!X\b|inconnu)[A-ZÀ-Ý]")  # litige avec une personne nommée
_COURANTS = {"les", "des", "groupe", "commune", "ville", "mairie", "france", "the", "sas"}
_VOLUME = re.compile(r"\d[\d\s\u202f\xa0.,'’]*(?:millions?\s+|milliers\s+|milliards?\s+)?(?:de\s+|d['’])?(?:[a-zéè]+\s+)?"
                     r"(?:clients|personnes|comptes|utilisateurs|patients|adh[ée]rents|contacts|usagers|donateurs|licenci[ée]s|abonn[ée]s|"
                     r"enregistrements|fiches|iban|dossiers|salari[ée]s|agents|[ée]l[èe]ves|membres|lignes)\b", re.I)
_FUITE = re.compile(r"fuit|concern[ée]|compromis|expos[ée]|d[ée]rob|vol[ée]|diffus[ée]|touch[ée]|pirat|affect[ée]|extrait", re.I)


def phrases(page):
    """Phrases du corps de la page, sans menus ni pied de page."""
    page = re.sub(r"(?is)<(script|style|nav|footer|aside|form|noscript)\b.*?</\1>", " ", page)
    if (m := re.search(r"(?is)<article\b.*?</article>", page)) and len(texte_brut(m[0])) > 600:
        page = m[0]
    blocs = re.split(r"(?i)</?(?:p|li|h[1-6]|div|br|td|section)\b[^>]*>", page)
    vues = dict.fromkeys(s for b in blocs for s in re.split(r"(?<=[\w)»]{2}[.!?])\s+", texte_brut(b)))
    return [s for s in vues if 25 < len(s) < 600]


def _mots(nom):
    return [m for m in re.findall(r"[a-z0-9]{3,}", ascii_(nom).lower()) if m not in _COURANTS]


def analyser(liste, nom=""):
    """{'cnil_oui' | 'cnil_non' | 'plainte' | 'volume': phrase} : la première phrase claire de chaque sorte.

    Un volume n'est retenu que si la phrase nomme l'organisation : les articles citent souvent d'autres fuites.
    """
    trouve, mots = {}, _mots(nom)
    for s in liste:
        if s.endswith("?"):
            continue
        if _CNIL.search(s) and _DEMARCHE.search(s) and not _GENERAL.search(s):
            trouve.setdefault("cnil_non" if _NEGATION.search(s) else "cnil_oui", s)
        if _PLAINTE.search(s) and not _CONTRE.search(s) and not _GENERAL.search(s) and not _NEGATION.search(s):
            trouve.setdefault("plainte", s)
        if "volume" not in trouve and _FUITE.search(s) and mots and all(re.search(rf"\b{m}", ascii_(s).lower()) for m in mots[:2]) and (m := _VOLUME.search(s)):
            if len(re.sub(r"\D", "", m[0])) >= 3 or re.search("milli", m[0], re.I):
                trouve["volume"], trouve["nombre"] = s, re.sub(r"[\s'’]+(?=\d{3})|\s+", " ", m[0]).strip()
    return trouve


def rassembler(fiche):
    """Lit les sources de la fiche, puis la presse qui cite l'organisation."""
    pages = [(s["nom"], s["url"]) for s in fiche["sources"] if not s["url"].startswith(BLF) and "ransomware.live" not in s["url"]]
    pages += [(a["source"], a["url"]) for a in fiche["presse"] if a.get("directe")]
    pages = list({url: (nom, url) for nom, url in pages}.values())[:5]

    def lire(p):
        try:
            return p, analyser(phrases(lire_page(p[1])), fiche["titre"])
        except (OSError, ValueError):
            return p, None
    with ThreadPoolExecutor(5) as groupe:
        lues = list(groupe.map(lire, pages))
    resultat = {"lues": sum(r is not None for _, r in lues), "illisibles": sum(r is None for _, r in lues)}
    for (nom, url), r in lues:
        for cle in ("cnil_oui", "cnil_non", "plainte", "volume"):
            if r and cle in r and cle not in resultat:
                resultat[cle] = {"phrase": couper(r[cle], 260), "source": nom or urlsplit(url).hostname, "url": url}
                if cle == "volume":
                    resultat[cle]["nombre"] = r["nombre"]
    return resultat


def obtenir(base, fiche):
    connue = base.lire("SELECT contenu, vu FROM precisions WHERE id=?", (fiche["id"],))
    if connue:
        r = json.loads(connue[0]["contenu"])
        # Les communiqués sont complétés les premiers jours : on relit tant que la CNIL n'est pas citée.
        if time.time() - connue[0]["vu"] < (30 if "cnil_oui" in r else 1) * JOUR:
            return r
    r = rassembler(fiche)
    with base.verrou, base.cx:
        base.cx.execute("REPLACE INTO precisions VALUES (?,?,?)", (fiche["id"], json.dumps(r, ensure_ascii=False), int(time.time())))
    return r
