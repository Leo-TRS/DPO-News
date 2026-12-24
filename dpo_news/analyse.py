"""Évolution des incidents en France et constats rédigés à partir des chiffres."""
from collections import Counter
from datetime import date, timedelta

MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
TYPES = [("directe", "Fuite chez l'organisation"), ("prestataire", "Fuite via un prestataire"), ("rancon", "Rançongiciel revendiqué")]
INCIDENTS = """SELECT id, jour, genre, via, groupe, secteur, sensible, titre FROM fiches
    WHERE pays='FR' AND jour>=? AND ((genre='fuite' AND statut='confirmee' AND source='Bonjour la fuite') OR genre='rancon')"""


def type_incident(f):
    return "rancon" if f["genre"] == "rancon" else "prestataire" if f["via"] else "directe"


def periodes(pas, auj):
    """Débuts de période, de la plus ancienne à celle en cours."""
    if pas == "semaine":
        lundi = auj - timedelta(days=auj.weekday())
        return [lundi - timedelta(weeks=n) for n in range(25, -1, -1)]
    total = auj.year * 12 + auj.month - 1
    return [date(n // 12, n % 12 + 1, 1) for n in range(total - 17, total + 1)]


def evolution(base, pas="mois", auj=None):
    auj = auj or date.today()
    debuts = periodes(pas, auj)
    rang = {d: i for i, d in enumerate(debuts)}
    types = {cle: [0] * len(debuts) for cle, _ in TYPES}
    secteurs, sans_secteur, total = {}, 0, 0
    for f in base.lire(INCIDENTS, (str(debuts[0]),)):
        j = date.fromisoformat(f["jour"])
        i = rang.get(j - timedelta(days=j.weekday()) if pas == "semaine" else j.replace(day=1))
        if i is None:
            continue
        total += 1
        types[type_incident(f)][i] += 1
        if f["secteur"]:
            secteurs.setdefault(f["secteur"], [0] * len(debuts))[i] += 1
        else:
            sans_secteur += 1
    classes = sorted(secteurs.items(), key=lambda s: (-sum(s[1]), s[0]))[:9]
    return {
        "periodes": [str(d) for d in debuts],
        "types": [{"cle": c, "nom": n, "valeurs": types[c]} for c, n in TYPES],
        "secteurs": [{"nom": n, "valeurs": v} for n, v in classes],
        "total": total, "sans_secteur": sans_secteur,
        "constats": constats(base, auj), "prestataires": prestataires(base, auj),
    }


def prestataires(base, auj):
    """Prestataires à l'origine d'au moins deux fuites sur douze mois, avec les organisations touchées."""
    touchees = {}
    for f in base.lire(INCIDENTS, (str(auj - timedelta(days=364)),)):
        if type_incident(f) == "prestataire":
            touchees.setdefault(f["via"], {})[f["titre"]] = {"id": f["id"], "titre": f["titre"], "jour": f["jour"]}
    listes = [{"nom": n, "victimes": sorted(v.values(), key=lambda x: (x["jour"], x["titre"]), reverse=True)} for n, v in touchees.items() if len(v) > 1]
    return sorted(listes, key=lambda p: (-len(p["victimes"]), p["nom"]))[:8]


def _pct(a, b):
    return round(100 * a / b) if b else 0


def _variation(maintenant, avant):
    """« contre 63 (+146 %) » ; pas de pourcentage sur de trop petits nombres."""
    if avant < 10:
        return f"contre {avant}"
    v = _pct(maintenant - avant, avant)
    return f"contre {avant} ({'+' if v > 0 else '−' if v < 0 else ''}{abs(v)} %)"


def constats(base, auj):
    """Liste de {titre, texte}. Chaque phrase ne dit que ce que les chiffres montrent."""
    lignes = base.lire(INCIDENTS, (str(auj - timedelta(days=179)),))

    def tranche(debut, fin):
        a, b = str(auj - timedelta(days=debut - 1)), str(auj - timedelta(days=fin))
        return [f for f in lignes if a <= f["jour"] <= b]

    r30, p30, r90, p90 = tranche(30, 0), tranche(60, 30), tranche(90, 0), tranche(180, 90)
    if not r90:
        return []
    resultat = []

    def ajouter(titre, texte):
        resultat.append({"titre": titre, "texte": texte})

    sens = ("La fréquence augmente" if len(r30) > 1.15 * len(p30) else
            "La fréquence recule" if len(r30) < 0.85 * len(p30) else "La fréquence est stable")
    ajouter(sens, f"{len(r30)} incidents sur les 30 derniers jours, {_variation(len(r30), len(p30))} sur les 30 jours précédents. "
                  f"Cela fait {f'{len(r30) / 30:.1f}'.replace('.', ',')} par jour en moyenne.")

    fuites, avant = [f for f in r90 if f["genre"] == "fuite"], [f for f in p90 if f["genre"] == "fuite"]
    via, via_avant = [f for f in fuites if f["via"]], [f for f in avant if f["via"]]
    if via:
        nom, n = Counter(f["via"] for f in via).most_common(1)[0]
        texte = f"Sur 90 jours, {len(via)} fuites sur {len(fuites)} ({_pct(len(via), len(fuites))} %) passent par un prestataire"
        texte += f", contre {_pct(len(via_avant), len(avant))} % sur les 90 jours précédents." if avant else "."
        if n > 1:
            texte += f" {nom} à lui seul a touché {n} organisations : vérifiez s'il figure parmi vos sous-traitants."
        ajouter("Le poids des prestataires", texte)

    rancons, rancons_avant = [f for f in r90 if f["genre"] == "rancon"], [f for f in p90 if f["genre"] == "rancon"]
    if rancons:
        texte = f"{len(rancons)} victimes revendiquées sur 90 jours, {_variation(len(rancons), len(rancons_avant))} sur les 90 jours précédents."
        groupes = Counter(f["groupe"] for f in rancons if f["groupe"]).most_common(1)
        if groupes and groupes[0][1] > 2:
            texte += f" Le groupe {groupes[0][0]} en revendique {groupes[0][1]}, soit {_pct(groupes[0][1], len(rancons))} %."
        ajouter("Rançongiciels", texte)

    s, s_avant = (Counter(f["secteur"] for f in x if f["secteur"]) for x in (r90, p90))
    if s:
        tete = s.most_common(2)
        texte = " et ".join(f"{nom} ({n})" for nom, n in tete)
        texte = f"Les plus touchés sur 90 jours : {texte}."
        hausses = [(n - s_avant[nom], nom, n) for nom, n in s.items() if n >= 8 and n > s_avant[nom]]
        if hausses:
            _, nom, n = max(hausses)
            texte += f" La plus forte hausse : {nom}, {n} incidents contre {s_avant[nom]}."
        ajouter("Secteurs", texte)

    if fuites:
        sens_, sens_avant = sum(f["sensible"] for f in fuites), sum(f["sensible"] for f in avant)
        texte = f"{_pct(sens_, len(fuites))} % des fuites touchent des données sensibles (santé, banque, pièces d'identité, mots de passe…)"
        texte += f", contre {_pct(sens_avant, len(avant))} % sur les 90 jours précédents." if avant else "."
        ajouter("Gravité des données", texte)
    return resultat
