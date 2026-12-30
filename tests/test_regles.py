from datetime import date

import pytest
from conftest import FACTURE, segs

from tiroir import facturx, nommage, regles
from tiroir.regles import Champ


@pytest.mark.parametrize("texte, iso", [
    ("04/11/2026", "2026-11-04"), ("le 1er mars 2027", "2027-03-01"), ("9 décembre 2026", "2026-12-09"), ("2026-02-28", "2026-02-28"),
    ("28.11.2026 10:42", "2026-11-28"), ("5/1/27", "2027-01-05"), ("12 AOÛT 2026", "2026-08-12"), ("31/02/2026", None), ("facture 12345", None), ("", None),
])
def test_dates(texte, iso):
    assert regles.lire_date(texte) == iso


@pytest.mark.parametrize("texte, valeur", [
    ("1 820,00 €", [1820.0]), ("1.820,50", [1820.5]), ("1,820.50", [1820.5]), ("12 500 €", [12500.0]), ("TVA 20,00 %", []), ("TVA (5,5 %)", []),
    ("4 003,oo", [4003.0]), ("0,99", [0.99]), ("1\u202f240,00\u00a0€", [1240.0]), ("28/11/2026", []), ("12 500", []),
])
def test_montants(texte, valeur):
    assert regles.montants_de(texte) == valeur


def test_facture_simple():
    c = regles.extraire(FACTURE)
    assert {k: v.valeur for k, v in c.items() if v.valeur is not None} == dict(
        type="facture", emetteur="Plomberie Imaginaire SARL", numero="FA-7", date_document="2026-11-04", date_echeance="2026-12-04",
        total_ht=100.0, tva=20.0, total_ttc=120.0)
    assert regles.a_verifier(c) == []


def test_total_faux_signale():
    faux = [dict(s, t=s["t"].replace("120,00", "130,00")) for s in FACTURE]
    assert ("total_ht", "HT + TVA ne donne pas le total TTC") in regles.a_verifier(regles.extraire(faux))


def test_lettre_qui_cite_une_facture_reste_une_lettre():
    c = regles.extraire(segs("Papeterie Fictive", "Le 18 décembre 2026", "Objet : relance - facture n° 12 impayée", "Madame, Monsieur,",
                             "Notre facture n° 12 de 812,40 € TTC reste impayée.", "Nous vous prions d'agréer nos salutations distinguées."))
    assert c["type"].valeur == "courrier" and c["total_ttc"].valeur is None


def test_le_destinataire_n_est_pas_l_expediteur():
    s = segs("SOCIÉTÉ MODÈLE", "x|Nuage Bureau SAS", "Facture n° 9", "Date : 01/12/2026", "Total TTC|72,00 €")
    assert regles.extraire(s, mes_noms=["Société Modèle"])["emetteur"].valeur == "Nuage Bureau SAS"


def test_document_vide_ou_illisible():
    c = regles.extraire([])
    assert all(v.valeur is None for v in c.values())
    assert regles.a_verifier(c)


def test_date_future_et_echeance_avant_la_date():
    c = regles.extraire(FACTURE)
    c["date_document"] = Champ(f"{date.today().year + 2}-01-01", 1)
    assert {"date_document", "date_echeance"} <= {d[0] for d in regles.a_verifier(c)}


def test_localiser_refuse_ce_qui_n_est_pas_ecrit():
    assert regles.localiser("total_ttc", 120.0, FACTURE)
    assert not regles.localiser("total_ttc", 121.0, FACTURE)
    assert not regles.localiser("numero", "FA-8", FACTURE)
    assert regles.localiser("date_document", "2026-11-04", FACTURE)


# ------------------------------------------------------------------ nommage

CHAMPS = dict(type="facture", date_document="2026-12-15", emetteur="Fournisseur A", numero="F2451", objet=None, total_ttc=248.4, date_echeance=None)
M = nommage.MODELE_DEFAUT


def test_nom_de_l_exemple_du_questionnaire():
    assert nommage.nom_fichier(CHAMPS, M, ".PDF") == "2026-12-15_Facture_Fournisseur-A_F2451.pdf"
    assert nommage.sous_dossier(CHAMPS, M).parts == ("Factures", "2026")


@pytest.mark.parametrize("mauvais", ["..\\..\\Windows", "../../etc/passwd", "C:\\x", "a/b:c*?\"<>|", "CON", "nul", "fin. . .", "\x00\x1f"])
def test_un_nom_ne_sort_jamais_du_dossier(mauvais, tmp_path):
    c = {**CHAMPS, "emetteur": mauvais, "numero": mauvais}
    m = {**M, "dossiers": ["emetteur"], "elements": ["emetteur"]}
    nom, dossier = nommage.nom_fichier(c, m, ".pdf", "x.pdf"), nommage.sous_dossier(c, m)
    assert not set('<>:"/\\|?*') & set(nom) and len(dossier.parts) == 1
    cible = tmp_path / dossier / nom
    assert cible.resolve().is_relative_to(tmp_path.resolve())
    cible.parent.mkdir(exist_ok=True)
    cible.write_text("x")  # Windows accepte vraiment ce nom
    assert cible.exists()


def test_elements_manquants_et_noms_longs():
    vide = dict.fromkeys(CHAMPS)
    assert nommage.nom_fichier(vide, {**M, "elements": ["date", "numero"]}, ".pdf", "scan 12.pdf") == "scan 12.pdf"
    assert len(nommage.nom_fichier({**CHAMPS, "objet": "mot " * 200}, {**M, "elements": ["objet"] * 9}, ".pdf")) < 160


def test_un_fichier_existant_n_est_pas_ecrase(tmp_path):
    (tmp_path / "a.pdf").write_text("1")
    assert nommage.chemin_libre(tmp_path, "a.pdf").name == "a (2).pdf"


# ------------------------------------------------------------------ factur-x


def test_facturx():
    from creer_exemples import MODELE_XML

    xml = MODELE_XML.format(num="TF/1", d="20261215", e="20270115", nom="Télécom & Cie".replace("&", "&amp;"), ht=50, tva=10, ttc=60)
    c = facturx.lire(xml)
    assert (c["emetteur"].valeur, c["total_ttc"].valeur, c["date_document"].valeur) == ("Télécom & Cie", 60.0, "2026-12-15")
    assert regles.a_verifier(c) == []
    assert facturx.lire("<a") is None
    assert facturx.lire('<!DOCTYPE x [<!ENTITY a "b">]>' + xml) is None


def test_un_jour_de_la_semaine_n_est_pas_un_expediteur():
    c = regles.extraire(segs("Cantine de l'Exemple", "Lundi : velouté de courge", "Mardi : lentilles"))
    assert c["emetteur"].valeur == "Cantine de l'Exemple"


def test_le_lieu_et_la_date_ne_sont_jamais_l_expediteur():
    for ligne in ("Exempleville, le 14 décembre 2026", "Fait à Exempleville le 1er mars 2026"):
        c = regles.extraire(segs("Réseau Fantôme", ligne, "Société Modèle", "Objet : intervention sur votre ligne", "Votre accès sera interrompu."), {}, ["Société Modèle"])
        assert c["emetteur"].valeur == "Réseau Fantôme"


def test_un_dossier_ne_prend_ni_nom_reserve_ni_chemin():
    perso = {**nommage.CATEGORIES, "x": {"nom": "CON", "pluriel": "CON"}, "y": {"nom": "../../Ailleurs", "pluriel": "../../Ailleurs"}}
    assert str(nommage.sous_dossier({"type": "x"}, {"dossiers": ["type"]}, perso)) == "CON_"
    d = nommage.sous_dossier({"type": "y"}, {"dossiers": ["type", "texte:..\\\\.."]}, perso)
    assert ".." not in d.parts and not d.is_absolute() and len(d.parts) == 1
