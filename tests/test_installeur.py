"""Vie complète de la version installée : installation, mise à jour, désinstallation.

Il installe vraiment une copie nommée « TiroirEssai », puis la retire. Le Tiroir de l'utilisateur n'est pas touché.
Après installeur\\construire.ps1 -SansInstallateur -Essai 0.0.1 :  $env:TIROIR_INSTALLEUR = "1"; pytest tests\\test_installeur.py
"""

import json
import os
import shutil
import subprocess
import time
import winreg
from pathlib import Path

import psutil
import pytest
from navigateur import RACINE
from test_reel import api, attendre

from tiroir import __version__

INSTALLEUR = os.environ.get("TIROIR_INSTALLEUR")
FICHE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\TiroirEssai"
DEMARRAGE = r"Software\Microsoft\Windows\CurrentVersion\Run"
DONNEES = Path(os.environ.get("LOCALAPPDATA", ".")) / "TiroirEssai"
MENU = Path(os.environ.get("APPDATA", ".")) / "Microsoft/Windows/Start Menu/Programs/TiroirEssai.lnk"
# comme chez le client : ni Python ni outils dans le PATH
PROPRE = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "TIROIR", "VIRTUAL"))} | {"PATH": rf"{os.environ.get('SystemRoot')}\System32", "TIROIR_DONNEES": str(DONNEES), "TIROIR_MAJ": "http://127.0.0.1:9"}
IMAGES = os.environ.get("TIROIR_IMAGES")  # dossier où garder des photos des fenêtres

pytestmark = pytest.mark.skipif(not INSTALLEUR, reason="TIROIR_INSTALLEUR n'est pas défini")


def registre(cle, nom):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cle) as k:
            return winreg.QueryValueEx(k, nom)[0]
    except FileNotFoundError:
        return None


def installer(fichier, dossier=None):
    return subprocess.run(f'"{fichier}" /S' + (f" /D={dossier}" if dossier else ""), env=PROPRE, timeout=100).returncode


def fabriquer(version, sortie, modele=None, source="construction/Tiroir"):
    """Installateur d'essai, sans compression pour aller vite."""
    ici = RACINE / "installeur"
    subprocess.run([ici / "construction/nsis/nsis-3.13/makensis.exe", "/V1", "/INPUTCHARSET", "UTF8", "/DRAPIDE", f"/DVERSION={version}",
                    f"/DSOURCE={ici / source}", f"/DSORTIE={sortie}", *([f"/DMODELE={modele}"] if modele else []), ici / "tiroir.nsi"], check=True, timeout=100)
    return sortie


def infos():
    return json.loads((DONNEES / "service.json").read_text("utf-8"))


def lancer_service(exe):
    subprocess.Popen([exe, "--role=service"], env=PROPRE)
    attendre(lambda: (DONNEES / "service.json").exists() and (DONNEES / "service.json").read_text().endswith("}"), 20)
    return infos()


@pytest.fixture(autouse=True)
def propre(tmp_path, request):
    assert registre(FICHE, "DisplayVersion") is None and not DONNEES.exists() and registre(DEMARRAGE, "TiroirEssai") is None, "un essai précédent a laissé des traces"
    yield
    if IMAGES:
        from PIL import ImageGrab

        ImageGrab.grab().save(Path(IMAGES) / f"maj-ecran-{request.node.name[:24]}.png")
    for p in psutil.process_iter(["exe"]):
        if p.info["exe"] and Path(p.info["exe"]).is_relative_to(tmp_path):
            p.kill()
    time.sleep(0.5)
    for cle, nom in ((FICHE, None), (DEMARRAGE, "TiroirEssai")):
        try:
            if nom is None:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, cle)
            elif str(tmp_path) in (registre(cle, nom) or ""):
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cle, 0, winreg.KEY_WRITE) as k:
                    winreg.DeleteValue(k, nom)
        except FileNotFoundError:
            pass
    MENU.unlink(missing_ok=True)
    shutil.rmtree(DONNEES, ignore_errors=True)  # créé par cet essai, vérifié au départ


def test_installer_mettre_a_jour_desinstaller(tmp_path):
    actuelle, faux = __version__, tmp_path / "petit-modele.gguf"
    faux.write_bytes(b"GGUF" + bytes(2_000_000))
    premiere = fabriquer(actuelle, tmp_path / "premiere.exe", faux)
    dossier = tmp_path / "Dossier été" / "Tiroir"
    exe, entree, sortie = dossier / "Tiroir.exe", tmp_path / "entrée", tmp_path / "sortie"
    entree.mkdir()
    # première installation
    assert installer(premiere, dossier) == 0
    assert exe.exists() and (dossier / "LICENCES.txt").exists() and (dossier / "vecteurs/reseau.onnx").exists() and MENU.exists() and registre(FICHE, "DisplayVersion") == actuelle
    (dossier / "notes personnelles.txt").write_text("à garder")

    # utilisation
    i = lancer_service(exe)
    ia = attendre(lambda: (e := api(i, "GET", "/api/etat")["ia"])["etat"] != "absente" and e)
    assert (ia["etat"], ia["modele"]) == ("veille", faux.name), "l'IA livrée doit se connecter seule"
    formats = ("scan_0021.jpg", "Horaires.msg", "contrat ascenseur.docx", "suivi clients.xlsx")  # chacun a sa bibliothèque ou son lecteur
    for f in formats:
        shutil.copy(RACINE / "exemples" / f, entree)
        os.utime(entree / f, (time.time() - 60,) * 2)
    api(i, "PUT", "/api/reglages", dict(entree=str(entree), sortie=str(sortie), frequence=dict(mode="jour", heure="20:00", jour=0), pret=True))
    api(i, "POST", "/api/analyser", {})
    attendre(lambda: api(i, "GET", "/api/etat")["compte"]["classe"] == len(formats))
    assert {"contrat", "e-mail", "tableau"} <= {c["cle"] for c in api(i, "GET", "/api/etat")["categories"]}
    assert api(i, "PUT", "/api/reglages", {"veille": "oui"})["veille"] == {"choix": "oui", "demarre": True} and registre(DEMARRAGE, "TiroirEssai")
    range_ = [f for f in sortie.rglob("*") if f.is_file()]
    assert len(range_) == len(formats)

    # mise à jour pendant que Tiroir tourne : il est fermé, remplacé, puis relancé
    suivante = fabriquer("9.0.0", tmp_path / "suivante.exe")
    ancien = psutil.Process(i["pid"])
    assert installer(suivante) == 0
    assert not ancien.is_running() and registre(FICHE, "DisplayVersion") == "9.0.0" and registre(FICHE, "InstallLocation") == str(dossier)
    i = attendre(lambda: (DONNEES / "service.json").exists() and infos(), 20)
    assert i["pid"] != ancien.pid and Path(psutil.Process(i["pid"]).exe()) == exe
    assert attendre(lambda: api(i, "GET", "/api/etat"))["compte"]["classe"] == len(formats), "l'historique doit survivre à la mise à jour"
    assert (dossier / "modeles" / faux.name).exists() and api(i, "GET", "/api/etat")["ia"]["modele"] == faux.name, "une mise à jour sans modèle garde l'IA"
    assert not (dossier / "ancienne-version").exists()

    # retour en arrière refusé
    assert installer(premiere) == 2 and registre(FICHE, "DisplayVersion") == "9.0.0"

    # fichier bloqué par un autre programme : rien n'est changé et Tiroir marche encore
    with open(dossier / "_internal/tiroir/icone.ico", "rb"):
        assert installer(fabriquer("9.1.0", tmp_path / "bloquee.exe")) == 4
    assert registre(FICHE, "DisplayVersion") == "9.0.0" and not (dossier / "ancienne-version").exists()
    (DONNEES / "service.json").unlink(missing_ok=True)
    i = lancer_service(exe)
    assert attendre(lambda: api(i, "GET", "/api/etat"))["compte"]["classe"] == len(formats)

    # mise à jour coupée en plein milieu : la suivante répare
    subprocess.run([exe, "--role=quitter"], env=PROPRE, timeout=30)
    (dossier / "ancienne-version").mkdir()
    (dossier / "_internal").rename(dossier / "ancienne-version/_internal")
    (dossier / "_internal").mkdir()
    assert installer(suivante) == 0 and (dossier / "_internal/tiroir/web/index.html").exists() and not (dossier / "ancienne-version").exists()

    # désinstallation : l'application part, le reste demeure
    i = attendre(lambda: (DONNEES / "service.json").exists() and infos(), 20)
    service = psutil.Process(i["pid"])
    subprocess.run([dossier / "Désinstaller Tiroir.exe", "/S"], env=PROPRE, timeout=60)
    attendre(lambda: registre(FICHE, "DisplayVersion") is None and not exe.exists() and not (dossier / "Désinstaller Tiroir.exe").exists(), 30)
    assert not service.is_running() and not MENU.exists() and registre(DEMARRAGE, "TiroirEssai") is None
    assert [f.name for f in dossier.iterdir()] == ["notes personnelles.txt"]
    assert (DONNEES / "tiroir.db").exists() and range_[0].exists() and (entree / "scan_0021.jpg").exists()

    # réinstaller retrouve tout, puis désinstaller en effaçant les réglages
    assert installer(suivante, dossier) == 0
    i = lancer_service(exe)
    assert attendre(lambda: api(i, "GET", "/api/etat"))["compte"]["classe"] == len(formats)
    subprocess.run([dossier / "Désinstaller Tiroir.exe", "/S", "/DONNEES"], env=PROPRE, timeout=60)
    attendre(lambda: not DONNEES.exists() and registre(FICHE, "DisplayVersion") is None, 30)
    assert range_[0].exists() and (entree / "scan_0021.jpg").exists(), "les documents ne sont jamais effacés"


def test_page_ia_selon_l_ordinateur(tmp_path):
    """Modèle adapté coché d'avance, avertissement pour les autres, modèles impossibles grisés."""
    from fenetre_installateur import derouler

    exe, dossier = fabriquer(__version__, tmp_path / "essai.exe"), tmp_path / "Tiroir"

    def page(pc, **k):  # « mémoire, rythme, disque, cœurs » simulés
        return derouler(exe, dossier, PROPRE | {"TIROIR_PC": pc, "OLLAMA_HOST": "127.0.0.1:9", "TIROIR_MODELES": "http://127.0.0.1:9"}, **k)

    try:
        lignes, message = page("3.9,0.5,100,2")
        assert [x["grisee"] for x in lignes] == [False, True, True, True, False] and lignes[0]["cochee"] and " - conseillé" in lignes[0]["texte"] and "vérifiez" in message
        lignes, _ = page("3.9,0.2,100,2")  # trop lent en plus d'être petit
        assert lignes[4]["cochee"] and "sans IA - conseillé" in lignes[4]["texte"]
        lignes, _ = page("7.8,0.5,100,4")
        assert not any(x["grisee"] for x in lignes) and lignes[1]["cochee"] and "conseillé" in lignes[1]["texte"]
        lignes, message = page("15.7,1,100,6", choix=0, valider=True)  # malgré l'avertissement
        assert "conseillé" in lignes[3]["texte"] and lignes[0]["cochee"] and "déconseillé" in lignes[0]["texte"] and "invente" in message
        assert (DONNEES / "modeles/a-telecharger.txt").read_text("utf-8") == "qwen3.5-0.8b"
        i = lancer_service(dossier / "Tiroir.exe")  # à l'ouverture, Tiroir va chercher le modèle choisi
        assert attendre(lambda: api(i, "GET", "/api/etat"))["telechargement"]["id"] == "qwen3.5-0.8b"
    finally:
        if (dossier / "Désinstaller Tiroir.exe").exists():
            subprocess.run([dossier / "Désinstaller Tiroir.exe", "/S", "/DONNEES"], env=PROPRE, timeout=60)
            attendre(lambda: not DONNEES.exists() and registre(FICHE, "DisplayVersion") is None, 30)


def test_choix_d_un_dossier(programme=RACINE / "installeur/construction/Tiroir/Tiroir.exe"):
    """La bibliothèque de fenêtres change avec Python : elle doit marcher aussi une fois l'application fabriquée."""
    from fenetre_installateur import fermer_dialogue

    commande = [programme] if isinstance(programme, Path) else programme
    p = subprocess.Popen([*commande, "--role=dialogue", "Dossier d’essai", str(RACINE)], env=PROPRE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        fermer_dialogue(p.pid, "Dossier d’essai")
        sortie, erreur = p.communicate(timeout=20)
        assert p.returncode == 0 and sortie.strip() == b"", erreur
    finally:
        p.kill()


def test_tiroir_se_met_a_jour_depuis_ses_versions_publiees(tmp_path):
    """La version installée trouve la nouvelle, la reçoit, se remplace, se rouvre et dit ce qui a changé. En cas d'échec, l'ancienne se rouvre."""
    from faux_github import faux_github
    from fenetre_installateur import photo_fenetre, refuser_message

    dossier, images = tmp_path / "Tiroir", Path(IMAGES or tmp_path)
    exe, entree = dossier / "Tiroir.exe", tmp_path / "entrée"
    entree.mkdir()
    nouvelle = fabriquer(__version__, tmp_path / "nouvelle.exe")
    assert installer(fabriquer("0.0.1", tmp_path / "ancienne.exe", source="construction/essai/Tiroir"), dossier) == 0

    def etat(sauf=None):
        """Le service qui répond, une fois relancé par la fenêtre."""
        try:
            i = infos()
            return i["pid"] != sauf and (i, api(i, "GET", "/api/etat"))
        except (OSError, ValueError):
            return None

    def programmes(role):
        res = []
        for p in psutil.process_iter(["exe", "cmdline"]):
            if p.info["exe"] and os.path.normcase(p.info["exe"]) == os.path.normcase(exe) and ("--role=service" in p.info["cmdline"]) == (role == "service"):
                res.append(p)
        return res

    def accepter(i):
        api(i, "POST", "/api/maj/telecharger", {})
        attendre(lambda: api(i, "GET", "/api/etat")["maj"]["phase"] == "prete", 90)
        assert api(i, "POST", "/api/maj/installer", {})["maj"]["phase"] == "installation"
        return attendre(lambda: next((p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").startswith("Tiroir-Installation-")), None), 20)

    with faux_github() as g:
        g.publier(__version__, nouvelle.read_bytes(), "- Essai.")
        subprocess.Popen([exe], env=PROPRE | {"TIROIR_MAJ": g.adresse})  # la fenêtre, comme depuis le menu Démarrer
        i, e = attendre(etat, 40)
        assert e["version"] == "0.0.1" and e["nouveautes"] == []
        api(i, "PUT", "/api/reglages", dict(entree=str(entree), sortie=str(tmp_path / "sortie"), frequence=dict(mode="manuel", heure="20:00", jour=0), pret=True))
        m = api(i, "POST", "/api/maj/verifier", {})["maj"]
        assert (m["version"], m["proposer"], m["phase"]) == (__version__, True, "")

        # un fichier est retenu par un autre programme : l'ancienne version se rouvre et l'explique
        with open(dossier / "_internal/tiroir/icone.ico", "rb"):
            p = accepter(i)
            refuser_message(p.pid, "Tiroir est encore utilisé", images / "maj-bloquee.png")
            i, e = attendre(lambda: etat(i["pid"]), 60)
        assert e["version"] == registre(FICHE, "DisplayVersion") == "0.0.1" and "n'a pas abouti" in e["maj"]["erreur"] and programmes("fenetre")

        # cette fois, rien ne la gêne
        assert api(i, "POST", "/api/maj/verifier", {})["maj"]["version"] == __version__
        p = accepter(i)
        attendre(lambda: photo_fenetre(p.pid, images / "maj-installation.png") or not p.is_running(), 60)
        i, e = attendre(lambda: etat(i["pid"]), 90)
        attendre(lambda: not p.is_running())
        assert e["version"] == registre(FICHE, "DisplayVersion") == __version__ and registre(FICHE, "InstallLocation") == str(dossier)
        assert e["reglages"]["entree"] == str(entree) and e["maj"]["erreur"] == "" and not (dossier / "ancienne-version").exists()
        assert e["nouveautes"][0]["version"] == __version__ and e["nouveautes"][0]["points"], "l'utilisateur doit savoir ce qui a changé"
        assert len(programmes("service")) == 1 and programmes("fenetre"), "la fenêtre doit se rouvrir"
        assert api(i, "POST", "/api/maj/verifier", {})["maj"]["version"] is None
        if IMAGES:
            from PIL import ImageGrab

            time.sleep(4)  # le temps que la fenêtre s'affiche
            ImageGrab.grab().save(images / "maj-annonce.png")
        assert api(i, "POST", "/api/maj/lues", {})["nouveautes"] == []
