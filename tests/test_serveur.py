import http.client
import io
import json
import threading
import xml.etree.ElementTree as ET
import zipfile
from email.message import EmailMessage

import pytest
from conftest import traiter

from tiroir.serveur import Serveur, nuage


@pytest.fixture
def s(t):
    srv = Serveur(t, "cle-secrete")
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def appel(s, methode, chemin, corps=None, **entetes):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
    h = {"X-Tiroir": "1", "X-Tiroir-Cle": "cle-secrete"} | {k.replace("_", "-"): v for k, v in entetes.items()}
    c.request(methode, chemin, corps if isinstance(corps, bytes) or corps is None else json.dumps(corps), {k: v for k, v in h.items() if v is not None})
    r = c.getresponse()
    b = r.read()
    return r, json.loads(b) if "json" in r.headers.get("Content-Type", "") else b


@pytest.mark.parametrize("entetes, code", [
    (dict(X_Tiroir_Cle=None), 401), (dict(X_Tiroir_Cle="fausse"), 401), (dict(Host="pirate.example"), 403),
    (dict(Origin="https://pirate.example"), 403), (dict(X_Tiroir=None), 403),
])
def test_un_autre_site_ne_peut_rien_demander(s, entetes, code):
    assert appel(s, "POST", "/api/analyser", {}, **entetes)[0].status == code


def test_lecture_refusee_sans_cle(s):
    for chemin in ("/api/etat", "/api/documents", "/api/export.xlsx", "/api/documents/1/fichier"):
        assert appel(s, "GET", chemin, X_Tiroir_Cle=None)[0].status == 401


def test_entree_par_la_cle(s):
    assert appel(s, "GET", "/?cle=fausse")[0].status == 401
    r, _ = appel(s, "GET", "/?cle=cle-secrete", X_Tiroir_Cle=None)
    assert r.status == 303 and "HttpOnly" in r.headers["Set-Cookie"] and "SameSite=Strict" in r.headers["Set-Cookie"]
    assert appel(s, "GET", "/api/etat", X_Tiroir_Cle=None, Cookie="tiroir=cle-secrete")[0].status == 200


@pytest.mark.parametrize("chemin", ["/../serveur.py", "/..%2f..%2frequirements.txt", "/%2e%2e/base.py", "/C:/Windows/win.ini", "//serveur/partage"])
def test_aucun_fichier_hors_de_l_interface(s, chemin):
    r, b = appel(s, "GET", chemin)
    assert r.status in (200, 404) and b"import " not in (b if isinstance(b, bytes) else b"") and b"[fonts]" not in (b if isinstance(b, bytes) else b"")


def test_la_page_ne_peut_joindre_que_le_service(s):
    r, _ = appel(s, "GET", "/")
    assert "default-src 'self'" in r.headers["Content-Security-Policy"] and "http" not in r.headers["Content-Security-Policy"]


def test_import_et_formats(s, t):
    r, v = appel(s, "POST", "/api/import?nom=..%5C..%5Cevil.pdf", b"%PDF" * 50)
    d = t.base.document(v["documents"][0])
    assert r.status == 200 and d["origine"] == "evil.pdf" and str(t.dossier / "imports") in d["chemin"]
    assert appel(s, "POST", "/api/import?nom=virus.exe", b"MZ")[0].status == 415
    assert appel(s, "POST", "/api/import?nom=vide.pdf", b"")[0].status == 400
    assert appel(s, "POST", "/api/import?nom=x.pdf", b"x", Content_Length=str(10**9))[0].status == 413


def test_email_et_piece_jointe_piegee(s, t):
    m = EmailMessage()
    m.set_content("Bonjour")
    m.add_attachment(b"%PDF" * 1000, maintype="application", subtype="pdf", filename="../../../demarrage.pdf")
    m.add_attachment(b"MZ" * 3000, maintype="application", subtype="octet-stream", filename="virus.exe")
    r, v = appel(s, "POST", "/api/import?nom=message.eml", bytes(m))
    assert r.status == 200 and len(v["documents"]) == 1
    assert (t.dossier / "imports" / "demarrage.pdf").exists()
    m = EmailMessage()
    m.set_content("Sans pièce jointe")
    r, v = appel(s, "POST", "/api/import?nom=vide.eml", bytes(m))  # le message lui-même devient un document
    assert r.status == 200 and [t.base.document(i)["origine"] for i in v["documents"]] == ["vide.eml"]
    assert appel(s, "POST", "/api/import?nom=abime.eml", b"")[0].status in (400, 415)


def test_reglages_refuses(s, tmp_path):
    e, o = str(tmp_path / "entree"), str(tmp_path / "sortie")
    modele = {"elements": ["date"], "separateur": "_", "espaces": "-", "format_date": "AAAA-MM-JJ", "dossiers": []}
    for corps in (
        {"entree": o, "sortie": o}, {"entree": o + "\\dedans", "sortie": o}, {"entree": "relatif", "sortie": o}, {"inconnu": 1},
        {"frequence": {"mode": "jour", "heure": "25:00"}}, {"modele": {**modele, "elements": []}}, {"modele": {**modele, "separateur": "/"}},
        {"modele": {**modele, "dossiers": ["../.."]}},
    ):
        r, v = appel(s, "PUT", "/api/reglages", corps)
        assert r.status == 400 and v["erreur"], corps
    assert appel(s, "PUT", "/api/reglages", {"entree": e, "sortie": o, "modele": modele})[0].status == 200


def test_valider_controle_les_valeurs(s, t, poser):
    poser("a.pdf")
    i = traiter(t)[0]["id"]
    for corps in ({"type": "roman"}, {"date_document": "2026-13-45"}, {"total_ttc": "abc"}, {"statut": "classe"}, {"type": None}):
        assert appel(s, "POST", f"/api/documents/{i}/valider", corps)[0].status == 400, corps
    r, v = appel(s, "POST", f"/api/documents/{i}/valider", {"total_ttc": "1 240,50"})
    assert r.status == 200 and v["total_ttc"] == 1240.5
    assert appel(s, "POST", f"/api/documents/{i}/suivi", {"suivi": "accepte"})[0].status == 400
    assert appel(s, "POST", f"/api/documents/{i}/suivi", {"suivi": "payee"})[1]["suivi"] == "payee"
    assert appel(s, "GET", "/api/documents/999")[0].status == 404


def test_export_excel(s, t, poser):
    poser("a.pdf")
    i = traiter(t)[0]["id"]
    t.base.changer(i, emetteur='=CMD("x") & <Fils>')
    r, b = appel(s, "GET", "/api/export.xlsx")
    z = zipfile.ZipFile(io.BytesIO(b))
    for n in z.namelist():
        ET.fromstring(z.read(n))
    feuille = z.read("xl/worksheets/sheet1.xml").decode()
    assert "=CMD(" in feuille and "<f>" not in feuille and "attachment" in r.headers["Content-Disposition"]


def test_conversation_en_flux(s):
    r, b = appel(s, "POST", "/api/converser", {"question": "Combien reste-t-il à payer ?"})
    ev = [json.loads(x) for x in b.decode().splitlines()]
    assert ev[-1] == {"fin": True} and any("texte" in e for e in ev)
    c = appel(s, "GET", "/api/conversations/du-jour")[1]
    assert c["id"] == ev[0]["conversation"] and len(c["messages"]) == 2 and c["messages"][0]["quand"]
    appel(s, "POST", "/api/converser", {"question": "Combien de factures ?", "conversation": c["id"]})
    assert [(x["id"], x["questions"]) for x in appel(s, "GET", "/api/conversations")[1]] == [(c["id"], 2)]
    assert len(appel(s, "GET", f"/api/conversations/{c['id']}")[1]["messages"]) == 4
    appel(s, "DELETE", f"/api/conversations/{c['id']}")
    assert appel(s, "GET", f"/api/conversations/{c['id']}")[0].status == 404 and appel(s, "GET", "/api/conversations/du-jour")[1]["messages"] == []
    appel(s, "POST", "/api/converser", {"question": "Combien de factures ?"})
    appel(s, "DELETE", "/api/conversations")
    assert appel(s, "GET", "/api/conversations")[1] == []


def test_modele_inconnu_refuse(s):
    assert appel(s, "POST", "/api/ia/connecter", {"moteur": "llamacpp", "modele": "../../x.gguf"})[0].status == 404


def test_dossier_synchronise_en_ligne(monkeypatch):
    monkeypatch.setenv("OneDrive", r"C:\Users\x\OneDrive - Exemple")
    assert nuage(r"C:\Users\x\OneDrive - Exemple\Documents") == "OneDrive"
    assert nuage(r"D:\Dropbox\scans") == "Dropbox"
    assert nuage(r"C:\Users\x\Tiroir") == ""


def test_reglages_des_resumes_et_des_reponses(s, t):
    r, v = appel(s, "PUT", "/api/reglages", {"ia": {"resumes": False, "reponses": "courtes", "modele": "pirate"}})
    ia = v["reglages"]["ia"]
    assert r.status == 200 and (ia["resumes"], ia["reponses"], ia["modele"]) == (False, "courtes", "")
    assert appel(s, "PUT", "/api/reglages", {"ia": {"reponses": "bavardes"}})[0].status == 400
    i = t.base.ajouter(empreinte="a", origine="a.pdf", chemin="a", source="dossier", statut="classe", type="courrier", texte="mot " * 60)
    r, v = appel(s, "POST", f"/api/documents/{i}/resumer", {})
    assert r.status == 409 and "IA locale" in v["erreur"]


def test_la_liste_accepte_les_filtres_de_l_assistant(s, t):
    for n, jour in enumerate(("2026-12-01T10:00:00", "2026-12-20T10:00:00")):
        i = t.base.ajouter(empreinte=str(n), origine=f"{n}.pdf", chemin=str(n), source="dossier", statut="classe", type="courrier", texte="")
        t.base.changer(i, recu=jour)
    assert appel(s, "GET", "/api/documents?recu_du=2026-12-15&recu_au=2026-12-31T23:59:59")[1]["total"] == 1
    assert appel(s, "GET", "/api/documents?recu_du=2026-12-15")[1]["total"] == 2  # un seul bord : ignoré, sans erreur
