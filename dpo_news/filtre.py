"""Filtre : catégorie d'un article, données sensibles, secteur bancaire, doublons."""
import re

# L'ordre compte : la première catégorie qui correspond l'emporte.
CATEGORIES = [
    ("sanction", r"\bsanctions?\b.*(cnil|rgpd|gdpr|donn[ée]es)|(cnil|ico|dpc|gdpr|rgpd).*(amende|sanction|fine[sd]?\b|condamn|mise en demeure)|amende.*(cnil|rgpd|donn[ée]es)|data breach settlement|settle(s|ment).*(breach|cyber|privacy)"),
    ("fuite", r"fuites? (de |massive|d.information)|\bune fuite\b|donn[ée]es.*(vol[ée]e?s|d[ée]rob[ée]e?s|expos[ée]e?s|compromises?|pirat[ée]e?s|en vente|divulgu)|vol de donn[ée]es|violation de donn[ée]es|data (breach|leak|theft)|breach(es|ed)?\b|(data|records|customers?|information).*(stolen|leaked|exposed|published)|(stolen|leaked|exposed).*(data|records)|leaks?\b"),
    ("attaque", r"cyber-?attaque|cyber-?attack|ran[çc]ongiciel|ransomware|\bpirat(age|[ée]e?s?|es?)\b|\bhack(ed|ers?|ing|[ée]e?s?)?\b|hame[çc]onnage|phishing|malware|logiciel malveillant|infostealer|\bddos\b|botnet|extorsion|extortion|cyberincident|cyber incident|supply.chain attack|intrusion"),
    ("faille", r"vuln[ée]rabilit|\bfaille|zero-?day|0-?day|\bCVE-\d{4}|actively exploited|patch(es|ed)?\b.*(flaw|bug|critical)|\bflaws?\b"),
]
_CATEGORIES = [(nom, re.compile(motif, re.I | re.S)) for nom, motif in CATEGORIES]

_SENSIBLE = re.compile(
    r"sant[ée]|m[ée]dica|handicap|biom[ée]tri|religi|syndical|politique|orientation sexuelle|"
    r"num[ée]ro de s[ée]curit[ée] sociale|\bnir\b|s[ée]cu\b|\biban\b|\brib\b|bancaire|carte (bleue|de cr[ée]dit)|"
    r"mots? de passe|pi[èe]ces? d.identit|passeport|carte d.identit|revenus|solde|"
    r"password|health|credit card|bank account|social security|government issued|passport|sexual|biometric",
    re.I)

_BANQUE = re.compile(
    r"\bbanques?\b(?! alimentaire)|\bbancaire|\bbanks?\b|\bbanking\b|n[ée]obanque|fintech|(?<!services et de )paiement|\bpayments?\b|"
    r"cr[ée]dit (agricole|mutuel|lyonnais|coop[ée]ratif)|\bCIC\b|\bBNP\b|soci[ée]t[ée] g[ée]n[ée]rale|\bBPCE\b|"
    r"caisse d.[ée]pargne|\bark[ée]a\b|\bfloa\b|boursobank|boursorama|fortuneo|hello bank|\bING\b|\bLCL\b|qonto|sumeria|lydia|revolut|"
    r"\bN26\b|monabanq|\bACPR\b|\bDORA\b|\bDSP2\b|\bfinancial\b|\bmoneygram\b|\bpaypal\b", re.I)
# « Nickel » avec majuscule seulement, pour ne pas confondre avec le métal.
_NICKEL = re.compile(r"\bNickel\b(?! (mine|price|ore))")

_VIDES = set("the and for with that from after les des une dans par sur aux pour avec its has are was est son ses "
             "data breach cyberattaque cyberattack attack attaque données fuite".split())


# Rendez-vous, compilations et piratage d'œuvres : du vocabulaire proche, mais pas d'incident.
_BRUIT = re.compile(r"webinaire|webinar|\brecap\b|threatsday|more stories|bittorrent|(livres?|films?|s[ée]ries?|musique) pirat", re.I)
_EXPLOITEE = re.compile(r"exploit|zero-?day|0-?day|under attack|active attack|cert-fr|anssi", re.I)


def categorie(titre):
    """Catégorie de l'article, ou None si l'article est à écarter.

    Seul le titre est lu : un chapô cite souvent une attaque sans en être le sujet.
    """
    if _BRUIT.search(titre):
        return None
    for nom, motif in _CATEGORIES:
        if motif.search(titre):
            # Une faille n'est un incident que si elle est exploitée ou fait l'objet d'une alerte officielle.
            return nom if nom != "faille" or _EXPLOITEE.search(titre) else None
    return None


def est_sensible(donnees):
    return any(_SENSIBLE.search(d) for d in donnees)


def est_banque(texte, secteur=""):
    return secteur == "Financial Services" or bool(_BANQUE.search(texte) or _NICKEL.search(texte))


def mots(titre):
    return {m for m in re.findall(r"\w{3,}", titre.lower()) if m not in _VIDES}


def meme_sujet(a, b):
    """Deux titres traitent-ils du même sujet ? (au moins 3 mots communs, moitié du total)"""
    ma, mb = mots(a), mots(b)
    commun = len(ma & mb)
    return commun >= 3 and commun / len(ma | mb) >= 0.5
