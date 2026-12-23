"""Lecture prudente d'une page web citée par une source : l'adresse vient d'un flux non fiable."""
import ipaddress
import re
import socket
import urllib.request
from urllib.parse import urlsplit

from .icones import domaine
from .sources import AGENT


def verifier(url):
    """N'accepte qu'un site https public : jamais une adresse locale ou interne."""
    p = urlsplit(url)
    if p.scheme != "https" or not domaine(p.hostname or "") or p.port not in (None, 443):
        raise ValueError("adresse refusée")
    if not all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)):
        raise ValueError("adresse non publique")
    return url


class _Redirections(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        verifier(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def lire_page(url, taille=1_500_000):
    """Code HTML de la page ; lève OSError ou ValueError si elle est illisible."""
    requete = urllib.request.Request(verifier(re.sub(r"^http://", "https://", url)), headers={"User-Agent": AGENT, "Accept-Language": "fr"})
    with urllib.request.build_opener(_Redirections).open(requete, timeout=8) as r:
        if r.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
            raise ValueError("ce n'est pas une page web")
        contenu = r.read(taille)
        try:
            return contenu.decode(r.headers.get_content_charset() or "utf-8", "replace")
        except LookupError:
            return contenu.decode("utf-8", "replace")
