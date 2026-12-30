"""Fabrique des documents entièrement fictifs et la liste des réponses attendues.

Usage : python scripts/creer_exemples.py [dossier]
"""

import io
import json
import random
import sys
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

import pypdfium2 as pdfium
from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFilter, ImageFont

POLICES = Path("C:/Windows/Fonts")
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
CLIENT = ["Société Modèle", "8 avenue Factice", "00000 Exempleville"]
hasard = random.Random(7)


def eur(v, signe=True):
    return f"{v:,.2f}".replace(",", " ").replace(".", ",") + (" €" if signe else "")


def court(d):
    return d.strftime("%d/%m/%Y")


def long(d):
    return f"{d.day} {MOIS[d.month - 1]} {d.year}"


def pdf():
    p = FPDF(format="A4")
    p.set_margin(18)
    p.set_auto_page_break(False)
    p.add_page()
    for s, f in (("", "arial.ttf"), ("B", "arialbd.ttf")):
        p.add_font("A", s, POLICES / f)
    p.set_font("A", size=10)
    return p


def ecrire(p, x, y, t, taille=10, gras=False, droite=False, couleur=(20, 20, 20)):
    p.set_font("A", "B" if gras else "", taille)
    p.set_text_color(*couleur)
    p.set_xy(x, y)
    p.cell(60 if droite else 120, taille * 0.45, t, align="R" if droite else "L")


def lignes_hasard(n):
    mots = ["Entretien annuel", "Fourniture de papier A4", "Remplacement vanne", "Main-d'œuvre", "Déplacement", "Nettoyage des locaux",
            "Câble réseau 10 m", "Pose de cloison", "Contrôle de sécurité", "Location matériel", "Peinture blanche 10 L", "Joint silicone"]
    return [(hasard.choice(mots), hasard.randint(1, 9), round(hasard.uniform(12, 240), 2)) for _ in range(n)]


def totaux(lignes, taux):
    ht = round(sum(q * pu for _, q, pu in lignes), 2)
    tva = round(ht * taux / 100, 2)
    return ht, tva, round(ht + tva, 2)


def facture_a(soc, num, d, ech, lignes, taux=20, titre="FACTURE", libelle="Facture"):
    """Totaux en bas à droite, intitulé puis montant."""
    ht, tva, ttc = totaux(lignes, taux)
    p = pdf()
    ecrire(p, 18, 16, soc["nom"], 17, True, couleur=soc["couleur"])
    for i, t in enumerate(soc["infos"]):
        ecrire(p, 18, 26 + i * 5, t, 9)
    ecrire(p, 132, 16, titre, 20, True, True)
    ecrire(p, 132, 27, f"N° {num}", 10, False, True)
    ecrire(p, 132, 33, f"Date : {court(d)}", 10, False, True)
    if ech:
        ecrire(p, 132, 39, f"Échéance : {court(ech)}", 10, False, True)
    ecrire(p, 110, 56, "Facturé à", 9, True)
    for i, t in enumerate(CLIENT):
        ecrire(p, 110, 62 + i * 5, t, 10)
    y = 92
    for x, t in ((18, "Désignation"), (100, "Qté"), (120, "PU HT"), (158, "Total HT")):
        ecrire(p, x, y, t, 9, True)
    p.line(18, y + 6, 192, y + 6)
    for t, q, pu in lignes:
        y += 9
        ecrire(p, 18, y, t)
        ecrire(p, 100, y, str(q))
        ecrire(p, 120, y, eur(pu))
        ecrire(p, 132, y, eur(q * pu), droite=True)
    y += 16
    for t, v in (("Total HT", ht), (f"TVA {taux} %", tva), ("Total TTC", ttc)):
        ecrire(p, 125, y, t, 11, t == "Total TTC")
        ecrire(p, 132, y, eur(v), 11, t == "Total TTC", True)
        y += 7
    ecrire(p, 18, 280, soc["pied"], 7)
    return p, dict(total_ht=ht, tva=tva, total_ttc=ttc)


def facture_b(soc, num, d, ech, lignes, taux=20):
    """Bandeau de totaux en colonnes, dates en toutes lettres."""
    ht, tva, ttc = totaux(lignes, taux)
    p = pdf()
    p.set_fill_color(*soc["couleur"])
    p.rect(0, 0, 210, 30, "F")
    ecrire(p, 18, 10, soc["nom"], 18, True, couleur=(255, 255, 255))
    for i, t in enumerate(soc["infos"]):
        ecrire(p, 18, 36 + i * 5, t, 9)
    for i, t in enumerate(["Client", *CLIENT]):
        ecrire(p, 120, 36 + i * 5, t, 9, i == 0)
    ecrire(p, 18, 66, f"Facture n° {num} du {long(d)}", 14, True)
    y = 82
    for t, q, pu in lignes:
        ecrire(p, 18, y, f"{t} x {q}")
        ecrire(p, 132, y, eur(q * pu), droite=True)
        y += 8
    y += 12
    for x, t, v in ((60, "Montant HT", ht), (100, f"TVA ({taux}%)", tva), (145, "Montant TTC", ttc)):
        ecrire(p, x, y, t, 9, True)
        ecrire(p, x, y + 6, eur(v), 11)
    ecrire(p, 18, y + 26, f"À régler avant le {long(ech)} par virement.", 10)
    ecrire(p, 18, 280, soc["pied"], 7)
    return p, dict(total_ht=ht, tva=tva, total_ttc=ttc)


def lettre(soc, d, objet, corps, ref=None):
    p = pdf()
    ecrire(p, 18, 18, soc["nom"], 14, True, couleur=soc["couleur"])
    for i, t in enumerate(soc["infos"]):
        ecrire(p, 18, 26 + i * 5, t, 9)
    for i, t in enumerate(CLIENT):
        ecrire(p, 115, 50 + i * 5, t, 10)
    ecrire(p, 115, 74, f"Exempleville, le {long(d)}", 10)
    y = 90
    if ref:
        ecrire(p, 18, y, f"Réf. : {ref}", 10)
        y += 7
    ecrire(p, 18, y, f"Objet : {objet}", 10, True)
    y += 14
    p.set_font("A", size=11)
    p.set_xy(18, y)
    p.multi_cell(172, 6.5, "Madame, Monsieur,\n\n" + corps + "\n\nNous vous prions d'agréer, Madame, Monsieur, nos salutations distinguées.\n\nCamille Exemple")
    return p


def scanner(octets, angle=0.0, flou=0.0, bruit=0, qualite=70, echelle=2.0, tourner=0):
    im = pdfium.PdfDocument(octets)[0].render(scale=echelle).to_pil().convert("L")
    im = im.rotate(angle, resample=Image.BICUBIC, fillcolor=247, expand=False)
    if flou:
        im = im.filter(ImageFilter.GaussianBlur(flou))
    if bruit:
        im = Image.blend(im, Image.effect_noise(im.size, 90).convert("L"), bruit / 100)
    if tourner:
        im = im.rotate(tourner, expand=True)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=qualite)
    return b.getvalue()


def societe(nom, couleur, siren, mail, rue):
    return dict(nom=nom, couleur=couleur, infos=[rue, "00000 Villeneuve-Exemple", f"contact@{mail}"],
                pied=f"{nom} - SIRET {siren} 00010 - TVA FR00 {siren}")


S = {
    "plombier": societe("Plomberie Imaginaire SARL", (24, 78, 119), "000 000 101", "plomberie-imaginaire.example", "12 rue Inventée"),
    "papier": societe("Papeterie Fictive", (140, 45, 60), "000 000 202", "papeterie-fictive.example", "3 place du Modèle"),
    "elec": societe("Électricité Exemple SAS", (190, 120, 10), "000 000 303", "electricite-exemple.example", "45 chemin Virtuel"),
    "net": societe("Propreté Sans Nom", (30, 110, 80), "000 000 404", "proprete-sansnom.example", "7 impasse Supposée"),
    "tel": societe("Télécom Factice SA", (90, 50, 140), "000 000 505", "telecom-factice.example", "100 boulevard Simulé"),
    "assur": societe("Assurance Fictive Mutuelle", (20, 60, 110), "000 000 606", "assurance-fictive.example", "1 rue du Contrat"),
    "mairie": societe("Mairie d'Exempleville", (60, 60, 60), "000 000 707", "exempleville.example", "Place de la Mairie"),
}
MODELE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
<rsm:ExchangedDocument><ram:ID>{num}</ram:ID><ram:TypeCode>380</ram:TypeCode><ram:IssueDateTime><udt:DateTimeString format="102">{d}</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>
<rsm:SupplyChainTradeTransaction><ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>{nom}</ram:Name></ram:SellerTradeParty><ram:BuyerTradeParty><ram:Name>Société Modèle</ram:Name></ram:BuyerTradeParty></ram:ApplicableHeaderTradeAgreement>
<ram:ApplicableHeaderTradeSettlement><ram:SpecifiedTradePaymentTerms><ram:DueDateDateTime><udt:DateTimeString format="102">{e}</udt:DateTimeString></ram:DueDateDateTime></ram:SpecifiedTradePaymentTerms>
<ram:SpecifiedTradeSettlementHeaderMonetarySummation><ram:TaxBasisTotalAmount>{ht}</ram:TaxBasisTotalAmount><ram:TaxTotalAmount currencyID="EUR">{tva}</ram:TaxTotalAmount><ram:GrandTotalAmount>{ttc}</ram:GrandTotalAmount><ram:DuePayableAmount>{ttc}</ram:DuePayableAmount></ram:SpecifiedTradeSettlementHeaderMonetarySummation>
</ram:ApplicableHeaderTradeSettlement></rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>"""


def bureau(poser) -> None:
    """Fichiers de bureau : leur catégorie n'existe pas encore, Tiroir doit la créer."""
    from bureautique import docx, msg, odt, pptx, rtf, xlsx

    poser("contrat ascenseur.docx", docx([
        "# CONTRAT DE MAINTENANCE", "Entre Ascenseurs Imaginaires SAS, d'une part,", "et Société Modèle, d'autre part, il est convenu ce qui suit.", "Article 1 : le prestataire visite l'installation chaque mois.",
        [["Prestation", "Prix HT"], ["Visite mensuelle", "120,00 €"], ["Dépannage", "180,00 €"]], "Article 2 : chaque facture est payable à trente jours.", "Fait à Exempleville, le 3 février 2026",
    ], "Ascenseurs Imaginaires SAS, SIRET 000 000 111 00011"), type="contrat", date_document="2026-02-03", emetteur="Ascenseurs Imaginaires SAS")
    poser("CR équipe.odt", odt([
        "# Compte rendu de la réunion d'équipe du 12 mars 2026", "Présents : Camille, Dominique, Alix", "La facture n° 4512 du chauffagiste est contestée.", "Prochaine réunion le 9 avril 2026.",
    ]), type="compte-rendu", date_document="2026-03-12")
    poser("attestation.rtf", rtf(["ATTESTATION", "", "Je soussigné, Dominique Exemple, atteste que Alix Modèle est salariée depuis le 4 mai 2021.", "", "Exempleville, le 8 octobre 2026"]), type="attestation", date_document="2026-10-08")
    poser("suivi clients.xlsx", xlsx([["Client", "Début", "Montant"], ["Atelier Fictif", datetime(2026, 3, 2), 1250.5], ["Garage Modèle", datetime(2026, 4, 15), 980]], "Suivi"), type="tableau")
    poser("projet.pptx", pptx([["Projet d'atelier", "Calendrier et budget"], ["Budget", "Machines : 12 000 €", "Travaux : 8 500 €"]]), type="presentation")
    poser("Horaires.msg", msg("Changement d'horaires", "Garage Modèle", "contact@garage-modele.example", "Bonjour,\n\nLe garage ouvrira à 10 h dès lundi.\n", datetime(2026, 12, 5, 14, 30), ident="<horaires@garage-modele.example>"),
          type="e-mail", date_document="2026-12-05", emetteur="Garage Modèle")
    poser("consignes.txt", "Consignes de fermeture\n\nClé du local : armoire du couloir.\nBaisser le chauffage à 16 degrés.\nFermer les volets côté rue.\n".encode(), type="procedure")


def main(dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    attendu: dict[str, dict] = {}

    def poser(nom, octets, **verite):
        (dossier / nom).write_bytes(octets)
        attendu[nom] = verite

    aujourdhui = date(2026, 12, 30)
    # factures réparties sur l'année, trois présentations, PDF et scans
    fournisseurs = ["plombier", "papier", "elec", "net", "tel"]
    for i in range(14):
        k = fournisseurs[i % 5]
        d = date(2026, 1 + i * 11 // 13, 3 + i * 5 % 24)
        ech = d + timedelta(days=30)
        num = {"plombier": f"FA-2026-{100 + i:04d}", "papier": f"26{i:02d}-118", "elec": f"E2026{i:04d}", "net": f"F{2600 + i}", "tel": f"TF/{2026000 + i}"}[k]
        rendu = facture_b if k in ("elec", "tel") else facture_a
        p, v = rendu(S[k], num, d, ech, lignes_hasard(2 + i % 4), 10 if k == "plombier" else 20)
        o, verite = bytes(p.output()), dict(type="facture", date_document=d.isoformat(), emetteur=S[k]["nom"], numero=num, date_echeance=ech.isoformat(), **v)
        if i % 3 == 1:
            poser(f"scan_{i:04d}.jpg", scanner(o, angle=hasard.uniform(-1.2, 1.2), flou=0.5, bruit=4), **verite)
        else:
            poser(f"document_{i:04d}.pdf", o, **verite)

    # cas particuliers
    p, v = facture_a(S["plombier"], "FA-2026-0387", date(2026, 12, 4), date(2027, 1, 4), lignes_hasard(3), 10)
    o = bytes(p.output())
    verite = dict(type="facture", date_document="2026-12-04", emetteur=S["plombier"]["nom"], numero="FA-2026-0387", date_echeance="2027-01-04", **v)
    poser("facture-plombier.pdf", o, **verite)
    poser("facture-plombier - copie.pdf", o, doublon=True)

    p, v = facture_a(S["net"], "F2690", date(2026, 12, 8), date(2027, 1, 7), lignes_hasard(3))
    poser("scan_de_travers.jpg", scanner(bytes(p.output()), angle=3.4, flou=0.9, bruit=9, qualite=45, echelle=1.7),
          type="facture", date_document="2026-12-08", emetteur=S["net"]["nom"], numero="F2690", date_echeance="2027-01-07", **v)

    p, v = facture_b(S["elec"], "E20260099", date(2026, 12, 11), date(2027, 1, 10), lignes_hasard(2))
    poser("scan_tourne.jpg", scanner(bytes(p.output()), tourner=90),
          type="facture", date_document="2026-12-11", emetteur=S["elec"]["nom"], numero="E20260099", date_echeance="2027-01-10", **v)

    # deux taux de TVA et un acompte
    p = pdf()
    ecrire(p, 18, 16, "Établissements Imaginaire & Fils", 16, True)
    ecrire(p, 18, 24, "Chauffage - Dépannage - 00000 Villeneuve-Exemple", 9)
    ecrire(p, 18, 44, "Facture n° 26-1149", 15, True)
    ecrire(p, 18, 52, "Émise le 17 novembre 2026 - Devis accepté du 2 septembre 2026", 10)
    ecrire(p, 18, 58, "À régler avant le 17 décembre 2026", 10)
    y = 80
    for t, m in (("Remplacement chaudière", 3460), ("Main-d'œuvre", 540), ("Total HT", 4000), ("TVA 10 % sur 3 460,00", 346), ("TVA 20 % sur 540,00", 108),
                 ("Total TTC", 4454), ("Acompte versé", 1300), ("Net à payer", 3154)):
        ecrire(p, 18, y, t, 10, t.startswith(("Total", "Net")))
        ecrire(p, 132, y, eur(m), 10, False, True)
        y += 8
    poser("chaudiere.pdf", bytes(p.output()), type="facture", date_document="2026-11-17", emetteur="Établissements Imaginaire & Fils", numero="26-1149",
          date_echeance="2026-12-17", total_ht=4000.0, tva=454.0, total_ttc=4454.0, net_a_payer=3154.0)

    # micro-entreprise sans TVA
    p = pdf()
    ecrire(p, 18, 16, "Camille Exemple - Graphiste", 15, True)
    ecrire(p, 18, 24, "EI - 5 rue du Prototype, 00000 Villeneuve-Exemple", 9)
    ecrire(p, 18, 44, "FACTURE CE-2026-031", 14, True)
    ecrire(p, 18, 52, "Date d'émission : 02/12/2026", 10)
    ecrire(p, 18, 58, "Paiement à 30 jours", 10)
    ecrire(p, 18, 80, "Création d'une affiche")
    ecrire(p, 132, 80, eur(350), droite=True)
    ecrire(p, 18, 94, "Net à payer", 11, True)
    ecrire(p, 132, 94, eur(350), 11, True, True)
    ecrire(p, 18, 104, "TVA non applicable, art. 293 B du CGI", 8)
    poser("graphiste.pdf", bytes(p.output()), type="facture", date_document="2026-12-02", emetteur="Camille Exemple - Graphiste", numero="CE-2026-031",
          date_echeance="2027-01-01", total_ht=350.0, tva=0.0, total_ttc=350.0)

    # avoir
    p, v = facture_a(S["papier"], "AV-26-007", date(2026, 11, 20), None, [("Reprise ramettes abîmées", 2, 21.5)], titre="AVOIR")
    poser("retour_papier.pdf", bytes(p.output()), type="avoir", date_document="2026-11-20", emetteur=S["papier"]["nom"], numero="AV-26-007", **v)

    # devis
    for i, (k, d) in enumerate((("elec", date(2026, 12, 1)), ("plombier", date(2026, 10, 14)))):
        p, v = facture_a(S[k], f"D-2026-{61 + i}", d, None, lignes_hasard(3), titre="DEVIS")
        ecrire(p, 18, 200, f"Devis valable jusqu'au {court(d + timedelta(days=60))}. Bon pour accord :", 10)
        poser(f"proposition_{i}.pdf", bytes(p.output()), type="devis", date_document=d.isoformat(), emetteur=S[k]["nom"], numero=f"D-2026-{61 + i}", **v)

    # factur-x
    p, v = facture_a(S["tel"], "TF/2026990", date(2026, 12, 15), date(2027, 1, 15), [("Abonnement professionnel", 1, 49.9)])
    xml = MODELE_XML.format(num="TF/2026990", d="20261215", e="20270115", nom=S["tel"]["nom"], ht=v["total_ht"], tva=v["tva"], ttc=v["total_ttc"])
    p.embed_file(basename="factur-x.xml", bytes=xml.encode())
    poser("facture_electronique.pdf", bytes(p.output()), type="facture", date_document="2026-12-15", emetteur=S["tel"]["nom"], numero="TF/2026990", date_echeance="2027-01-15", **v)

    # courriers
    p = lettre(S["assur"], date(2026, 12, 9), "confirmation de résiliation - contrat n° AFM-77120",
               "Nous accusons réception de votre demande du 28 novembre 2026 et vous confirmons la résiliation de votre contrat à compter du 31 janvier 2027.\n\n"
               "Un remboursement de 142,60 € correspondant à la période non courue vous sera adressé par virement sous trente jours.")
    poser("scan_0021.jpg", scanner(bytes(p.output()), angle=-0.8, flou=0.6, bruit=5), type="courrier", date_document="2026-12-09", emetteur=S["assur"]["nom"], numero="AFM-77120")
    p = lettre(S["mairie"], date(2026, 11, 26), "travaux de voirie rue Inventée",
               "Des travaux de réfection auront lieu du 11 au 15 janvier 2027 devant votre établissement. Le stationnement sera interdit entre 8 h et 18 h.\n\n"
               "L'accès des livraisons restera possible par le chemin Virtuel.", ref="VOI-2026-412")
    poser("courrier_mairie.pdf", bytes(p.output()), type="courrier", date_document="2026-11-26", emetteur=S["mairie"]["nom"], numero="VOI-2026-412")
    p = lettre(S["papier"], date(2026, 12, 18), "relance - facture n° 2611-118 impayée",
               "Sauf erreur de notre part, notre facture n° 2611-118 d'un montant de 812,40 € TTC, échue le 30 novembre 2026, reste impayée à ce jour.\n\n"
               "Nous vous remercions de bien vouloir procéder à son règlement sous huit jours.")
    poser("scan_0022.jpg", scanner(bytes(p.output()), angle=0.6, flou=0.5, bruit=4), type="courrier", date_document="2026-12-18", emetteur=S["papier"]["nom"])

    # publicité : aucun type connu, l'utilisateur doit trancher
    im = Image.new("RGB", (900, 1200), "#fff4d6")
    t = ImageDraw.Draw(im)
    for y, txt, s in ((120, "GRANDE BRADERIE", 82), (260, "Tout à moitié prix", 56), (420, "Samedi et dimanche", 44), (900, "Magasin Imaginaire", 40)):
        t.text((70, y), txt, font=ImageFont.truetype(str(POLICES / "arialbd.ttf"), s), fill="#7a2020")
    b = io.BytesIO()
    im.save(b, "PNG")
    poser("prospectus.png", b.getvalue(), type="autre", a_verifier=True)

    # e-mail avec une facture jointe
    p, v = facture_a(S["papier"], "2612-118", date(2026, 12, 21), date(2027, 1, 20), lignes_hasard(2))
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "contact@papeterie-fictive.example", "accueil@societe-modele.example", "Votre facture"
    m.set_content("Bonjour,\n\nVeuillez trouver notre facture ci-jointe.\n")
    m.add_attachment(bytes(p.output()), maintype="application", subtype="pdf", filename="Facture 2612-118.pdf")
    (dossier / "Votre facture.eml").write_bytes(bytes(m))
    attendu["Facture 2612-118.pdf"] = dict(type="facture", date_document="2026-12-21", emetteur=S["papier"]["nom"], numero="2612-118", date_echeance="2027-01-20", **v)

    bureau(poser)
    (dossier / "attendu.json").write_text(json.dumps(attendu, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(attendu)} documents fictifs dans {dossier} (référence : {aujourdhui:%d/%m/%Y})")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "exemples")
