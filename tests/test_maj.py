"""Tiroir se met à jour depuis ses versions publiées : jamais sans accord, jamais avec un fichier douteux."""

import subprocess
import sys
import threading
from datetime import date

import pytest
from faux_github import faux_github
from navigateur import fenetre
from test_catalogue import attendre
from test_serveur import appel, s  # noqa: F401

from tiroir import __version__, maj, serveur, telechargement

PROGRAMME = bytes(range(256)) * 2000  # 512 000 octets
NOTES = """Phrase d'introduction.

- **Relances** : Tiroir prépare un [modèle](https://exemple.example/a) de `courrier`.
- Correction : les avoirs étaient comptés deux fois.

SHA-256 : `abc`
"""


class Lance:
    """L'installateur factice : il attend qu'on lui dise de se terminer."""

    def __init__(self):
        self.fichiers, self.fin = [], threading.Event()

    def __call__(self, fichier):
        self.fichiers.append(fichier)
        return self

    def wait(self):
        self.fin.wait(20)


@pytest.fixture
def github(monkeypatch):
    monkeypatch.setattr(maj, "__version__", "1.2.0")
    monkeypatch.setattr(serveur, "__version__", "1.2.0")
    monkeypatch.setattr(maj, "installee", lambda: True)
    monkeypatch.setattr(telechargement, "MORCEAU", 1 << 16)
    with faux_github() as g:
        monkeypatch.setattr(maj, "LISTE", f"{g.adresse}/versions")
        monkeypatch.setattr(maj, "PUBLICATION", f"{g.adresse}/")
        yield g


@pytest.fixture
def lance(monkeypatch):
    l = Lance()
    monkeypatch.setattr(maj, "lancer_installateur", l)
    yield l
    l.fin.set()


# --------------------------------------------------------------------------- chercher


def test_propose_la_plus_recente_avec_tout_ce_qui_change(t, github):
    github.publier("1.1.0", PROGRAMME)
    github.publier("1.2.0", PROGRAMME)
    github.publier("1.10.0", PROGRAMME, NOTES)
    github.publier("1.9.0", PROGRAMME, "- Export plus rapide.")  # publiée après, mais plus ancienne
    t.maj.verifier()
    e = t.maj.etat()
    assert (e["version"], e["taille"], e["correction"], e["proposer"], e["phase"]) == ("1.10.0", len(PROGRAMME), False, True, "")
    assert [v["version"] for v in e["versions"]] == ["1.10.0", "1.9.0"]
    assert e["versions"][0]["points"] == ["Relances : Tiroir prépare un modèle de courrier.", "Correction : les avoirs étaient comptés deux fois."]
    chemin, _, entetes = github.demandes[0]
    assert set(entetes) <= {"User-Agent", "Accept", "Accept-Encoding", "Host", "Connection"} and entetes["User-Agent"] == "Tiroir", "rien sur l'utilisateur"
    assert len(github.demandes) == 1, "rien n'est téléchargé sans accord"


def test_simple_correction(t, github):
    github.publier("1.2.1", PROGRAMME)
    t.maj.verifier()
    assert t.maj.etat()["correction"]


@pytest.mark.parametrize("defaut", [
    {"draft": True}, {"prerelease": True}, {"assets": []}, {"assets": None}, {"tag_name": "v2.0.0-beta"}, {"tag_name": None},
    "sans empreinte", "autre site", "autre nom",
])
def test_version_douteuse_ignoree(t, github, defaut):
    v = github.publier("2.0.0", PROGRAMME, **(defaut if isinstance(defaut, dict) else {}))
    if defaut == "sans empreinte":
        v["assets"][0]["digest"] = None
    elif defaut == "autre site":
        v["assets"][0]["browser_download_url"] = "https://autre.example/Tiroir-Installation-2.0.0.exe"
    elif defaut == "autre nom":
        v["assets"][0]["name"] = "autre.exe"
    t.maj.verifier()
    assert t.maj.etat()["version"] is None and not t.maj.etat()["proposer"]


def test_a_jour(t, github):
    github.publier("1.2.0", PROGRAMME)
    t.maj.verifier()
    e = t.maj.etat()
    assert e["version"] is None and e["verifiee"] and not e["proposer"]


@pytest.mark.parametrize("panne", ["absent", 403, 500, "illisible"])
def test_sans_internet(t, github, monkeypatch, panne):
    """À l'ouverture, silence. Sur demande, une explication."""
    if panne == "absent":
        monkeypatch.setattr(maj, "LISTE", "http://127.0.0.1:9/versions")
    elif panne == "illisible":
        github.versions = "<html>"
    else:
        github.panne = panne
    t.maj.verifier(auto=True)
    assert t.maj.etat()["erreur"] == "" and not t.maj.etat()["proposer"]
    if panne == "illisible":
        return  # une réponse inattendue ne propose rien
    with pytest.raises(telechargement.Refuse, match="connexion à Internet" if panne == "absent" else "site des mises à jour"):
        t.maj.verifier()


def test_verification_automatique_au_plus_une_fois_par_heure_et_reglable(t, github, monkeypatch):
    t.maj.verifier(auto=True)
    t.maj.verifier(auto=True)
    assert len(github.demandes) == 1
    t.maj.verifier()
    assert len(github.demandes) == 2, "le bouton vérifie toujours"
    t.maj.heure = 0
    t.maj._regler(auto=False)
    t.maj.verifier(auto=True)
    assert len(github.demandes) == 2


def test_plus_tard_puis_a_nouveau_le_lendemain(t, github, monkeypatch):
    github.publier("1.3.0", PROGRAMME)
    t.maj.verifier(auto=True)
    t.maj.plus_tard()
    assert not t.maj.etat()["proposer"] and t.maj.etat()["version"] == "1.3.0"
    t.maj.verifier()  # l'utilisateur la redemande
    assert t.maj.etat()["proposer"]
    t.maj.plus_tard()

    class Demain(date):
        @classmethod
        def today(cls):
            return cls(2099, 1, 1)

    monkeypatch.setattr(maj, "date", Demain)
    assert t.maj.etat()["proposer"]


# --------------------------------------------------------------------------- télécharger et installer


def test_accepter_telecharge_controle_puis_lance_l_installateur(t, github, lance):
    github.publier("1.3.0", PROGRAMME)
    t.maj.verifier()
    t.maj.telecharger()
    attendre(lambda: t.maj.phase == "prete")
    assert lance.fichiers == []
    t.maj.installer()
    fichier = t.dossier / "mises-a-jour" / "Tiroir-Installation-1.3.0.exe"
    assert lance.fichiers == [fichier] and fichier.read_bytes() == PROGRAMME
    assert t.maj.phase == "installation" and t.base.reglages()["maj"]["tentee"] == "1.3.0"
    t.maj.installer()  # un double clic n'en lance pas deux
    assert len(lance.fichiers) == 1


def test_coupure_puis_reprise(t, github, lance):
    github.publier("1.3.0", PROGRAMME)
    t.maj.verifier()
    github.coupe = 200_000
    t.maj.telecharger()
    attendre(lambda: t.maj.erreur)
    assert "reprendra" in t.maj.erreur and t.maj.etat()["proposer"]
    github.coupe = 0
    t.maj.telecharger()
    attendre(lambda: t.maj.phase == "prete")
    assert github.demandes[-1][1] == "bytes=200000-"


def test_fichier_altere_jamais_lance(t, github, lance):
    github.publier("1.3.0", PROGRAMME)
    github.contenus["Tiroir-Installation-1.3.0.exe"] = PROGRAMME[::-1]
    t.maj.verifier()
    t.maj.telecharger()
    attendre(lambda: t.maj.erreur)
    assert "effacé" in t.maj.erreur and t.maj.phase == "" and not list((t.dossier / "mises-a-jour").iterdir())
    # changé sur le disque après le contrôle
    github.contenus["Tiroir-Installation-1.3.0.exe"] = PROGRAMME
    t.maj.telecharger()
    attendre(lambda: t.maj.phase == "prete")
    (t.dossier / "mises-a-jour" / "Tiroir-Installation-1.3.0.exe").write_bytes(b"autre programme")
    t.maj.installer()
    assert "changé" in t.maj.erreur and lance.fichiers == [] and t.base.reglages()["maj"]["tentee"] == ""


def test_annuler_efface_et_reporte(t, github):
    github.publier("1.3.0", PROGRAMME)
    github.pause = threading.Event()
    t.maj.verifier()
    t.maj.telecharger()
    attendre(lambda: t.maj.fait > 0)
    t.maj.telecharger()  # déjà en cours
    threading.Timer(0.1, github.pause.set).start()
    t.maj.annuler()
    assert t.maj.phase == "" and not t.maj.etat()["proposer"] and not list((t.dossier / "mises-a-jour").iterdir())


def test_copie_sans_installateur(t, github, monkeypatch):
    monkeypatch.setattr(maj, "installee", lambda: False)
    github.publier("1.3.0", PROGRAMME)
    t.maj.verifier()
    t.maj.telecharger()
    assert "installateur" in t.maj.etat()["erreur"] and t.maj.phase == "" and len(github.demandes) == 1


def test_installateur_refuse_par_windows(t, github, monkeypatch):
    def bloque(fichier):
        raise OSError(22, "fichier bloqué")

    monkeypatch.setattr(maj, "lancer_installateur", bloque)
    github.publier("1.3.0", PROGRAMME)
    t.maj.verifier()
    t.maj.telecharger()
    attendre(lambda: t.maj.phase == "prete")
    t.maj.installer()
    assert "fichier bloqué" in t.maj.erreur and t.maj.phase == "" and t.base.reglages()["maj"]["tentee"] == ""


def test_installateur_ferme_sans_rien_faire(t, github, lance):
    github.publier("1.3.0", PROGRAMME)
    t.maj.verifier()
    t.maj.telecharger()
    attendre(lambda: t.maj.phase == "prete")
    t.maj.installer()
    lance.fin.set()
    attendre(lambda: t.maj.phase == "", 6)
    assert "interrompue" in t.maj.erreur and t.base.reglages()["maj"]["tentee"] == ""


def test_commande_de_l_installateur(tmp_path, monkeypatch):
    vu = {}
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "x")
    monkeypatch.setattr(subprocess, "Popen", lambda c, **k: vu.update(commande=c, **k))
    maj.lancer_installateur(tmp_path / "a.exe")
    assert vu["commande"] == [str(tmp_path / "a.exe"), "/MAJ"] and not [c for c in vu["env"] if c.startswith("_PYI")]
    assert not maj.installee()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Tiroir.exe"))
    assert not maj.installee()
    (tmp_path / "Désinstaller Tiroir.exe").touch()
    assert maj.installee()


# --------------------------------------------------------------------------- après la mise à jour


JOURNAL = [{"version": v, "date": "", "points": [f"nouveauté {v}"]} for v in ("1.2.0", "1.1.1", "1.1.0", "1.0.0")]


@pytest.mark.parametrize("vue, attendu", [("1.2.0", []), ("1.1.0", ["1.2.0", "1.1.1"]), ("", ["1.2.0"]), ("2.0.0", [])])
def test_nouveautes_depuis_la_version_utilisee(t, github, monkeypatch, vue, attendu):
    monkeypatch.setattr(maj, "journal", lambda: JOURNAL)
    t.maj._regler(vue=vue)
    installateur = t.dossier / "mises-a-jour" / "Tiroir-Installation-1.2.0.exe"
    installateur.touch()
    assert [v["version"] for v in t.maj.nouveautes()] == attendu
    t.maj.lues()
    assert t.maj.nouveautes() == [] and not installateur.exists(), "l'installateur a servi : ses 180 Mo sont rendus"


def test_premiere_installation_sans_annonce(t):
    t.base.regler(pret=False)
    t.maj.demarrer()
    t.base.regler(pret=True)
    assert t.maj.nouveautes() == []


def test_au_demarrage_suivant(t, github):
    d = t.dossier / "mises-a-jour"
    t.maj.demarrer()
    for n in ("Tiroir-Installation-1.2.0.exe", "Tiroir-Installation-1.3.0.exe.partiel", "autre.tmp"):
        (d / n).write_bytes(b"x")
    t.maj._regler(tentee="1.3.0")  # toujours en 1.2.0 : la mise à jour a échoué
    t.maj.demarrer()
    assert "n'a pas abouti" in t.maj.etat()["erreur"] and t.maj.etat()["proposer"]
    assert [f.name for f in d.iterdir()] == ["Tiroir-Installation-1.3.0.exe.partiel"]
    t.maj.plus_tard()
    assert t.maj.etat()["erreur"] == ""
    t.maj._regler(tentee="1.2.0", reportee="")  # réussie
    t.maj.demarrer()
    assert t.maj.etat()["erreur"] == "" and t.base.reglages()["maj"]["tentee"] == ""


def test_le_journal_decrit_la_version_actuelle():
    """Sinon, l'utilisateur ne saurait pas ce que sa mise à jour a changé."""
    j = maj.journal()
    assert j[0]["version"] == __version__ and all(v["points"] and v["date"] for v in j)
    assert [maj.numero(v["version"]) for v in j] == sorted((maj.numero(v["version"]) for v in j), reverse=True)


# --------------------------------------------------------------------------- dans la fenêtre


def test_routes(t, github, s):  # noqa: F811
    r, e = appel(s, "PUT", "/api/reglages", {"maj": {"auto": False, "vue": "9.9.9"}})
    assert r.status == 200 and e["reglages"]["maj"] == {"auto": False, "vue": "", "reportee": "", "tentee": ""}
    assert appel(s, "POST", "/api/maj/verifier", {"auto": True})[0].status == 200 and github.demandes == []
    github.panne = 500
    r, e = appel(s, "POST", "/api/maj/verifier", {})
    assert r.status == 503 and "site des mises à jour" in e["erreur"]
    assert appel(s, "POST", "/api/maj/autre", {})[0].status == 404


def test_parcours_dans_le_navigateur(t, github, lance, s, monkeypatch):  # noqa: F811
    monkeypatch.setattr(maj, "journal", lambda: JOURNAL)
    t.maj._regler(vue="1.1.0")
    github.publier("1.3.0", PROGRAMME, NOTES)
    github.pause = threading.Event()
    with fenetre({"port": s.server_address[1], "cle": s.cle}) as page:
        # après une mise à jour : ce qui a changé, une seule fois
        d = page.get_by_role("dialog", name="Tiroir a été mis à jour")
        d.get_by_text("nouveauté 1.1.1").wait_for()
        d.get_by_role("button", name="J’ai compris").click()
        # au démarrage : le choix
        d = page.get_by_role("dialog", name="Une nouvelle version est disponible")
        d.get_by_text("les avoirs étaient comptés deux fois").wait_for()
        d.get_by_role("button", name="Plus tard").click()
        d.wait_for(state="detached")
        page.reload()
        page.get_by_role("link", name="Mise à jour 1.3.0 disponible").click()
        page.get_by_text("Version 1.2.0").wait_for()
        # sur demande : téléchargement en arrière-plan, puis accord avant de fermer
        page.get_by_role("button", name="Voir la mise à jour").click()
        page.get_by_role("button", name="Mettre à jour maintenant").click()
        d = page.get_by_role("dialog", name="Téléchargement de la mise à jour")
        d.get_by_role("button", name="Continuer à travailler").click()
        d.wait_for(state="detached")
        page.get_by_role("link", name="Accueil").click()
        github.pause.set()
        d = page.get_by_role("dialog", name="La mise à jour est prête")
        d.wait_for()
        assert lance.fichiers == [], "Tiroir ne se ferme pas sans prévenir"
        d.get_by_role("button", name="Installer maintenant").click()
        page.get_by_role("dialog", name="Installation de la mise à jour").wait_for()
        assert len(lance.fichiers) == 1
        # l'installateur se ferme sans rien changer : l'utilisateur le sait
        lance.fin.set()
        page.get_by_text("Rien n'a été changé").wait_for()
        page.get_by_role("button", name="Plus tard").click()
        # le bouton, quand il n'y a rien de nouveau (version retirée entre-temps)
        github.versions.clear()
        page.get_by_role("link", name="Mise à jour 1.3.0 disponible").click()
        page.get_by_role("button", name="Voir la mise à jour").click()
        page.get_by_text("Tiroir est à jour").first.wait_for()
        page.get_by_role("button", name="Chercher une mise à jour").click()
        assert page.erreurs == [] and page.exterieur == []


def test_notes_publiees_identiques_a_celles_affichees(tmp_path):
    from notes_version import notes

    f = tmp_path / "a.exe"
    f.write_bytes(b"x")
    texte = notes(f"v{__version__}", f)
    assert maj.points(texte) == maj.journal()[0]["points"] and "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881" in texte
    with pytest.raises(SystemExit, match="ne correspond pas"):
        notes("v99.0.0")
