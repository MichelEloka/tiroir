"""Lecture de la messagerie de l'ordinateur, avec un faux Outlook et un faux profil Thunderbird : jamais une vraie boîte."""

import os
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

import pytest
from bureautique import docx, msg
from conftest import FACTURE

from tiroir import messagerie
from test_categories import CONTRAT, finir, s  # noqa: F401
from test_serveur import appel
from test_traitement import fichiers

HIER = datetime.now().replace(microsecond=0) - timedelta(hours=12)


class Com:
    """Objet Outlook factice : propriétés et méthodes appelées par leur nom, comme avec COM."""

    def __init__(self, **membres):
        self.membres, self.appels = membres, []

    def GetIDsOfNames(self, nom):
        return [nom]

    def Invoke(self, nom, *args, _invkind):
        assert _invkind == 3
        self.appels.append(nom)
        if nom not in self.membres:
            raise OSError(nom)
        v = self.membres[nom]
        return v(*args) if callable(v) else v


def liste(elements):
    return Com(Count=len(elements), Item=lambda i: elements[i - 1], Sort=lambda *a: elements.sort(key=lambda m: m.membres["ReceivedTime"], reverse=True))


def mail(objet, adresse="compta@papeterie.example", nom="Papeterie Fictive", quand=HIER, pieces=(("facture.pdf", b"%PDF" * 2000),), exchange=False):
    ident = f"<{objet}@exemple>"

    def enregistrer(chemin, genre):
        assert genre == 9
        Path(chemin).write_bytes(msg(objet, nom, adresse, "Bonjour", quand, pieces, ident))

    acces = Com(GetProperty=lambda p: {"0x1035001F": ident, "0x5D01001F": adresse}[p.rsplit("/", 1)[1]])
    return Com(Class=43, ReceivedTime=quand, SenderEmailAddress="/O=ENTREPRISE/CN=X" if exchange else adresse, SenderName=nom, Subject=objet, EntryID=objet, Attachments=liste(list(pieces)), PropertyAccessor=acces, SaveAs=enregistrer)


def boite(reception, tiroir=(), sous=()):
    def dossier(nom, mails, enfants=()):
        mails = list(mails)
        return Com(Name=nom, EntryID=nom, Items=lambda: liste(mails), Folders=liste(list(enfants)))

    r = dossier("Boîte de réception", reception, [dossier("Clients", sous)])
    racine = Com(Name="moi", Folders=liste([r, dossier("Éléments supprimés", [mail("Supprimé")]), dossier("Tiroir", tiroir)]))
    return Com(GetNamespace=lambda n: Com(Stores=liste([Com(GetDefaultFolder=lambda n: r, GetRootFolder=lambda: racine), Com()])))  # le second compte ne répond pas


@pytest.fixture
def outlook(t, monkeypatch):
    def _outlook(app, **c):
        monkeypatch.setattr(messagerie, "ouvrir_outlook", lambda: app)
        t.base.regler(messagerie={**t.base.reglages()["messagerie"], "actif": True, "client": "outlook", **c})

    return _outlook


def recus(t):
    return [(d["origine"], d["source"]) for d in t.base.lire("SELECT origine, source FROM documents ORDER BY id")]


# ------------------------------------------------------------------ choix des e-mails


@pytest.mark.parametrize("filtre, oui", [
    ({"expediteur": "compta@papeterie.example"}, True), ({"expediteur": "@papeterie.example"}, True), ({"expediteur": "papeterie.example"}, True), ({"expediteur": "papeterie fictive"}, True),
    ({"expediteur": "x@autre.example, papeterie"}, True), ({"expediteur": "erie.example"}, False), ({"expediteur": "autre"}, False),
    ({"titre": "facture"}, True), ({"titre": "avoir, FACTURE"}, True), ({"titre": "relance"}, False), ({"expediteur": "papeterie", "titre": "relance"}, False), ({"expediteur": "papeterie", "titre": "facture"}, True),
])
def test_filtres(filtre, oui):
    c = {"tous": False, "filtres": messagerie.verifier_filtres([filtre])}
    assert messagerie.retenu(c, "Papeterie Fictive", "compta@papeterie.example", "Votre facture d'octobre", False) == oui


@pytest.mark.parametrize("filtre, oui", [
    ({"titre": r"facture|devis"}, True), ({"titre": r"^facture"}, False), ({"titre": r"^votre facture"}, True), ({"titre": r"d.octobre$"}, True), ({"titre": r"facture n° ?\d+"}, False),
    ({"titre": "VOTRE.*OCTOBRE"}, True), ({"titre": "vôtre fâcture"}, True),  # ni la casse ni les accents ne comptent
    ({"expediteur": r"^(compta|facturation)@"}, True), ({"expediteur": r"@(assureur|banque)\.fr$"}, False), ({"expediteur": "fictive$"}, True),  # l'adresse, ou le nom affiché
    ({"expediteur": r"@papeterie\.", "titre": "devis"}, False), ({"expediteur": r"@papeterie\.", "titre": "facture"}, True),
])
def test_motifs(filtre, oui):
    c = {"tous": False, "filtres": messagerie.verifier_filtres([{**filtre, "motif": True}])}
    assert messagerie.retenu(c, "Papeterie Fictive", "compta@papeterie.example", "Votre facture d'octobre", False) == oui


@pytest.mark.parametrize("motif", ["(facture", "[a-", "*facture", "(a+)+$", "(?:(?:x*)y?)*z", "(a|aa)+$", "(a{0,20}){0,20}$", ".*.*.*.*x", "(a?){30}a{30}", "a?" * 40 + "a" * 40, "(a|aa)" * 24])
def test_motif_refuse_simplement(motif):
    with pytest.raises(ValueError, match="motif"):
        messagerie.verifier_filtres([{"titre": motif, "motif": True}])
    assert messagerie.verifier_filtres([{"titre": motif}])  # sans la case « motif », ce ne sont que des lettres


def test_surveiller_les_adresses_les_titres_ou_les_deux():
    ligne = [{"expediteur": "@papeterie.example", "titre": "devis"}]
    pris = lambda quoi: messagerie.retenu({"tous": False, "filtres": messagerie.verifier_filtres(ligne, quoi)}, "Papeterie", "compta@papeterie.example", "Votre facture", False)  # noqa: E731
    assert (pris("expediteurs"), pris("titres"), pris("deux")) == (True, False, False)
    assert messagerie.verifier_filtres([{"expediteur": "", "titre": "devis"}], "expediteurs") == []
    with pytest.raises(ValueError):
        messagerie.verifier_filtres(ligne, "tout")
    assert messagerie.retenu({"tous": False, "filtres": [{"expediteur": "", "titre": "facture"}]}, "a", "a@b", "Votre facture", False)  # réglage d'une version précédente


def test_essayer_un_filtre(s):  # noqa: F811
    essai = lambda **c: appel(s, "POST", "/api/messagerie/essayer", c)[1]  # noqa: E731
    assert essai(champ="titre", cherche="facture|devis", motif=True, texte="Votre devis n° 12") == {"pris": True, "erreur": ""}
    assert not essai(champ="titre", cherche="facture|devis", texte="Votre devis n° 12")["pris"] and not essai(champ="titre", cherche="", motif=True, texte="x")["pris"]
    assert essai(champ="expediteur", cherche="@assureur.fr", texte="contrats@assureur.fr")["pris"] and "refermé" in essai(champ="titre", cherche="(facture", motif=True, texte="x")["erreur"]


def test_filtre_vide_ne_prend_pas_tout():
    assert messagerie.verifier_filtres([{"expediteur": " ", "titre": ""}]) == []
    assert not messagerie.retenu({"tous": False, "filtres": []}, "a", "a@b", "c", True)
    assert messagerie.retenu({"tous": True, "filtres": []}, "a", "a@b", "c", True) and not messagerie.retenu({"tous": True, "filtres": []}, "a", "a@b", "c", False)


# ------------------------------------------------------------------ Outlook


def test_outlook_expediteur_choisi(t, outlook, tmp_path):
    app = boite([mail("Votre facture"), mail("Publicité", "pub@autre.example", "Autre"), mail("Vieille facture", quand=HIER - timedelta(days=60))], sous=[mail("Facture rangée", exchange=True, pieces=[("f2.pdf", b"%PD2" * 2000)])])
    outlook(app, filtres=[{"expediteur": "@papeterie.example", "titre": ""}])
    assert t.messagerie.passer() == 2 and recus(t) == [("facture.pdf", "e-mail"), ("f2.pdf", "e-mail")]
    finir(t)
    d = t.base.lire("SELECT * FROM documents ORDER BY id")[0]
    c = t.base.un("SELECT * FROM courriels WHERE id=?", d["courriel"])
    assert (c["nom"], c["adresse"], c["objet"]) == ("Papeterie Fictive", "compta@papeterie.example", "Votre facture") and d["date_fichier"] == HIER.isoformat()
    assert t.messagerie.passer() == 0  # rien n'est pris deux fois
    t.messagerie.reprendre()
    assert t.messagerie.passer() == 0
    assert not list((t.dossier / "courriels").iterdir()) and len(list((t.dossier / "imports").iterdir())) == 2


def test_outlook_rien_n_est_modifie(t, outlook):
    m = mail("Votre facture")
    outlook(boite([m]), tous=True)
    t.messagerie.passer()
    assert set(m.appels) <= {"Class", "ReceivedTime", "SenderEmailAddress", "SenderName", "Subject", "Attachments", "PropertyAccessor", "EntryID", "SaveAs"}


def test_dossier_tiroir_toujours_pris(t, outlook):
    outlook(boite([mail("Autre")], tiroir=[mail("Message sans pièce jointe", pieces=(), quand=HIER - timedelta(days=300))]))
    assert t.messagerie.passer() == 1 and recus(t) == [("Message sans pièce jointe.msg", "e-mail")]


def test_garder_aussi_le_texte(t, outlook):
    outlook(boite([mail("Votre facture")]), tous=True, texte=True)
    assert t.messagerie.passer() == 2 and [n for n, _ in recus(t)] == ["facture.pdf", "Votre facture.msg"]


def test_outlook_ferme_n_est_pas_une_erreur(t, monkeypatch):
    monkeypatch.setattr(messagerie, "outlook_ouvert", lambda: False)
    t.base.regler(messagerie={**t.base.reglages()["messagerie"], "actif": True, "client": "outlook"})
    t.messagerie._passer()
    assert "sera ouvert" in t.messagerie.message and not t.base.lire("SELECT * FROM journal WHERE action LIKE 'Messagerie%'")
    assert t.base.reglages()["passages"].get("messagerie") is None  # les jours manqués seront relus


def test_un_email_abime_ou_protege_n_arrete_pas_les_autres(t, outlook):
    abime, protege = mail("Abime"), mail("Protege")
    abime.membres["SaveAs"] = lambda chemin, genre: Path(chemin).write_bytes(b"pas un e-mail")
    protege.membres.pop("SaveAs")
    outlook(boite([protege, abime, mail("Facture 12")]), tous=True)
    t.messagerie._passer()
    assert sorted(n for n, _ in recus(t)) == ["E-mail illisible.msg", "facture.pdf"]
    assert "« Protege »" in t.messagerie.message and "Facture" not in t.messagerie.message
    t.messagerie.complet = None
    assert t.messagerie.passer() == 0, "l'e-mail abîmé ne doit pas revenir à chaque passage"


def test_outlook_ferme_en_cours_de_route(t, outlook):
    """Les e-mails qui restaient à lire ne sont pas oubliés, et les premiers ne sont pas pris deux fois."""
    app = boite([mail("Un"), mail("Vieux", quand=HIER - timedelta(days=5), pieces=(("ancienne.pdf", b"%PDF-" * 2000),))])
    ouvert = app.membres["GetNamespace"]

    def fermer(chemin, genre):
        app.membres.pop("GetNamespace", None)
        raise OSError("fermé")

    ancien = [m for m in _reception(app) if m.membres["Subject"] == "Vieux"][0]
    enregistrer, ancien.membres["SaveAs"] = ancien.membres["SaveAs"], fermer
    outlook(app, tous=True)
    t.messagerie._passer()
    assert t.messagerie.message and not t.messagerie.etat()["dernier"]
    app.membres["GetNamespace"], ancien.membres["SaveAs"] = ouvert, enregistrer
    t.messagerie._passer()
    assert sorted(n for n, _ in recus(t)) == ["ancienne.pdf", "facture.pdf"] and not t.messagerie.message


def _reception(app):
    e = app.membres["GetNamespace"]("MAPI").membres["Stores"].membres["Item"](1).membres["GetDefaultFolder"](6).membres["Items"]()
    return [e.membres["Item"](i + 1) for i in range(e.membres["Count"])]


def test_messagerie_en_panne(t, monkeypatch):
    def panne():
        raise RuntimeError("COM")

    monkeypatch.setattr(messagerie, "ouvrir_outlook", panne)
    t.base.regler(messagerie={**t.base.reglages()["messagerie"], "actif": True, "client": "outlook"})
    t.messagerie._passer()
    assert "réessaiera" in t.messagerie.message


# ------------------------------------------------------------------ Thunderbird


def eml(objet, adresse="compta@papeterie.example", quand=HIER, statut="0001", pieces=True):
    m = EmailMessage()
    m["From"], m["Subject"], m["Message-ID"] = f"Papeterie Fictive <{adresse}>", objet, f"<{abs(hash(objet))}@x>"
    m["Date"] = quand.astimezone()
    m["X-Mozilla-Status"] = statut
    m.set_content("Bonjour,\nFrom ici, tout va bien.\n")
    if pieces:
        m.add_attachment(objet.encode() * 500, maintype="application", subtype="pdf", filename=f"{objet}.pdf")
    return b"From - Mon Oct  5 14:30:00 2026\n" + bytes(m).replace(b"\nFrom ici", b"\n>From ici") + b"\n"


@pytest.fixture
def thunderbird(t, tmp_path, monkeypatch):
    p = tmp_path / "roaming" / "Thunderbird"
    (p / "Profiles/abc.default/ImapMail/imap.exemple.example/INBOX.sbd").mkdir(parents=True)
    (p / "profiles.ini").write_text("[Install1]\nDefault=Profiles/abc.default\n[Profile0]\nPath=Profiles/vieux\nIsRelative=1\nDefault=1\n", "utf-8")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    t.base.regler(messagerie={**t.base.reglages()["messagerie"], "actif": True, "client": "thunderbird", "filtres": [{"expediteur": "@papeterie.example", "titre": ""}]})
    racine = p / "Profiles/abc.default/ImapMail/imap.exemple.example"

    def ecrire(nom, *messages, ajouter=False):
        f = racine / nom
        with open(f, "ab" if ajouter else "wb") as b:
            b.write(b"".join(messages))
        os.utime(f, (time.time() - 60 + len(messages),) * 2)
        return f

    return ecrire


def test_thunderbird(t, thunderbird):
    thunderbird("INBOX", eml("un"), eml("efface", statut="0009"), eml("ailleurs", "x@autre.example"), eml("vieux", quand=HIER - timedelta(days=90)))
    thunderbird("INBOX.msf", b"index")
    thunderbird("Sent", eml("envoye"))
    thunderbird("Tiroir", eml("choisi", "ami@autre.example", quand=HIER - timedelta(days=90)))
    t.messagerie.passer()
    assert sorted(n for n, _ in recus(t)) == ["choisi.pdf", "un.pdf"]
    thunderbird("INBOX", eml("deux", quand=HIER - timedelta(days=3)), ajouter=True)  # envoyé il y a longtemps, mais tout juste arrivé
    assert t.messagerie.passer() == 1  # seule la suite de la boîte est lue
    thunderbird("INBOX", eml("deux"), eml("trois"))  # boîte compactée : plus courte qu'avant
    assert t.messagerie.passer() == 1 and len(recus(t)) == 4


def test_thunderbird_absent(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert messagerie.profil_thunderbird() is None


# ------------------------------------------------------------------ service


def test_reglages_et_routes(s, t, monkeypatch, thunderbird):  # noqa: F811
    monkeypatch.setattr(messagerie, "clients", lambda: [{"id": "thunderbird", "nom": "Thunderbird", "utilisable": True, "ouvert": True}, {"id": "outlook-nouveau", "nom": "Nouvel Outlook", "utilisable": False, "ouvert": False}])
    thunderbird("INBOX", eml("un"))
    assert appel(s, "PUT", "/api/messagerie", {"actif": True, "client": "outlook-nouveau"})[0].status == 400
    assert appel(s, "PUT", "/api/messagerie", {"mot_de_passe": "x"})[0].status == 400
    v = appel(s, "PUT", "/api/messagerie", {"actif": True, "client": "thunderbird", "filtres": [{"expediteur": "papeterie"}, {}], "frequence": {"mode": "heure"}})[1]
    assert v["reglages"]["filtres"] == [{"expediteur": "papeterie", "titre": "", "motif": False}] and v["reglages"]["frequence"]["mode"] == "heure"
    assert t._courrier_du()
    assert appel(s, "POST", "/api/messagerie/relever", {})[0].status == 200
    limite = time.time() + 10
    while t.messagerie.etat()["en_cours"] and time.time() < limite:
        time.sleep(0.05)
    assert recus(t) == [("un.pdf", "e-mail")] and not t._courrier_du()  # prochaine lecture dans une heure
    finir(t)
    i = t.base.un("SELECT id FROM documents")["id"]
    assert appel(s, "GET", f"/api/documents/{i}")[1]["mail"]["adresse"] == "compta@papeterie.example"


def test_piece_word_dans_un_email(t, tmp_path):
    """De bout en bout, avec le vrai lecteur : e-mail d'Outlook, pièce Word, bonne catégorie, bon nom."""
    from tiroir.lecture import Lecteur

    t.lecteur = Lecteur()
    f = tmp_path / "Dossier.msg"
    f.write_bytes(msg("Contrat à signer", "Ascenseurs Imaginaires", "contact@ascenseurs.example", "Bonjour", HIER, [("doc1.docx", docx(["# CONTRAT DE MAINTENANCE", "Entre Ascenseurs Imaginaires SAS et Société Modèle", "Fait à Ville, le 3 février 2026"]))]))
    t.recevoir(f, "depot")
    finir(t)
    [d] = t.base.lire("SELECT * FROM documents")
    assert (d["type"], d["statut"], d["methode"]) == ("contrat", "classe", "fichier"), d["doutes"]
    assert fichiers(tmp_path / "sortie")[0].startswith("Contrats/2026/2026-02-03_Contrat") and FACTURE and CONTRAT
