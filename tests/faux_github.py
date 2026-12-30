"""Faux GitHub pour les essais : une liste de versions et leurs fichiers. Il peut couper, tricher, traîner ou tomber en panne."""

import hashlib
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FauxGithub:
    def __init__(self):
        self.versions: list[dict] = []
        self.contenus: dict[str, bytes] = {}
        self.demandes: list[tuple] = []
        self.coupe, self.panne, self.pause = 0, 0, None
        self.adresse = ""

    def publier(self, version, contenu, notes="- Correction : essai.", **plus):
        nom = f"Tiroir-Installation-{version}.exe"
        self.contenus[nom] = contenu
        self.versions.insert(0, {
            "tag_name": f"v{version}", "draft": False, "prerelease": False, "published_at": "2027-01-15T08:00:00Z", "body": notes,
            "assets": [{"name": nom, "size": len(contenu), "digest": f"sha256:{hashlib.sha256(contenu).hexdigest()}", "browser_download_url": f"{self.adresse}/v{version}/{nom}"}],
        } | plus)
        return self.versions[0]


@contextmanager
def faux_github():
    g = FauxGithub()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            g.demandes.append((self.path, self.headers.get("Range"), dict(self.headers)))
            self.close_connection = True
            if g.panne:
                self.send_error(g.panne)
                return
            liste = self.path == "/versions"
            c = json.dumps(g.versions).encode() if liste else g.contenus[self.path.rsplit("/", 1)[1]]
            debut = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            self.send_response(206 if debut else 200)
            self.send_header("Content-Length", str(len(c) - debut))
            self.end_headers()
            if g.pause and not liste:
                self.wfile.write(c[debut : debut + len(c) // 2])
                self.wfile.flush()
                g.pause.wait(20)
                debut += len(c) // 2
            self.wfile.write(c[debut : (0 if liste else g.coupe) or len(c)])

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    g.adresse = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield g
    finally:
        if g.pause:
            g.pause.set()
        srv.shutdown()
        srv.server_close()
