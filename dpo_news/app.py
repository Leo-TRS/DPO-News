"""API et dashboard web."""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .base import Base
from .collecteur import Collecteur

RACINE = Path(__file__).parent
base = Base(os.environ.get("DPO_BASE", str(RACINE.parent / "data" / "dpo_news.db")))
collecteur = Collecteur(base)


@asynccontextmanager
async def cycle(app):
    collecteur.demarrer()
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
    if not requete.url.path.startswith("/assets"):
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


@app.get("/api/sources")
def sources():
    return list(collecteur.etat.values())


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


app.mount("/static", StaticFiles(directory=RACINE / "static"))
app.mount("/assets", StaticFiles(directory=RACINE.parent / "assets"))
