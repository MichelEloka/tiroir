"""Lecture de tous les formats de texte, avec le vrai lecteur."""

import zipfile
from datetime import datetime
from email.message import EmailMessage

import pytest
from bureautique import docx, msg, odt, ole, pptx, rtf, xlsx
from tiroir import courriels, regles, textes
from tiroir.ouvrier import traiter

FACTURE = ["Plomberie Imaginaire SARL", "# FACTURE", "N° FA-7", "Date : 04/11/2026", "Échéance : 04/12/2026", [["Total HT", "100,00 €"], ["TVA 20 %", "20,00 €"], ["Total TTC", "120,00 €"]]]
PLAT = [x for b in FACTURE for x in ([b.removeprefix("# ")] if isinstance(b, str) else ["\t".join(l) for l in b])]
WEB = "<html><head><title>non</title><style>p{color:red}</style></head><body><p>Plomberie Imaginaire SARL</p><h1>FACTURE</h1><p>N° FA-7<br>Date : 04/11/2026<br>&Eacute;ch&eacute;ance : 04/12/2026</p>" \
      "<table><tr><td>Total HT</td><td>100,00 €</td></tr><tr><td>TVA 20 %</td><td>20,00 €</td></tr><tr><td>Total TTC</td><td>120,00&nbsp;€</td></tr></table><script>alert(1)</script></body></html>"


@pytest.fixture
def lire(tmp_path):
    def _lire(nom, octets):
        f = tmp_path / nom
        f.write_bytes(octets)
        r = traiter({"chemin": str(f), "apercu": str(tmp_path / "apercu"), "coeurs": 1})
        return r, regles.en_texte(r["segments"])

    return _lire


@pytest.mark.parametrize("nom, octets", [
    ("f.docx", docx(FACTURE)), ("f.odt", odt(FACTURE)), ("f.rtf", rtf(PLAT)), ("f.txt", "\n".join(PLAT).encode()), ("f.txt", "\r\n".join(PLAT).encode("cp1252")),
    ("f.txt", "\n".join(PLAT).encode("utf-16")), ("f.html", WEB.encode()), ("f.html", WEB.replace("<head>", "<head><meta charset=windows-1252>").encode("cp1252")),
])
def test_la_meme_facture_dans_chaque_format(lire, tmp_path, nom, octets):
    r, texte = lire(nom, octets)
    c = {k: v.valeur for k, v in regles.extraire(r["segments"]).items()}
    assert (c["type"], c["numero"], c["date_document"], c["date_echeance"], c["total_ttc"]) == ("facture", "FA-7", "2026-11-04", "2026-12-04", 120.0), texte
    assert c["emetteur"] == "Plomberie Imaginaire SARL" and r["methode"] == "fichier"
    assert r["apercus"] == 1 and (tmp_path / "apercu-0.jpg").stat().st_size > 5000
    assert all(0 <= s["x"] <= 1 and 0 <= s["y"] <= 1 and s["w"] > 0 for s in r["segments"])
    assert "alert" not in texte and "color" not in texte


def test_tableur(lire):
    r, texte = lire("suivi.xlsx", xlsx([["Client", "Début", "Montant"], ["Atelier Fictif", datetime(2026, 3, 2), 1250.5], ["Garage Modèle", datetime(2026, 4, 15), 12]], "Ventes"))
    assert "Ventes" in texte and "02/03/2026" in texte and "1 250,50" in texte and "Garage Modèle" in texte
    for contenu, attendu in ((b"nom;ville\nAtelier Fictif;Exempleville\n", "Exempleville"), (b"une seule colonne\nsans separateur\n", "sans separateur")):
        assert attendu in lire("liste.csv", contenu)[1]
    assert "Atelier Fictif" in lire("c.ods", odt([[["Client", "Ville"], ["Atelier Fictif", "Exempleville"]]], "spreadsheet"))[1]


def test_presentation_une_page_par_vue(lire):
    r, texte = lire("p.pptx", pptx([["Projet d'atelier", "Calendrier et budget"], ["Budget", "Machines : 12 000 €"]]))
    assert r["pages"] == 2 and "Machines : 12 000 €" in texte
    assert regles.titre_de(regles.Page(r["segments"]))[1] == "Projet d'atelier"


def test_long_document_lu_en_entier_mais_peu_dessine(lire, tmp_path):
    r, texte = lire("long.txt", "\n\n".join(f"Paragraphe {n} : le matériel est contrôlé chaque mois par le responsable." for n in range(900)).encode())
    assert "Paragraphe 899" in texte and r["pages"] > textes.APERCUS == r["apercus"]
    assert len(list(tmp_path.glob("apercu-*.jpg"))) == textes.APERCUS


def test_fichiers_impossibles_a_lire(lire, tmp_path):
    for nom, octets in (("a.docx", b"PK rien"), ("b.docx", ole({"EncryptedPackage": b"x" * 200, "EncryptionInfo": b"y" * 50})), ("c.doc", ole({"Autre": b"x" * 5000})), ("d.pptx", xlsx([["a"]])), ("e.xlsx", docx(["a"]))):
        with pytest.raises(textes.Illisible):
            lire(nom, octets)
    bombe = tmp_path / "bombe.docx"
    with zipfile.ZipFile(bombe, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b" " * (textes.PARTIE + 1))
    with pytest.raises(textes.Illisible, match="volumineux"):
        traiter({"chemin": str(bombe), "apercu": str(tmp_path / "x"), "coeurs": 1})


def test_entites_xml_refusees(tmp_path):
    """Un document piégé ne peut ni lire un fichier de l'ordinateur, ni remplir la mémoire."""
    chemin = tmp_path / "piege.docx"
    piege = zipfile.ZipFile(chemin, "w")
    piege.writestr("word/document.xml", '<!DOCTYPE d [<!ENTITY a SYSTEM "file:///C:/Windows/win.ini">]><w:document xmlns:w="w"><w:body><w:p><w:r><w:t>debut &a; fin</w:t></w:r></w:p></w:body></w:document>')
    piege.close()
    with pytest.raises(Exception) as e:
        traiter({"chemin": str(chemin), "apercu": str(chemin), "coeurs": 1})
    assert "fonts" not in str(e.value)


# ------------------------------------------------------------------ e-mails


def test_msg_outlook(tmp_path):
    f = tmp_path / "m.msg"
    f.write_bytes(msg("Votre facture 📎 d'octobre", "Papeterie Fictive", "Compta@papeterie.example", "Bonjour,\nCi-joint.", datetime(2026, 10, 5, 14, 30), [("facture.pdf", b"%PDF" * 2000), ("note.txt", b"court")], "<1@x>"))
    c = courriels.lire(f)
    assert (c.objet, c.nom, c.adresse, c.date, c.cle) == ("Votre facture 📎 d'octobre", "Papeterie Fictive", "compta@papeterie.example", datetime(2026, 10, 5, 14, 30), "<1@x>")
    assert [(n, len(b)) for n, b in c.pieces] == [("facture.pdf", 8000), ("note.txt", 5)] and "Ci-joint" in c.texte


def test_eml_image_de_signature_ignoree(tmp_path):
    m = EmailMessage()
    m["From"], m["Subject"], m["Date"] = "Alix Modèle <alix@exemple.example>", "Réunion", "Mon, 05 Oct 2026 14:30:00 +0000"
    m.set_content("Bonjour")
    m.add_alternative('<p>Bonjour <img src="cid:logo1"></p>', subtype="html")
    m.get_payload()[1].add_related(b"\x89PNG" * 2000, "image", "png", cid="<logo1>", filename="logo.png")
    m.add_attachment(b"PK" * 3000, maintype="application", subtype="octet-stream", filename="plan été.docx")
    (tmp_path / "m.eml").write_bytes(bytes(m))
    c = courriels.lire(tmp_path / "m.eml")
    assert [n for n, _ in c.pieces] == ["plan été.docx"] and c.nom == "Alix Modèle" and c.adresse == "alix@exemple.example"


def test_un_email_se_lit_comme_un_document(lire):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "Alix Modèle <alix@exemple.example>", "contact@modele.example", "Changement d'horaires"
    m.set_content("Bonjour,\n\nLe magasin ouvrira à 10 h dès lundi.\n")
    _, texte = lire("m.eml", bytes(m))
    assert "Changement d'horaires" in texte and "Alix Modèle" in texte and "10 h dès lundi" in texte
