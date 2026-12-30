"""Alertes : à l'arrivée d'un devis ou d'une facture, avant une échéance, et quand une source n'est plus surveillée."""

import http.client
import threading
import time
from datetime import date, datetime, timedelta

import pytest

from conftest import FACTURE, segs, traiter
from test_serveur import appel, s  # noqa: F401
from tiroir import alertes, messagerie, notification, systeme
from tiroir.base import maintenant

JOUR = date(2026, 12, 30)
DEVIS = segs("Menuiserie Fictive|DEVIS", "contact@menuiserie-fictive.example|N° D-12", "x|Date : 02/12/2026", "Total HT|1 000,00 €", "TVA 20 %|200,00 €", "Total TTC|1 200,00 €")
LETTRE = segs("Mairie de Ville-Exemple", "Objet : travaux de voirie", "Le 3 décembre 2026", "Madame, Monsieur,", "Nous vous informons que la rue sera fermée.", "Veuillez agréer nos salutations distinguées.")


def facture(n, echeance=None, nom="Plomberie Imaginaire SARL"):
    e = (echeance or date.today() + timedelta(days=60)).strftime("%d/%m/%Y")
    return [{**x, "t": x["t"].replace("FA-7", f"FA-{n}").replace("04/12/2026", e).replace("Plomberie Imaginaire SARL", nom)} for x in FACTURE]


@pytest.fixture
def dites(t):
    """Ce que Windows aurait affiché : (titre, texte, clic)."""
    res = []
    t.alertes.notifieur.essayer = lambda *x: annoncer.vue and res.append(x) is None
    t.alertes.present = lambda: True

    def annoncer():
        t.alertes.apres = 0
        avant = len(res)
        t.alertes.tour()
        return [x[:2] for x in res[avant:]]

    annoncer.res, annoncer.vue = res, True  # vue : Windows montre l'alerte
    return annoncer


def etats(t):
    return [d["alerte"] for d in t.base.lire("SELECT alerte FROM documents ORDER BY id")]


# --------------------------------------------------------------------------- arrivée


def test_une_facture_arrive(t, poser, dites):
    poser("a.pdf", facture(1))
    [d] = traiter(t)
    [(titre, texte)] = dites()
    assert titre == "Nouvelle facture : Plomberie Imaginaire SARL"
    assert texte.startswith("120,00 € à payer avant le ") and "\nRangée dans Factures › 2026." in texte
    assert dites() == [] and etats(t) == [alertes.DITE]  # une seule fois
    e = t.alertes.etat()
    assert e["n"] == 1 and e["nouveaux"][0]["id"] == d["id"]


def test_plusieurs_arrivent_ensemble(t, poser, dites):
    for n in range(5):
        poser(f"{n}.pdf", facture(n, nom=f"Société {'ABCDE'[n]} SARL"))
    poser("d.pdf", DEVIS), poser("l.pdf", LETTRE)
    t.analyser_dossier()
    t._un_document()
    assert dites() == []  # les autres sont encore en file : une seule alerte pour tous
    traiter(t)
    [(titre, texte)] = dites()
    assert titre == "5 nouvelles factures et 1 nouveau devis"
    assert texte.split("\n")[0].endswith("et 3 autres.") and texte.count("(120,00 €)") == 3
    assert t.alertes.nombre() == 6


def test_seuls_les_devis_et_factures_recus_alertent(t, poser, tmp_path, dites):
    poser("l.pdf", LETTRE), poser("double 1.pdf", facture(1), b"x" * 50), poser("double 2.pdf", facture(1), b"x" * 50)
    f = tmp_path / "question.pdf"
    f.write_bytes(b"y" * 50)
    t.lecteur.contenu["question.pdf"] = facture(2)
    t.recevoir(f, "assistant")
    docs = traiter(t)
    assert sorted(d["statut"] for d in docs) == ["classe", "classe", "classe", "doublon"]
    assert len(dites()) == 1 and t.alertes.nombre() == 1  # ni le courrier, ni la copie, ni le fichier joint à une question


def test_un_document_douteux_est_annonce_aussi(t, poser, dites):
    poser("a.pdf", [x for x in facture(1) if "Total" not in x["t"] and "TVA" not in x["t"]])
    [d] = traiter(t)
    [(titre, texte)] = dites()
    assert d["statut"] == "verifier" and titre.startswith("Nouvelle facture") and "À vérifier dans Tiroir." in texte


def test_relire_un_document_n_alerte_pas(t, poser, dites):
    poser("a.pdf", facture(1))
    [d] = traiter(t)
    dites(), t.alertes.vues()
    t.relancer(d["id"])
    traiter(t)
    assert dites() == [] and etats(t) == [0]


def test_personne_devant_l_ordinateur(t, poser, dites):
    poser("a.pdf", facture(1))
    traiter(t)
    t.alertes.present = lambda: False
    assert dites() == [] and etats(t) == [alertes.A_DIRE]
    t.alertes.present = lambda: True  # au retour
    assert len(dites()) == 1


def test_une_longue_file_ne_retient_pas_l_alerte(t, poser, dites):
    poser("a.pdf", facture(1))
    traiter(t)
    poser("b.pdf", facture(2))
    t.analyser_dossier()
    assert dites() == []
    t.base.ecrire("UPDATE documents SET traite=? WHERE id=1", (datetime.now() - alertes.PATIENCE - timedelta(minutes=1)).isoformat(timespec="seconds"))
    assert len(dites()) == 1


def test_deux_alertes_ne_se_suivent_pas_de_trop_pres(t, poser, dites):
    for n in (1, 2):
        poser(f"{n}.pdf", facture(n))
        traiter(t)
        t.alertes.tour()
    assert len(dites.res) == 1
    t.alertes.apres -= alertes.ECART
    t.alertes.tour()
    assert len(dites.res) == 2


# --------------------------------------------------------------------------- échéances


def test_echeance_annoncee_une_fois(t, poser, dites):
    poser("a.pdf", facture(1, date.today() + timedelta(days=20)))
    [d] = traiter(t)
    dites()
    assert dites() == []
    t.base.changer(d["id"], date_echeance=(date.today() + timedelta(days=5)).isoformat())  # quinze jours plus tard
    [(titre, texte)] = dites()
    assert titre == "Facture à payer : Plomberie Imaginaire SARL" and texte.endswith(", dans 5 jours.") and texte.startswith("120,00 € à payer avant le ")
    assert dites() == []


def test_echeance_deja_dite_a_l_arrivee(t, poser, dites):
    poser("a.pdf", facture(1, date.today() + timedelta(days=2)))
    traiter(t)
    assert len(dites()) == 1 and dites() == []


def test_echeances_de_plusieurs_factures(t, poser, dites):
    for n in range(3):
        poser(f"{n}.pdf", facture(n, date.today() + timedelta(days=n + 1)))
    poser("vieille.pdf", facture(9, date.today() - timedelta(days=3)))
    traiter(t)
    assert dites()[0][0] == "4 nouvelles factures"
    [(titre, texte)] = dites()  # celle déjà en retard à son arrivée n'en fait pas partie
    assert titre == "3 factures à payer d'ici 7 jours" and texte.endswith("\n360,00 € en tout.")
    assert dites() == []


def test_echeance_payee_ou_corrigee(t, poser, dites):
    for n in (1, 2):
        poser(f"{n}.pdf", facture(n, date.today() + timedelta(days=30)))
    a, b = traiter(t)
    dites()
    proche = (date.today() + timedelta(days=3)).isoformat()
    t.base.changer(a["id"], suivi="payee", date_echeance=proche)
    t.valider(b["id"], {"date_echeance": proche})  # saisie par l'utilisateur : il la connaît
    assert dites() == []
    t.valider(b["id"], {"date_echeance": (date.today() + timedelta(days=40)).isoformat()})
    t.base.changer(b["id"], date_echeance=proche)
    assert len(dites()) == 1


def test_ordinateur_eteint_a_l_echeance(t, poser, dites):
    poser("a.pdf", facture(1)), poser("b.pdf", facture(2))
    a, b = traiter(t)
    dites()
    t.base.changer(a["id"], date_echeance=(date.today() - timedelta(days=3)).isoformat())
    t.base.changer(b["id"], date_echeance=(date.today() - timedelta(days=30)).isoformat())  # trop ancienne : l'accueil suffit
    [(titre, texte)] = dites()
    assert titre.startswith("Facture à payer") and " depuis le " in texte


# --------------------------------------------------------------------------- vu


def test_vu_dans_tiroir(s, t, poser, dites):  # noqa: F811
    for n in range(3):
        poser(f"{n}.pdf", facture(n))
    a, b, c = traiter(t)
    dites()
    assert appel(s, "GET", "/api/etat")[1]["alertes"]["n"] == 3
    assert appel(s, "POST", "/api/alertes/vues", {"document": a["id"]})[0].status == 200
    assert t.alertes.nombre() == 2 and "2 nouveaux devis et factures" in t.alertes.notifieur.vue[0]
    appel(s, "POST", f"/api/documents/{b['id']}/suivi", {"suivi": "payee"})
    assert t.alertes.nombre() == 1 and t.alertes.notifieur.vue[1]
    appel(s, "POST", "/api/alertes/vues", {})
    assert t.alertes.nombre() == 0 and t.alertes.notifieur.vue == ("Tiroir surveille vos documents", False)  # le point s'en va
    assert appel(s, "GET", "/api/etat")[1]["alertes"]["nouveaux"] == []


def test_vu_avant_que_windows_ne_le_dise(t, poser, dites):
    poser("a.pdf", facture(1))
    [d] = traiter(t)
    t.alertes.vues(d["id"])
    assert dites() == []


def test_alertes_coupees(s, t, poser, dites):  # noqa: F811
    r, _ = appel(s, "PUT", "/api/reglages", {"alertes": {"documents": False}})
    assert r.status == 200 and t.base.reglages()["alertes"] == {"documents": False, "echeances": True, "sources": True}
    poser("a.pdf", facture(1, date.today() + timedelta(days=2)))
    traiter(t)
    assert t.alertes.nombre() == 0 and dites()[0][0].startswith("Facture à payer")
    appel(s, "PUT", "/api/reglages", {"alertes": {"documents": True, "echeances": False}})
    poser("b.pdf", facture(2)), poser("c.pdf", facture(3))
    traiter(t)
    assert t.alertes.nombre() == 2
    appel(s, "PUT", "/api/reglages", {"alertes": {"documents": False}})  # celles en attente disparaissent
    assert t.alertes.nombre() == 0 and dites() == []


# --------------------------------------------------------------------------- clic


def test_clic_sans_fenetre_puis_avec(t, poser, dites):
    lancees = []
    t.alertes.lancer = lancees.append
    poser("a.pdf", facture(1))
    [d] = traiter(t)
    dites()
    dites.res[0][2]()
    assert lancees == [f"/document/{d['id']}"]
    t.alertes.page(ouverte=True)
    threading.Timer(0.1, t.alertes.suivie.set).start()  # la fenêtre ouverte répond
    dites.res[0][2]()
    assert len(lancees) == 1 and t.alertes.aller == {"n": 2, "route": f"/document/{d['id']}"}
    t.alertes.page(ouverte=False)


def test_la_fenetre_ouverte_se_compte_et_se_decompte(s, t):  # noqa: F811
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
    c.request("GET", "/api/evenements", headers={"X-Tiroir-Cle": "cle-secrete"})
    r = c.getresponse()
    assert r.readline().startswith(b"data:") and t.alertes.pages == 1
    r.close(), c.close()
    for _ in range(100):
        t.prevenir()
        if not t.alertes.pages:
            break
        time.sleep(0.05)
    assert t.alertes.pages == 0


# --------------------------------------------------------------------------- phrases


def doc(**v):
    return {"id": 4, "type": "facture", "emetteur": "Papeterie Fictive", "origine": "scan.pdf", "statut": "classe", "suivi": "a_payer", "sortie": "C:/Classés/Factures/2026/x.pdf",
            "date_echeance": "2027-01-20", "total_ttc": 1487.38, "net_a_payer": None, **v}


R = {"entree": "C:/Scans", "sortie": "C:/Classés", "principale": "", "autres": []}


@pytest.mark.parametrize("d,titre,texte", [
    (doc(), "Nouvelle facture : Papeterie Fictive", "1 487,38 € à payer avant le 20 janvier 2027.\nRangée dans Factures › 2026."),
    (doc(date_echeance="2026-12-03", net_a_payer=100.0), "Nouvelle facture : Papeterie Fictive", "100,00 € à payer depuis le 3 décembre 2026.\nRangée dans Factures › 2026."),
    (doc(suivi="payee"), "Nouvelle facture : Papeterie Fictive", "1 487,38 €, déjà payée.\nRangée dans Factures › 2026."),
    (doc(total_ttc=None), "Nouvelle facture : Papeterie Fictive", "À payer avant le 20 janvier 2027.\nRangée dans Factures › 2026."),
    (doc(type="devis", suivi="en_attente", date_echeance=None, sortie="C:/Classés/Devis/x.pdf"), "Nouveau devis : Papeterie Fictive", "1 487,38 €.\nRangé dans Devis."),
    (doc(emetteur=None, total_ttc=None, suivi=None, statut="verifier", sortie=None), "Nouvelle facture : scan.pdf", "À vérifier dans Tiroir."),
])
def test_phrases_d_arrivee(d, titre, texte):
    assert alertes.dire_arrivees([d], R, JOUR) == (titre, texte, "/document/4")


@pytest.mark.parametrize("echeance,fin", [("2026-12-29", "depuis le 29 décembre 2026."), ("2026-12-30", "aujourd'hui."), ("2026-12-31", "demain au plus tard."), ("2027-01-05", "avant le 5 janvier 2027, dans 6 jours.")])
def test_phrases_d_echeance(echeance, fin):
    assert alertes.dire_echeances([doc(date_echeance=echeance)], 7, JOUR)[1] == f"1 487,38 € à payer {fin}"


# --------------------------------------------------------------------------- sources


@pytest.fixture
def outlook(t, monkeypatch):
    """Un Outlook que l'on ouvre et que l'on ferme. Jamais le vrai."""
    ouvert = {"oui": True}
    monkeypatch.setattr(messagerie, "outlook_ouvert", lambda: ouvert["oui"])
    monkeypatch.setattr(messagerie, "clients", lambda: [{"id": "outlook", "nom": "Outlook (classique)", "utilisable": True, "ouvert": ouvert["oui"]}])
    t.messagerie.presentes = 0.0, []
    t.messagerie.relever = lambda: None
    t.base.regler(messagerie={**t.base.reglages()["messagerie"], "actif": True, "client": "outlook"})

    def poser(oui):
        ouvert["oui"] = oui
    return poser


def plus_tard(t, **duree):
    """Fait comme si le temps avait passé."""
    d = timedelta(**duree)
    t.alertes.coupees = {c: q - d.total_seconds() for c, q in t.alertes.coupees.items()}
    t.base.regler(rappels={c: (datetime.fromisoformat(q) - d).isoformat() for c, q in t.base.reglages()["rappels"].items()})


def test_rappels_tant_qu_outlook_est_ferme(t, outlook, dites):
    assert dites() == [] and t.alertes.notifieur.vue == ("Tiroir surveille vos documents\nOutlook est connecté", False)
    outlook(False)
    assert dites() == [] and t.alertes.notifieur.vue[1]  # le point tout de suite, le rappel seulement si cela dure
    plus_tard(t, minutes=6)
    [(titre, texte)] = dites()
    assert titre == "Outlook est fermé" and "Ouvrez Outlook" in texte
    assert dites() == []
    plus_tard(t, hours=3)
    assert dites() == []
    plus_tard(t, hours=2)
    assert len(dites()) == 1
    outlook(True)
    assert dites() == [] and t.base.reglages()["rappels"] == {} and not t.alertes.notifieur.vue[1]


def test_outlook_rouvert_est_lu_aussitot(t, outlook, dites):
    outlook(False)
    dites()
    t.messagerie.essai = maintenant()
    assert not t._courrier_du()
    outlook(True)
    dites()
    assert t._courrier_du()


def test_outlook_jamais_connecte(t, outlook, dites):
    t.base.regler(messagerie={**t.base.reglages()["messagerie"], "actif": False})
    dites(), plus_tard(t, minutes=6)
    assert dites()[0][0] == "Outlook n'est pas connecté à Tiroir"
    plus_tard(t, hours=5)
    assert dites() == []  # une fois par jour
    plus_tard(t, hours=20)
    assert len(dites()) == 1
    t.base.regler(alertes={**t.base.reglages()["alertes"], "sources": False})
    plus_tard(t, days=3)
    assert dites() == [] and not t.alertes.notifieur.vue[1]


def test_messagerie_a_la_demande_ou_absente(t, outlook, dites):
    m = t.base.reglages()["messagerie"]
    outlook(False)
    t.base.regler(messagerie={**m, "frequence": {"mode": "manuel"}})
    dites(), plus_tard(t, days=1)
    assert dites() == []
    t.base.regler(messagerie={**m, "actif": False})
    t.messagerie.presentes = float("inf"), [{"id": "outlook-nouveau", "nom": "Nouvel Outlook", "utilisable": False, "ouvert": False}]
    dites(), plus_tard(t, days=1)
    assert dites() == [] and t.messagerie.lien()["etat"] == "impossible"


def test_dossier_debranche(t, tmp_path, dites):
    (tmp_path / "entree").rename(tmp_path / "ailleurs")
    t.analyser_dossier()
    dites(), plus_tard(t, minutes=6)
    [(titre, texte)] = dites()
    assert titre == "Un dossier n'est plus surveillé" and texte == "Le dossier d'entrée est introuvable."


def test_etat_de_la_messagerie(t, s, outlook, monkeypatch):  # noqa: F811
    lien = lambda: appel(s, "GET", "/api/etat")[1]["messagerie"]["lien"]["etat"]  # noqa: E731
    assert lien() == "connectee"
    outlook(False)
    assert lien() == "fermee"
    outlook(True)
    monkeypatch.setattr(messagerie, "ouvrir_outlook", lambda: 1 / 0)
    t.messagerie._passer()
    assert lien() == "panne"
    ouverts = []
    monkeypatch.setattr(systeme, "ouvrir_outlook", lambda: ouverts.append(1))
    assert appel(s, "POST", "/api/messagerie/ouvrir", {})[0].status == 200 and ouverts == [1]


# --------------------------------------------------------------------------- veille


def test_veiller(s, t, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("TIROIR_DEMARRAGE", str(tmp_path / "demarrage"))
    parti = []
    s.actions.quitter = lambda req: parti.append(1)
    t.alertes.quitter = lambda: parti.append(2)
    fermer = lambda: appel(s, "POST", "/api/fenetre-fermee", {})[1]["reste"]  # noqa: E731
    assert not fermer() and parti == [1]  # à la demande, et jamais demandé : comme avant
    r, e = appel(s, "PUT", "/api/reglages", {"veille": "oui"})
    assert e["veille"] == {"choix": "oui", "demarre": True} and fermer() and parti == [1]
    e = appel(s, "PUT", "/api/reglages", {"veille": "non", "frequence": {"mode": "continu"}})[1]
    assert e["veille"] == {"choix": "non", "demarre": False} and not fermer() and parti == [1, 1]
    assert appel(s, "PUT", "/api/reglages", {"veille": "peut-être"})[0].status == 400


def test_sans_veille_tiroir_finit_puis_s_arrete(s, t, poser, dites, monkeypatch):  # noqa: F811
    t.base.regler(veille="non")
    parti = []
    t.alertes.quitter = lambda: parti.append(1)
    poser("a.pdf", facture(1))
    t.analyser_dossier()
    assert appel(s, "POST", "/api/fenetre-fermee", {})[1]["reste"]
    assert dites() == [] and not parti
    traiter(t)
    assert len(dites()) == 1 and not parti  # l'alerte d'abord
    dites()
    assert parti == [1]


def test_demarrage_deja_choisi_avant_la_mise_a_jour(t, monkeypatch, tmp_path):
    monkeypatch.setenv("TIROIR_DEMARRAGE", str(tmp_path / "demarrage"))
    systeme.demarrage_auto(True)
    monkeypatch.setattr(t.maj, "demarrer", lambda: None)
    monkeypatch.setattr(t, "_boucle", lambda: None)
    t.demarrer()
    assert t.base.reglages()["veille"] == "oui"


def test_menu_de_l_icone(t, poser, outlook, dites):
    poser("a.pdf", facture(1))
    traiter(t)
    lignes = [x and x[0] for x in t.alertes.menu()]
    assert lignes == ["Ouvrir Tiroir", "Voir 1 nouveau devis ou facture", "Analyser maintenant", None, "Outlook est connecté", "Réglages des alertes", None, "Arrêter Tiroir"]


# --------------------------------------------------------------------------- Windows


def test_textes_trop_longs():
    assert notification.abreger("a" * 63, 63) == "a" * 63 and len(notification.abreger("a" * 90, 63)) == 63
    long = notification.abreger("📄" * 60, 63)
    assert long.endswith("…") and len(long.encode("utf-16-le")) <= 126


@pytest.mark.skipif(not notification.WINDOWS, reason="Windows seulement")
class TestNotifieur:
    """La fenêtre invisible et ses messages sont vrais ; seul l'affichage est remplacé."""

    @pytest.fixture
    def n(self, monkeypatch):
        monkeypatch.setattr(notification, "ESSAIS", None)
        u, shell = notification._bibliotheques()
        ordres, refuse = [], []

        class Shell:
            @staticmethod
            def Shell_NotifyIconW(ordre, p):
                ordres.append((ordre, p._obj.bulle or p._obj.titre))
                return 0 if refuse else 1

        monkeypatch.setattr(notification, "_bibliotheques", lambda: (u, Shell))
        ouvertures = []
        x = notification.Notifieur(lambda: ouvertures.append(1), list)
        x.ordres, x.refuse, x.ouvertures = ordres, refuse, ouvertures
        x.dire = lambda quoi, message=notification.RAPPEL: u.PostMessageW(x.fenetre, message, 0, quoi)
        yield x
        x.arreter()
        assert not x.fil.is_alive() and x.fenetre is None and ordres[-1][0] == 2  # icône retirée, fil arrêté

    @staticmethod
    def attendre(vrai):
        for _ in range(300):
            if vrai():
                return
            time.sleep(0.01)
        raise AssertionError("trop long")

    def test_clics(self, n):
        clics = []
        n.etat("Tiroir surveille vos documents", False)
        n.demarrer()
        self.attendre(lambda: (0, "Tiroir surveille vos documents") in n.ordres)
        n.montrer("Titre", "Texte", lambda: clics.append(1))
        self.attendre(lambda: (1, "Titre") in n.ordres)
        n.dire(notification.CLIQUEE)
        self.attendre(lambda: clics)
        n.dire(notification.CHOISIE)  # sur l'icône elle-même
        self.attendre(lambda: n.ouvertures)
        assert clics == [1] and n.ouvertures == [1]
        n.etat("Outlook est fermé", True)
        self.attendre(lambda: (1, "Outlook est fermé") in n.ordres)
        avant = len(n.ordres)
        n.etat("Outlook est fermé", True)  # rien de changé : Windows n'est pas dérangé
        time.sleep(0.05)
        assert len(n.ordres) == avant

    def test_barre_des_taches_pas_encore_la(self, n):
        """Tiroir démarre avec Windows, parfois avant l'Explorateur."""
        n.refuse.append(1)
        n.demarrer()
        self.attendre(lambda: n.fenetre and n.ordres)
        time.sleep(0.05)
        assert not n.posee
        n.refuse.clear()
        n.dire(0, n.relance)
        self.attendre(lambda: n.posee)

    @pytest.mark.parametrize("messages,vue", [((notification.AFFICHEE,), True), ((notification.AFFICHEE, notification.EXPIREE), False), ((), False)])
    def test_windows_l_a_t_il_affichee(self, n, monkeypatch, messages, vue):
        monkeypatch.setattr(notification, "AUSSITOT", 0.2)
        n.demarrer()
        self.attendre(lambda: n.fenetre)
        n.montrer = lambda *a: [n.dire(m) for m in messages]
        assert n.essayer("Essai", "Texte", lambda: None, delai=0.5) is vue


def test_heure_des_alertes(t):
    """Les deux recherches de chaque tour passent par un index : elles ne coûtent rien, même avec des milliers de documents."""
    for sql in (f"SELECT id FROM documents WHERE {alertes.NOUVEAUX} AND alerte=1", "SELECT id FROM documents WHERE rappel=0 AND suivi='a_payer' AND +statut='classe' AND date_echeance BETWEEN 'a' AND 'b'"):
        assert any("i_alerte" in x["detail"] or "i_rappel" in x["detail"] for x in t.base.lire(f"EXPLAIN QUERY PLAN {sql}")), sql


def test_une_erreur_imprevue_n_arrete_pas_la_surveillance(t):
    tours = []

    def tour():
        tours.append(1)
        if len(tours) < 3:
            raise RuntimeError("essai")

    t.alertes.tour = tour
    fil = threading.Thread(target=t._boucle, daemon=True)
    fil.start()
    for n in (1, 2, 3):
        fin = time.time() + 10
        while len(tours) < n and time.time() < fin:
            t.reveil.set()
            time.sleep(0.02)
    assert len(tours) >= 3 and fil.is_alive()
    assert [x["action"] for x in t.base.lire("SELECT action FROM journal WHERE action LIKE 'Erreur%'")] == ["Erreur, nouvel essai dans un instant : RuntimeError: essai"]  # notée une seule fois
    t.fin.set()
    t.reveil.set()
    fil.join(10)
    assert not fil.is_alive()


def test_ne_pas_deranger_remet_l_alerte_a_plus_tard(t, poser, dites, monkeypatch):
    """Windows jette l'alerte : Tiroir la garde, sans insister, et y joint ce qui arrive entre-temps."""
    dites.vue = False
    poser("a.pdf", facture(1, date.today() + timedelta(days=3)))
    traiter(t)
    assert dites() == [] and etats(t) == [alertes.A_DIRE] and t.alertes.nombre() == 1
    assert t.base.document(1)["rappel"] == 0 and t.alertes.apres > time.time() + alertes.PLUS_TARD - 60
    poser("b.pdf", facture(2, nom="Garage Fictif SARL"))
    traiter(t)
    dites.vue = True
    t.alertes.tour()  # pas encore l'heure
    assert dites.res == [] and [x[0] for x in dites()] == ["2 nouvelles factures"] and etats(t) == [alertes.DITE] * 2

    # vue dans Tiroir pendant que Windows la refusait : elle ne revient pas
    poser("c.pdf", facture(3, nom="Imprimerie Fictive SARL"))
    traiter(t)
    t.alertes.apres, t.alertes.notifieur.essayer = 0, lambda *x: t.alertes.vues(3)
    t.alertes.tour()
    assert etats(t) == [alertes.DITE] * 2 + [alertes.RIEN]

    # toutes les notifications coupées : inutile d'insister, l'accueil les montre
    monkeypatch.setattr(alertes, "permises", lambda: False)
    poser("d.pdf", facture(4, nom="Menuiserie Fictive SARL"))
    traiter(t)
    t.alertes.apres = 0
    t.alertes.tour()
    assert etats(t)[3] == alertes.DITE and t.alertes.apres < time.time() + 60


def test_ne_pas_deranger_ne_consomme_pas_un_rappel(t, dites, monkeypatch):
    monkeypatch.setattr(alertes, "DELAI", 0)
    monkeypatch.setattr(t.messagerie, "lien", lambda: {"etat": "a_connecter", "client": "outlook", "nom": "Outlook"})
    dites.vue = False
    assert dites() == [] and t.base.reglages()["rappels"] == {}
    dites.vue = True
    assert len(dites()) == 1 and "a_connecter" in t.base.reglages()["rappels"] and dites() == []


def test_ne_pas_deranger_ne_retient_pas_tiroir_en_memoire(t, poser, dites):
    """Sans veille, fenêtre fermée : Tiroir s'arrête même si Windows refuse l'alerte. L'accueil la montrera."""
    arrets = []
    t.alertes.quitter = lambda: arrets.append(1)
    dites.vue = False
    poser("a.pdf", facture(1))
    traiter(t)
    assert dites() == [] and not arrets
    t.alertes.partir = True  # la fenêtre se ferme pendant la demi-heure d'attente
    t.alertes.tour()
    assert arrets == [1] and etats(t) == [alertes.A_DIRE]
