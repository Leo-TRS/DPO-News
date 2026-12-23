"""Fiche explicative d'un incident.

Tout est déduit des champs recueillis : si une source ne dit pas quelque chose, la fiche ne le dit pas non plus.
"""
import re
from datetime import date

from .analyse import MOIS

# (motif sur l'étiquette de donnée, titre, risque, geste conseillé aux personnes)
RISQUES = [(re.compile(m, re.I), t, r, g) for m, t, r, g in [
    (r"sant[ée]|m[ée]dica|handicap|health", "Données de santé",
     "Atteinte à la vie privée, chantage ou discrimination. L'article 9 du RGPD les protège particulièrement.",
     "Méfiez-vous des messages qui citent vos soins, même s'ils semblent venir d'un professionnel de santé."),
    (r"s[ée]curit[ée] sociale|\bnir\b|s[ée]cu\b", "Numéro de sécurité sociale",
     "Usurpation d'identité et faux messages de l'Assurance maladie. Ce numéro ne se change pas.",
     "Surveillez vos remboursements sur votre compte Ameli."),
    (r"\biban\b|\brib\b|bancaire|bank account|relev[ée]s", "Coordonnées bancaires",
     "Prélèvements frauduleux et appels de faux conseillers bancaires.",
     "Surveillez vos comptes. Un prélèvement SEPA que vous n'avez pas autorisé se conteste jusqu'à 13 mois après."),
    (r"carte (de cr[ée]dit|bleue|bancaire)|credit card", "Carte bancaire",
     "Paiements frauduleux en ligne.", "Contactez votre banque et faites opposition en cas de doute."),
    (r"mots? de passe|password", "Mots de passe",
     "Accès au compte, puis à tous ceux qui partagent le même mot de passe.",
     "Changez ce mot de passe partout où vous l'utilisez et activez la double authentification."),
    (r"pi[èe]ces? d.identit|passeport|carte d.identit|government issued", "Pièces d'identité",
     "Ouverture de comptes ou de crédits à votre nom.",
     "Si votre identité est utilisée, déposez plainte et prévenez votre banque."),
    (r"naissance|birth", "Date de naissance",
     "Croisée avec le nom, elle aide à passer les contrôles d'identité par téléphone.", ""),
    (r"e-?mail|courriel", "Adresse email",
     "Hameçonnage ciblé, au nom de l'organisation touchée.",
     "N'ouvrez pas les liens reçus par message : passez par le site officiel."),
    (r"t[ée]l[ée]phone|phone", "Numéro de téléphone",
     "SMS frauduleux et appels de faux conseillers.",
     "Raccrochez et rappelez vous-même le numéro officiel."),
    (r"adresse postale|physical address", "Adresse postale",
     "Faux courriers et faux avis de livraison.", ""),
    (r"commande|achat|purchase|livraison", "Historique de commandes",
     "Des détails exacts rendent une arnaque très crédible.", ""),
]]


def date_longue(jour):
    d = date.fromisoformat(jour)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def nombre(n):
    return f"{n:,}".replace(",", "\u202f")


def expliquer(f, liees):
    """f : fiche de la base ; liees : autres incidents du même prestataire ou du même groupe."""
    jour, titre = date_longue(f["jour"]), f["titre"]
    rancon, confirmee = f["genre"] == "rancon", f["statut"] == "confirmee"
    if rancon:
        chapo = [f"Le groupe {f['groupe'] or 'inconnu'} affirme avoir attaqué {titre}. La revendication a été repérée le {jour}.",
                 "Il s'agit de la parole de l'attaquant : elle ne prouve ni l'intrusion, ni le vol de données."]
    else:
        chapo = [f"Une fuite de données concernant {titre} a été recensée le {jour}.",
                 {"confirmee": f"{f['source']} la classe comme confirmée.",
                  "revendiquee": f"{f['source']} la classe comme revendiquée : un attaquant l'affirme, sans confirmation à ce stade.",
                  "douteuse": f"{f['source']} ne l'a pas vérifiée : à prendre avec prudence."}[f["statut"]]]
        if f["via"]:
            chapo.append(f"L'incident passe par un prestataire, {f['via']}"
                         + (f", déjà en cause pour {len(liees)} autre{'s' if len(liees) > 1 else ''} organisation{'s' if len(liees) > 1 else ''} suivie{'s' if len(liees) > 1 else ''} ici." if liees else "."))
        if f["comptes"]:
            chapo.append(f"{nombre(f['comptes'])} comptes sont concernés.")

    risques, gestes, vus = [], [], set()
    for motif, nom, risque, geste in RISQUES:
        if any(motif.search(d) for d in f["donnees"]):
            risques.append({"titre": nom, "texte": risque})
            vus.add(nom)
            if geste:
                gestes.append(geste)
    if not f["donnees"]:
        risques_note = ("Les données éventuellement volées ne sont pas connues. Avec un rançongiciel, deux risques se cumulent : "
                        "l'arrêt de l'activité et la publication de fichiers internes." if rancon else
                        "La source ne précise pas les données touchées.")
    else:
        risques_note = ""

    points = []
    if f["via"]:
        points.append({"titre": "Sous-traitance", "ref": "RGPD, art. 28 et 33.2",
                       "texte": f"Vérifiez si {f['via']} figure dans votre registre, directement ou en sous-traitance ultérieure. "
                                "Un sous-traitant doit prévenir le responsable de traitement dans les meilleurs délais."})
    points.append({"titre": "Notification à la CNIL", "ref": "RGPD, art. 33",
                   "texte": "Le responsable de traitement a 72 heures après avoir pris connaissance de la violation pour la notifier, "
                            "sauf si elle est peu susceptible d'engendrer un risque pour les personnes."})
    if f["sensible"] or vus & {"Mots de passe", "Coordonnées bancaires"}:
        points.append({"titre": "Information des personnes", "ref": "RGPD, art. 34",
                       "texte": "Obligatoire si le risque est élevé. La nature des données citées ici rend cette question prioritaire."})
    if f["banque"]:
        points.append({"titre": "Secteur financier", "ref": "DORA, art. 19",
                       "texte": "Une entité financière doit aussi déclarer tout incident informatique majeur à son autorité compétente, "
                                "comme l'ACPR en France."})
    if rancon:
        points.append({"titre": "Relation avec cette organisation", "ref": "",
                       "texte": f"Si {titre} est votre prestataire ou partenaire, demandez-lui une position écrite "
                                "et vérifiez les accès et les données que vous lui confiez."})
    return {"date": jour, "chapo": chapo, "risques": risques, "risques_note": risques_note, "gestes": gestes, "points": points}
