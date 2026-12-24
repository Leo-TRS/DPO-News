"""API et dashboard web."""
import asyncio
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .analyse import evolution
from .base import Base
from .collecteur import Collecteur
from .explication import expliquer
from .icones import Icones, domaine
from .precisions import obtenir as obtenir_precisions
from .presentation import Presentations

RACINE = Path(__file__).parent
base = Base(os.environ.get("DPO_BASE", str(RACINE.parent / "data" / "dpo_news.db")))
collecteur = Collecteur(base)
icones = Icones(base)
presentations = Presentations(base)


@asynccontextmanager
async def cycle(app):
    collecteur.demarrer()
    threading.Thread(target=presentations.preparer, args=(collecteur.arret,), daemon=True).start()
    yield
    collecteur.arret.set()


app = FastAPI(title="DPO News", lifespan=cycle)


@app.middleware("http")
async def entetes(requete, suite):
    r = await suite(requete)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    if not requete.url.path.startswith(("/docs", "/openapi")):
        r.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    if not requete.url.path.startswith(("/assets", "/api/icone")):
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/api/fiches")
def fiches(genre: Literal["", "fuite", "rancon", "article"] = "",
           statut: Literal["", "confirmee", "revendiquee", "douteuse"] = "",
           france: bool = False, banque: bool = False, sensible: bool = False,
           q: str = Query("", max_length=100), jours: int = Query(0, ge=0, le=5000),
           limite: int = Query(60, ge=1, le=300), debut: int = Query(0, ge=0)):
    return base.fiches(genre, statut, france, banque, sensible, q, jours, limite, debut)


@app.get("/api/statistiques")
def statistiques(france: bool = True):
    return base.statistiques(france)


@app.get("/api/frise")
def frise(france: bool = True):
    return base.frise(france)


@app.get("/api/analyse")
def analyse(pas: Literal["mois", "semaine"] = "mois"):
    return evolution(base, pas)


@app.get("/api/fiche")
def fiche(id: str = Query(max_length=1000)):
    f = _connue(id)
    return {**f, "explication": expliquer(f, f["liees"])}


def _connue(id):
    f = base.fiche(id)
    if not f:
        raise HTTPException(404, "Fiche introuvable")
    return f


@app.get("/api/presentation")
def presentation(id: str = Query(max_length=1000), prestataire: bool = False):
    """Qui est l'organisation touchée, ou son prestataire."""
    f = _connue(id)
    if prestataire:
        return presentations.obtenir(f["via"]) if f["via"] else {"etat": "aucune"}
    return presentations.obtenir(f["titre"], domaine(f["site"]))


@app.get("/api/precisions")
def precisions(id: str = Query(max_length=1000)):
    """Volume, CNIL et plainte, d'après les pages citées en source."""
    return obtenir_precisions(base, _connue(id))


@app.get("/api/sources")
def sources():
    return list(collecteur.etat.values())


@app.get("/api/icone")
def icone(id: str = Query(max_length=1000)):
    """Icône d'une fiche connue. Vide (204) si aucune n'est sûre : la page affiche alors les initiales."""
    trouvee = icones.obtenir(id)
    if not trouvee:
        return Response(status_code=204, headers={"Cache-Control": "no-cache"})
    return Response(trouvee[0], media_type=trouvee[1], headers={"Cache-Control": "private, max-age=604800"})


@app.get("/api/flux")
async def flux():
    """Flux SSE : un événement à chaque arrivée de fiches."""
    async def evenements():
        vue = collecteur.version
        yield "retry: 5000\n\n"
        tours = 0
        while not collecteur.arret.is_set():
            await asyncio.sleep(1)
            tours += 1
            if collecteur.version != vue:
                vue = collecteur.version
                yield f"event: nouveau\ndata: {vue}\n\n"
            elif tours % 20 == 0:
                yield ": actif\n\n"
    return StreamingResponse(evenements(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@app.get("/", include_in_schema=False)
def accueil():
    return FileResponse(RACINE / "static" / "index.html")


@app.get("/analyse", include_in_schema=False)
def page_analyse():
    return FileResponse(RACINE / "static" / "analyse.html")


@app.get("/fiche", include_in_schema=False)
def page_fiche():
    return FileResponse(RACINE / "static" / "fiche.html")


app.mount("/static", StaticFiles(directory=RACINE / "static"))
app.mount("/assets", StaticFiles(directory=RACINE.parent / "assets"))
