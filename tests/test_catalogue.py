"""Choix du modèle d'IA : conseil selon l'ordinateur, page de l'installateur, téléchargement."""

import configparser
import hashlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from test_serveur import appel, s  # noqa: F401

from tiroir import catalogue, telechargement
from tiroir.catalogue import Go, conseiller


def pc(go, rythme=1.0, disque=200):
    return {"totale": go * Go * 0.97, "disque": disque * Go, "coeurs": 4, "rythme": rythme}  # Windows montre un peu moins que la mémoire vendue


def avis(ordinateur, presents=frozenset()):
    return {m["id"]: m["etat"] for m in conseiller(ordinateur, presents)}


# --------------------------------------------------------------------------- le conseil


@pytest.mark.parametrize("ordinateur, attendu", [  # minimal, léger, équilibré, rapide
    (pc(4), "conseille impossible impossible impossible"),  # moins de 8 Go : le plus petit, faute de place pour les autres
    (pc(4, 0.3), "prudence impossible impossible impossible"),  # trop lent en plus : mieux vaut s'en passer
    (pc(6), "conseille prudence prudence impossible"),
    (pc(8, 0.15), "prudence prudence impossible prudence"),
    (pc(8, 0.5), "prudence conseille prudence prudence"),  # assez de mémoire pour le plus rapide, mais tout juste
    (pc(8), "prudence possible conseille prudence"),
    (pc(16, 0.5), "prudence possible prudence conseille"),
    (pc(16, 2), "prudence possible possible conseille"),
])
def test_conseil_par_ordinateur(ordinateur, attendu):
    assert " ".join(m["etat"] for m in conseiller(ordinateur)) == attendu


@pytest.mark.parametrize("go", [2, 4, 8, 16, 32, 64])
@pytest.mark.parametrize("rythme", [0.1, 0.5, 1, 2, 6])
def test_un_seul_conseil_et_toujours_une_explication(go, rythme):
    res = conseiller(pc(go, rythme))
    assert sum(m["etat"] == "conseille" for m in res) <= 1
    faible = lambda m: m["etat"] == "conseille" and catalogue.PAR_ID[m["id"]]["defaut"]  # noqa: E731
    assert all(bool(m["raison"]) == (m["etat"] in ("prudence", "impossible") or bool(faible(m))) for m in res)
    assert all(m["memoire"] < go * Go - 2 * Go for m in res if m["etat"] != "impossible")


def test_plus_de_memoire_ou_de_vitesse_ne_retire_jamais_un_modele():
    ordre = ["impossible", "prudence", "possible", "conseille"]
    for petit, grand in [(pc(4), pc(8)), (pc(8), pc(16)), (pc(16, 0.3), pc(16, 1)), (pc(16, disque=2), pc(16))]:
        a, b = avis(petit), avis(grand)
        assert all((b[i] != "impossible") >= (a[i] != "impossible") for i in a)
        assert all(min(ordre.index(b[i]), 2) >= min(ordre.index(a[i]), 2) for i in a if not catalogue.PAR_ID[i]["defaut"])  # le plus faible n'est conseillé que faute de mieux


def test_sans_place_sur_le_disque_seul_un_modele_deja_present_reste_possible():
    un = catalogue.MODELES[0]
    assert set(avis(pc(16, disque=0.5)).values()) == {"impossible"}
    assert avis(pc(16, disque=0.5), {un["fichier"]})[un["id"]] != "impossible"


def test_un_modele_faible_n_est_conseille_que_sous_8_go_et_avec_un_avertissement():
    petit = conseiller(pc(4, 3))[0]
    assert petit["etat"] == "conseille" and "vérifiez" in petit["raison"]
    for go in (8, 16, 32):
        for m in conseiller(pc(go, 3)):
            assert m["etat"] != "conseille" or not catalogue.PAR_ID[m["id"]]["defaut"]


# --------------------------------------------------------------------------- la page de l'installateur


@pytest.fixture
def petits(monkeypatch):
    """Trois faux modèles de quelques octets : léger, moyen, énorme."""
    contenus = {"leger": b"L" * 300_000, "moyen": b"M" * 700_000, "enorme": b"E" * 900_000}
    liste = [{"id": i, "nom": i.title(), "parametres": "1 milliard de paramètres", "surnom": i.title(), "depot": "essai/depot", "revision": "abc", "fichier": f"{i}.gguf", "taille": len(c), "sha256": hashlib.sha256(c).hexdigest(),
              "memoire": m * Go, "secondes": 10, "justes": j, "sur": 31, "defaut": "", "licence": "essai"} for (i, c), m, j in zip(contenus.items(), (1, 2, 900), (20, 25, 30))]
    monkeypatch.setattr(catalogue, "MODELES", liste)
    par_id = {m["id"]: m for m in liste}
    monkeypatch.setattr(catalogue, "PAR_ID", par_id)
    monkeypatch.setattr(telechargement, "PAR_ID", par_id)
    monkeypatch.setattr(catalogue, "mesurer", lambda *a: pc(16))
    return contenus


def lire_ini(f):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(f.read_text("utf-16"))
    return c


def test_page_de_l_installateur(tmp_path, petits):
    usb = tmp_path / "clé usb"
    (usb / "modeles").mkdir(parents=True)
    (usb / "modeles" / "leger.gguf").write_bytes(petits["leger"])
    catalogue.ecrire_conseil(tmp_path / "conseil.ini", tmp_path / "donnees", usb)
    c = lire_ini(tmp_path / "conseil.ini")
    assert (c["pc"]["nombre"], c["pc"]["defaut"], c["pc"]["deja"]) == ("3", "2", "")
    assert (tmp_path / "conseil.ini").read_bytes()[:2] == b"\xff\xfe"  # sans cette marque, Windows perd les accents
    assert "cœurs" in c["pc"]["texte"] and "conseillé" in c["2"]["nom"]
    assert c["1"]["detail"].startswith("Leger. Fourni, sans téléchargement") and "à télécharger" in c["2"]["detail"]
    assert c["3"]["etat"] == "impossible" and "mémoire" in c["3"]["detail"]


def test_les_textes_tiennent_sur_une_ligne(tmp_path):
    """La page fait environ 85 caractères de large."""
    for ordinateur in (pc(4, 0.3), pc(8, 0.5), pc(16), pc(16, disque=1)):
        for n, m in enumerate(conseiller(ordinateur)):
            assert len(m["raison"]) <= 100, m["raison"]
    assert len(catalogue.MODELES) <= 4  # au-delà, la page déborde


def test_modele_fourni_sur_cle_usb(tmp_path, petits, t):
    usb = tmp_path / "usb"
    usb.mkdir()
    (usb / "moyen.gguf").write_bytes(petits["moyen"])
    catalogue.choisir("moyen", t.dossier, usb)
    catalogue.choisir("inconnu", t.dossier, usb)
    t.telechargement.reprendre()  # première ouverture de Tiroir : contrôle de l'empreinte, sans Internet
    attendre(lambda: t.base.reglages()["ia"]["modele"] == "moyen.gguf")
    assert (t.dossier / "modeles" / "moyen.gguf").read_bytes() == petits["moyen"]
    assert not (t.dossier / "modeles" / "a-telecharger.txt").exists()


def test_fichier_de_meme_nom_mais_tronque_ignore(tmp_path, petits):
    (tmp_path / "leger.gguf").write_bytes(b"incomplet")
    assert catalogue.fournis(tmp_path) == {}


# --------------------------------------------------------------------------- le téléchargement


def attendre(condition, delai=8):
    fin = time.time() + delai
    while not condition():
        assert time.time() < fin, "trop long"
        time.sleep(0.02)


@pytest.fixture
def depot(petits, monkeypatch):
    """Faux site de modèles, qui peut couper, tricher ou traîner."""
    regles = {"coupe": 0, "contenus": dict(petits), "demandes": [], "pause": None}

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            regles["demandes"].append((self.path, self.headers.get("Range"), dict(self.headers)))
            c = regles["contenus"][self.path.rsplit("/", 1)[1][:-5]]
            debut = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            self.send_response(206 if debut else 200)
            self.send_header("Content-Length", str(len(c) - debut))
            self.end_headers()
            fin = regles["coupe"] or len(c)
            self.wfile.write(c[debut : debut + 100_000] if regles["pause"] else c[debut:fin])
            if regles["pause"]:
                self.wfile.flush()
                regles["pause"].wait(5)
            self.close_connection = True

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(telechargement, "ADRESSE", f"http://127.0.0.1:{srv.server_address[1]}")
    monkeypatch.setattr(telechargement, "MORCEAU", 1 << 16)
    yield regles
    srv.shutdown()
    srv.server_close()


def test_telechargement_puis_connexion(t, petits, depot):
    t.telechargement.demander("leger")
    attendre(lambda: t.base.reglages()["ia"]["modele"] == "leger.gguf")
    assert (t.dossier / "modeles" / "leger.gguf").read_bytes() == petits["leger"]
    assert t.telechargement.etat() is None and t.base.reglages()["ia"]["auto"] is False
    chemin, _, entetes = depot["demandes"][0]
    assert chemin == "/essai/depot/resolve/abc/leger.gguf" and entetes["User-Agent"] == "Tiroir"  # rien sur l'utilisateur


def test_coupure_puis_reprise_au_demarrage_suivant(t, petits, depot):
    depot["coupe"] = 200_000
    t.telechargement.demander("moyen")
    attendre(lambda: (t.telechargement.etat() or {}).get("erreur"))
    partiel = t.dossier / "modeles" / "moyen.gguf.partiel"
    assert partiel.stat().st_size == 200_000 and not t.ia.fichier("moyen.gguf")
    depot["coupe"] = 0
    t.telechargement.reprendre()
    attendre(lambda: t.ia.fichier("moyen.gguf"))
    assert depot["demandes"][-1][1] == "bytes=200000-" and t.ia.fichier("moyen.gguf").read_bytes() == petits["moyen"]


def test_fichier_altere_jamais_garde(t, depot):
    depot["contenus"]["leger"] = b"X" * 300_000
    t.telechargement.demander("leger")
    attendre(lambda: (t.telechargement.etat() or {}).get("erreur"))
    assert "effacé" in t.telechargement.etat()["erreur"] and not list((t.dossier / "modeles").glob("*.gguf*"))


def test_annuler_efface_ce_qui_etait_recu(t, depot):
    depot["pause"] = threading.Event()
    t.telechargement.demander("moyen")
    attendre(lambda: t.telechargement.fait > 0)
    threading.Timer(0.1, depot["pause"].set).start()
    t.telechargement.annuler()
    assert t.telechargement.etat() is None and not list((t.dossier / "modeles").glob("*"))


def test_routes(t, petits, depot, s, monkeypatch):  # noqa: F811
    monkeypatch.setattr(t.lecteur, "demander", lambda *a, **k: {"ok": True, "pc": pc(16)})
    r, c = appel(s, "GET", "/api/ia/catalogue")
    assert [m["etat"] for m in c["modeles"]] == ["possible", "conseille", "impossible"]
    assert appel(s, "POST", "/api/ia/telecharger", {"id": "enorme"})[0].status == 409
    assert appel(s, "POST", "/api/ia/telecharger", {"id": "../autre"})[0].status == 404
    assert appel(s, "POST", "/api/ia/telecharger", {"id": "leger"})[0].status == 200
    attendre(lambda: t.ia.fichier("leger.gguf") and not t.telechargement.etat())
    assert appel(s, "GET", "/api/ia/catalogue")[1]["modeles"][0]["present"]
    assert appel(s, "DELETE", "/api/ia/modeles/leger")[0].status == 200 and not t.ia.fichier("leger.gguf")
    assert appel(s, "DELETE", "/api/ia/modeles/leger")[0].status == 404


def test_rien_n_est_telecharge_sans_demande(t, depot):
    t.telechargement.reprendre()
    time.sleep(0.2)
    assert depot["demandes"] == []


@pytest.mark.parametrize("fichier, nom, parametres", [
    ("Qwen3.5-2B-Q4_K_M.gguf", "Qwen 3.5", "2 milliards de paramètres"), ("gemma-4-E2B-it-Q4_K_M.gguf", "Gemma 4", "4,6 milliards de paramètres"),
    ("llama3.2:3b", "Llama 3.2", "3 milliards de paramètres"), ("mistral-nemo:12b-instruct-2407-q4_K_M", "Mistral Nemo", "12 milliards de paramètres"),
    ("Mixtral-8x7B-Instruct-v0.1.Q4_K_M.gguf", "Mixtral", "8 × 7 milliards de paramètres"), ("smollm2:135m", "Smollm 2", "135 millions de paramètres"),
    ("gemma-3n-E4B-it.gguf", "Gemma 3n", ""), ("mon-modele.gguf", "Mon Modele", ""),
])
def test_nom_lisible_d_un_modele(fichier, nom, parametres):
    assert catalogue.presenter(fichier) == {"nom": nom, "parametres": parametres}


def test_la_taille_annoncee_par_le_moteur_l_emporte():
    assert catalogue.presenter("llama3.2:latest", "3.2B")["parametres"] == "3,2 milliards de paramètres"
