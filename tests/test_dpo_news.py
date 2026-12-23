import json
import unittest
from datetime import date, datetime, timedelta, timezone

from dpo_news import analyse, explication, filtre, icones, secteurs, sources
from dpo_news.base import Base

RSS = next(s for s in sources.SOURCES if s.nom == "ZATAZ")
AUJ = datetime.now().date().isoformat()

PAGE = """<div class="timeline-entry even" data-category="leak,sensitive" data-status="claimed"
 data-title="L&#39;Orme" data-subcontractor="Weda" data-date="2026-01-02">
 <span class="leak-data-tag">Adresse email</span><span class="leak-data-tag">Données de santé</span>
 <a href="img/x.png" target="_blank">Source</a><a href="https://exemple.fr/avis" target="_blank">Source</a></div>"""


def base_vide(test):
    b = Base(":memory:")
    test.addCleanup(b.cx.close)
    return b


def flux(titre, lien="https://exemple.fr/a", date=None):
    date = date or datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    return f"<rss version='2.0'><channel><item><title>{titre}</title><link>{lien}</link><pubDate>{date}</pubDate></item></channel></rss>".encode()


class Sources(unittest.TestCase):
    def test_blf_page(self):
        f, = sources.lire_blf_page(PAGE.encode(), None)
        self.assertEqual((f["titre"], f["statut"], f["via"], f["sensible"], f["url"]),
                         ("L'Orme", "revendiquee", "Weda", True, "https://exemple.fr/avis"))
        self.assertEqual([s["nom"] for s in f["sources"]], ["Bonjour la fuite", "Capture de l'avis", "exemple.fr"])

    def test_blf_page_modifiee_signalee(self):
        with self.assertRaises(ValueError):
            sources.lire_blf_page(b"<html></html>", None)

    def test_blf_flux_meme_id_que_page(self):
        x = """<rss version="2.0"><channel><item><title>🟢 L'Orme</title><guid>bonjour-la-fuite:L'Orme-2026-01-02</guid>
        <description><![CDATA[<ul><li>IBAN</li></ul>]]></description></item></channel></rss>"""
        f, = sources.lire_blf_flux(x.encode(), None)
        self.assertEqual(f["id"], sources.lire_blf_page(PAGE.encode(), None)[0]["id"])
        self.assertEqual((f["statut"], f["donnees"], f["sensible"]), ("confirmee", ["IBAN"], True))

    def test_ransomware_sans_onion_ni_descriptif(self):
        v = [{"victim": "Banque X", "group": "Qilin", "country": "FR", "activity": "Financial Services",
              "discovered": "2026-12-01T10:00:00+00:00", "claim_url": "http://abc.onion/x", "description": "secret"}]
        f, = sources.lire_ransomware(json.dumps(v), None)
        self.assertNotIn("onion", json.dumps(f))
        self.assertNotIn("secret", json.dumps(f))
        self.assertEqual(f["site"], "")
        self.assertTrue(f["banque"])

    def test_ransomware_limite_d_appels(self):
        with self.assertRaises(ValueError):
            sources.lire_ransomware('{"message": "1 per 1 minute"}', None)

    def test_rss_filtre(self):
        self.assertEqual(len(sources.lire_rss(flux("Cyberattaque contre une mairie"), RSS)), 1)
        self.assertEqual(sources.lire_rss(flux("Le nouveau smartphone est arrivé"), RSS), [])
        self.assertEqual(sources.lire_rss(flux("Cyberattaque", "javascript:alert(1)"), RSS), [])
        self.assertEqual(sources.lire_rss(flux("Cyberattaque", date="Mon, 05 Jan 2015 10:00:00 +0000"), RSS), [])


class Filtre(unittest.TestCase):
    def test_categories(self):
        for titre, attendu in {
            "Cyberattaque : les données d'AlphaTango dérobées": "fuite",
            "La CNIL prononce une amende de 5 millions d'euros": "sanction",
            "City of Omaha confirms ransomware attack": "attaque",
            "Revoir le webinaire : la procédure de sanction de la CNIL": None,
            "Meta aurait partagé 90 To de livres piratés sur BitTorrent": None,
            "PHP corrige cinq failles critiques": None,
            "Une faille critique dans les pare-feux Cisco activement exploitée": "faille",
        }.items():
            self.assertEqual(filtre.categorie(titre), attendu, titre)

    def test_nickel(self):
        self.assertTrue(filtre.est_banque("Fuite chez Nickel"))
        self.assertTrue(filtre.est_banque("Banque de France"))
        for titre in ("Une batterie au nickel", "Banque Alimentaire", "Agence de Services et de Paiement"):
            self.assertFalse(filtre.est_banque(titre), titre)


class IconesTest(unittest.TestCase):
    def test_choix_prudent(self):
        def p(*x):
            return [{"name": n, "domain": d} for n, d in x]
        self.assertEqual(icones.choisir("Norauto", p(("Norauto España", "norauto.es"), ("Norauto", "norauto.fr"))), "norauto.fr")
        self.assertEqual(icones.choisir("Emma", p(("Emma", "myemma.com"))), "")
        self.assertEqual(icones.choisir("Sumeria", p(("Sumeria", "sumeria.ai"), ("SUMERIA", "sumeria.iq"))), "")

    def test_domaine(self):
        self.assertEqual(icones.domaine("https://www.Exemple.fr/page"), "exemple.fr")
        for faux in ("BI Management GmbH", "abc.onion", "localhost", "a.fr:80", None):
            self.assertEqual(icones.domaine(faux), "", faux)

    def test_svg_refuse(self):
        self.assertIsNone(icones.type_image(b"<svg onload=alert(1)>"))


class Stockage(unittest.TestCase):
    def setUp(self):
        self.b = base_vide(self)

    def test_mise_a_jour_sans_perte(self):
        self.assertEqual(self.b.ajouter([sources._fiche_blf("A", AUJ, "revendiquee", ["IBAN"], "Weda", liens=["https://e.fr"])]), 1)
        self.assertEqual(self.b.ajouter([sources._fiche_blf("A", AUJ, "confirmee", [])]), 0)
        f, = self.b.fiches()["fiches"]
        self.assertEqual((f["statut"], f["via"], f["donnees"], f["url"]), ("confirmee", "Weda", ["IBAN"], "https://e.fr"))

    def test_doublons_de_presse(self):
        def art(i, titre, source):
            return dict(id=i, genre="article", titre=titre, url="https://e.fr/" + i, source=source, publie=AUJ)
        self.b.ajouter([art("1", "Omaha confirms ransomware attack on city servers", "A"),
                        art("2", "City of Omaha confirms ransomware on servers", "B"),
                        art("3", "MoneyGram agrees to settlement", "B")])
        r = self.b.fiches()
        self.assertEqual(r["total"], 2)
        self.assertEqual([a["source"] for f in r["fiches"] for a in f["aussi"]], ["B"])

    def test_filtres_et_recherche_accentuee(self):
        self.b.ajouter([sources._fiche_blf("Région Île-de-France", AUJ, "confirmee", ["Nom"]),
                        sources._fiche_blf("Qonto", AUJ, "confirmee", ["IBAN"])])
        self.assertEqual(self.b.fiches(q="région île")["total"], 1)
        self.assertEqual(self.b.fiches(banque=True)["fiches"][0]["titre"], "Qonto")
        self.assertEqual(self.b.fiches(genre="rancon")["total"], 0)

    def test_statistiques(self):
        avant = (datetime.now().date() - timedelta(days=40)).isoformat()
        self.b.ajouter([sources._fiche_blf("A", AUJ, "confirmee", ["IBAN"]), sources._fiche_blf("B", avant, "confirmee", ["Nom"]),
                        sources._fiche_blf("C", AUJ, "revendiquee", ["Nom"])])
        s = self.b.statistiques()
        self.assertEqual(s["fuites"], {"valeur": 1, "avant": 1})
        self.assertEqual(s["sensibles"]["valeur"], 1)
        self.assertEqual((len(s["mois"]), sum(m["n"] for m in s["mois"])), (12, 2))


class Analyse(unittest.TestCase):
    AUJ = date(2026, 6, 15)

    def setUp(self):
        self.b = base_vide(self)
        for i in range(12):
            j = str(self.AUJ - timedelta(days=i))
            self.b.ajouter([sources._fiche_blf(f"Mairie {i}", j, "confirmee", ["IBAN"], "Yotpo" if i < 4 else "")])
        self.b.ajouter([sources._fiche_blf("Douteuse", "2026-06-14", "douteuse", [])])

    def test_evolution(self):
        for pas in ("mois", "semaine"):
            e = analyse.evolution(self.b, pas, self.AUJ)
            self.assertEqual({t["cle"]: sum(t["valeurs"]) for t in e["types"]}, {"directe": 8, "prestataire": 4, "rancon": 0})
            self.assertEqual([(s["nom"], sum(s["valeurs"])) for s in e["secteurs"]], [("Secteur public", 12)])
        self.assertEqual(analyse.periodes("mois", self.AUJ)[0], date(2025, 1, 1))

    def test_constats(self):
        texte = " ".join(c["texte"] for c in analyse.constats(self.b, self.AUJ))
        self.assertIn("4 fuites sur 12 (33 %)", texte)
        self.assertIn("Yotpo à lui seul a touché 4 organisations", texte)
        self.assertEqual(analyse.constats(base_vide(self), self.AUJ), [])

    def test_secteurs(self):
        for nom, attendu in {"Commune de Lens": "Secteur public", "CHU de Reims": "Santé", "Norauto": "Commerce", "Banque Alimentaire": "Associations et sport",
                             "Université de Lille": "Éducation et recherche", "Fédération Française de Tennis": "Associations et sport", "Zorglub": ""}.items():
            self.assertEqual(secteurs.secteur(nom), attendu, nom)


class Fiche(unittest.TestCase):
    def test_fiche_complete(self):
        b = base_vide(self)
        b.ajouter([sources._fiche_blf("Emma", AUJ, "confirmee", ["Adresse email", "IBAN"], "Yotpo"), sources._fiche_blf("Ikea", AUJ, "confirmee", [], "Yotpo"),
                   dict(id="a", genre="article", titre="Les clients d’Emma exposés", url="https://e.fr", source="X", publie=AUJ),
                   dict(id="b", genre="article", titre="Emmanuel piraté", url="https://e.fr/2", source="X", publie=AUJ)])
        f = b.fiche(f"blf:Emma-{AUJ}")
        self.assertEqual(([x["titre"] for x in f["liees"]], [a["titre"] for a in f["presse"]]), (["Ikea"], ["Les clients d’Emma exposés"]))
        e = explication.expliquer(f, f["liees"])
        self.assertEqual([r["titre"] for r in e["risques"]], ["Coordonnées bancaires", "Adresse email"])
        self.assertIn("Sous-traitance", [p["titre"] for p in e["points"]])
        self.assertIsNone(b.fiche("a"))

    def test_presse_malgre_accents_et_domaine(self):
        b = base_vide(self)
        b.ajouter([dict(id="r", genre="rancon", titre="isoskele.fr", source="s", publie=AUJ, groupe="G", statut="revendiquee"),
                   dict(id="a", genre="article", titre="Isoskèle, filiale de La Poste, visée", url="https://e.fr", source="X", publie=AUJ)])
        self.assertEqual(len(b.fiche("r")["presse"]), 1)

    def test_rancongiciel_jamais_presente_comme_etabli(self):
        f = dict(genre="rancon", statut="revendiquee", titre="X", jour=AUJ, groupe="Qilin", via="", comptes=None, donnees=[], sensible=0, banque=0, source="s")
        e = explication.expliquer(f, [])
        self.assertIn("ne prouve ni l'intrusion", " ".join(e["chapo"]))
        self.assertEqual(e["risques"], [])


if __name__ == "__main__":
    unittest.main()
