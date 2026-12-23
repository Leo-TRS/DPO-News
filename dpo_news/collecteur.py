"""Collecte en continu : un fil par site, pour qu'une source lente ne bloque pas les autres."""
import logging
import threading
import time
from collections import defaultdict
from urllib.parse import urlsplit

from .sources import SOURCES, telecharger

journal = logging.getLogger("dpo_news")
ECART_MEME_SITE = 65  # secondes ; ransomware.live limite à un appel par minute


class Collecteur:
    def __init__(self, base, sources=SOURCES):
        self.base = base
        self.sources = sources
        self.version = 0  # augmente dès qu'une fiche arrive : c'est ce que surveille le flux SSE
        self.verrou = threading.Lock()
        self.arret = threading.Event()
        self.cache = {}
        self.etat = {s.nom: {"nom": s.nom, "site": s.site, "minutes": s.minutes, "ok": None, "dernier": None, "erreur": ""}
                     for s in sources}

    def demarrer(self):
        par_site = defaultdict(list)
        for s in self.sources:
            par_site[urlsplit(s.url).hostname].append(s)
        for groupe in par_site.values():
            threading.Thread(target=self._boucle, args=(groupe,), daemon=True).start()

    def _boucle(self, sources):
        prochaine = {s.nom: 0.0 for s in sources}
        while not self.arret.is_set():
            s = min(sources, key=lambda x: prochaine[x.nom])
            if self.arret.wait(max(0, prochaine[s.nom] - time.monotonic())):
                return
            reussi = self.collecter(s)
            # Après un échec, nouvel essai au bout de 5 minutes au plus.
            prochaine[s.nom] = time.monotonic() + 60 * (s.minutes if reussi else min(5, s.minutes))
            if len(sources) > 1 and self.arret.wait(ECART_MEME_SITE):
                return

    def collecter(self, s):
        etat = self.etat[s.nom]
        try:
            contenu, etag, modifie = telecharger(s.url, *self.cache.get(s.nom, (None, None)))
            nouvelles = self.base.ajouter(s.lire(contenu, s)) if contenu is not None else 0
            self.cache[s.nom] = (etag, modifie)
            etat.update(ok=True, erreur="")
            if nouvelles:
                journal.info("%s : %d nouvelles fiches", s.nom, nouvelles)
                with self.verrou:
                    self.version += 1
        except Exception as e:  # une source en panne ne doit jamais arrêter la veille
            journal.warning("%s : %s", s.nom, e)
            etat.update(ok=False, erreur=str(e)[:160])
        etat["dernier"] = int(time.time())
        return etat["ok"]
