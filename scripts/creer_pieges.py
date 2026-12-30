"""Documents fictifs aux présentations inhabituelles, écrits sans regarder les règles.

Ils servent à mesurer honnêtement ce qui se passe hors des cas simples.
Usage : python scripts/creer_pieges.py [dossier]
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from creer_exemples import ecrire, pdf, scanner  # noqa: E402


def page(textes):
    """textes : (x, y, texte, taille, gras)"""
    p = pdf()
    for x, y, t, taille, gras in textes:
        ecrire(p, x, y, t, taille, gras)
    return bytes(p.output())


def main(dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    v = {}

    def poser(nom, octets, **verite):
        (dossier / nom).write_bytes(octets)
        v[nom] = verite

    # tableau d'en-tête : intitulés au-dessus des valeurs
    poser("p01.pdf", page([
        (18, 14, "Bois & Copeaux", 20, True), (18, 24, "Menuiserie générale", 9, False), (18, 29, "Tél. 00 00 00 00 00", 9, False),
        (18, 48, "N° de facture", 8, True), (70, 48, "Date de facture", 8, True), (120, 48, "Date d'échéance", 8, True),
        (18, 54, "BC-8841", 11, False), (70, 54, "14/11/2026", 11, False), (120, 54, "14/12/2026", 11, False),
        (18, 80, "Porte intérieure chêne", 10, False), (150, 80, "1 240,00 €", 10, False),
        (100, 110, "Sous-total HT", 10, False), (150, 110, "1 240,00 €", 10, False), (100, 117, "TVA (20,00 %)", 10, False), (150, 117, "248,00 €", 10, False),
        (100, 126, "TOTAL À PAYER", 12, True), (150, 126, "1 488,00 €", 12, True), (18, 270, "Bois & Copeaux SARL au capital de 1 000 € - RCS Exempleville 000 000 811", 7, False)]),
        type="facture", date_document="2026-11-14", emetteur="Bois & Copeaux", numero="BC-8841", date_echeance="2026-12-14", total_ht=1240.0, tva=248.0, total_ttc=1488.0)

    # facture d'énergie : beaucoup de montants, ancien solde, prélèvement
    poser("p02.pdf", page([
        (18, 16, "Énergie Hypothétique", 18, True), (18, 26, "Service clients : 0 000 000 000", 9, False), (110, 40, "SOCIETE MODELE", 10, False), (110, 45, "8 avenue Factice", 10, False), (110, 50, "00000 EXEMPLEVILLE", 10, False),
        (18, 66, "Votre facture d'électricité du 06/12/2026", 14, True), (18, 74, "Facture n° 40 118 552 903", 10, False), (18, 80, "Référence client : 6 001 234 567", 10, False),
        (18, 96, "Abonnement du 01/12/2026 au 31/01/2027", 10, False), (150, 96, "38,40 €", 10, False), (18, 103, "Consommation du 01/10/2026 au 30/11/2026", 10, False), (150, 103, "201,60 €", 10, False),
        (18, 120, "Total hors TVA", 10, False), (150, 120, "240,00 €", 10, False), (18, 127, "TVA à 20 %", 10, False), (150, 127, "48,00 €", 10, False),
        (18, 136, "Montant total TTC", 12, True), (150, 136, "288,00 €", 12, True), (18, 150, "Montant prélevé le 21/12/2026 sur votre compte", 10, False)]),
        type="facture", date_document="2026-12-06", emetteur="Énergie Hypothétique", numero="40 118 552 903", total_ht=240.0, tva=48.0, total_ttc=288.0)

    # note d'honoraires, sans le mot « facture » en titre
    poser("p03.pdf", page([
        (18, 16, "Cabinet Conjecture", 16, True), (18, 24, "Conseil juridique", 10, False), (120, 40, "Exempleville, le 3 décembre 2026", 10, False),
        (18, 60, "NOTE D'HONORAIRES N° 2026/114", 14, True), (18, 78, "Rédaction de statuts", 10, False), (150, 78, "900,00", 10, False),
        (100, 100, "Honoraires HT", 10, False), (150, 100, "900,00", 10, False), (100, 107, "TVA 20 %", 10, False), (150, 107, "180,00", 10, False),
        (100, 114, "Total TTC en euros", 10, True), (150, 114, "1 080,00", 10, True), (18, 130, "Payable à réception.", 10, False)]),
        type="facture", date_document="2026-12-03", emetteur="Cabinet Conjecture", numero="2026/114", total_ht=900.0, tva=180.0, total_ttc=1080.0)

    # lettre d'une banque, date en haut à droite, sans objet
    poser("p04.jpg", scanner(page([
        (18, 16, "BANQUE DE L'EXEMPLE", 15, True), (18, 24, "Agence d'Exempleville", 9, False), (120, 24, "Le 12/12/2026", 10, False), (110, 48, "Société Modèle", 10, False), (110, 53, "8 avenue Factice", 10, False),
        (18, 90, "Cher client,", 11, False), (18, 102, "Nous vous informons que les tarifs de votre convention de compte évoluent", 11, False), (18, 109, "à compter du 1er mars 2027. La cotisation annuelle passe à 96,00 €.", 11, False),
        (18, 121, "Vous disposez de deux mois pour refuser cette évolution.", 11, False), (18, 140, "Veuillez agréer, cher client, nos salutations les meilleures.", 11, False)]), angle=1.4, flou=0.6, bruit=6),
        type="courrier", date_document="2026-12-12", emetteur="BANQUE DE L'EXEMPLE")

    # devis intitulé « offre de prix », montants avec espaces et sans centimes
    poser("p05.pdf", page([
        (18, 16, "Toitures Supposées", 17, True), (18, 25, "9 route du Brouillon - 00000 Villeneuve-Exemple", 9, False), (18, 46, "OFFRE DE PRIX", 15, True), (18, 54, "Réf. OP-552", 10, False), (18, 60, "Établie le 9 novembre 2026", 10, False),
        (18, 66, "Chantier : réfection toiture nord", 10, False), (18, 90, "Dépose et repose tuiles", 10, False), (150, 90, "12 500 €", 10, False),
        (100, 110, "TOTAL H.T.", 10, False), (150, 110, "12 500 €", 10, False), (100, 117, "T.V.A. 10 %", 10, False), (150, 117, "1 250 €", 10, False), (100, 124, "TOTAL T.T.C.", 11, True), (150, 124, "13 750 €", 11, True),
        (18, 150, "Offre valable 3 mois. Date et signature précédées de « bon pour accord »", 9, False)]),
        type="devis", date_document="2026-11-09", emetteur="Toitures Supposées", numero="OP-552", total_ht=12500.0, tva=1250.0, total_ttc=13750.0)

    # le destinataire est écrit plus gros que l'expéditeur, et à gauche
    poser("p06.pdf", page([
        (18, 40, "SOCIÉTÉ MODÈLE", 15, True), (18, 48, "8 avenue Factice", 10, False), (18, 53, "00000 Exempleville", 10, False), (130, 16, "Nuage Bureau SAS", 11, True), (130, 22, "SIREN 000 000 922", 8, False),
        (18, 74, "Facture", 18, True), (18, 84, "Numéro : NB-2026-12-0071", 10, False), (18, 90, "Émise : 01-12-2026", 10, False), (18, 96, "Échéance : 31-12-2026", 10, False),
        (18, 116, "Licence x 5", 10, False), (150, 116, "60,00 €", 10, False), (100, 136, "HT", 10, False), (150, 136, "60,00 €", 10, False), (100, 143, "TVA 20%", 10, False), (150, 143, "12,00 €", 10, False), (100, 150, "TTC", 10, True), (150, 150, "72,00 €", 10, True)]),
        type="facture", date_document="2026-12-01", emetteur="Nuage Bureau SAS", numero="NB-2026-12-0071", date_echeance="2026-12-31", total_ht=60.0, tva=12.0, total_ttc=72.0)

    # ticket scanné, étroit
    poser("p07.jpg", scanner(page([
        (60, 20, "GARAGE DU PROTOTYPE", 14, True), (60, 28, "2 rue Inventée", 9, False), (60, 40, "FACTURE 005512", 12, True), (60, 47, "Date 28.11.2026  10:42", 10, False),
        (60, 60, "Vidange", 10, False), (110, 60, "75,00", 10, False), (60, 67, "Filtre", 10, False), (110, 67, "15,00", 10, False), (60, 80, "Total HT", 10, False), (110, 80, "90,00", 10, False), (60, 87, "TVA 20,00%", 10, False), (110, 87, "18,00", 10, False),
        (60, 94, "TOTAL TTC", 12, True), (110, 94, "108,00", 12, True), (60, 106, "Réglé par carte bancaire", 9, False)]), angle=-2.1, flou=0.8, bruit=8, qualite=50),
        type="facture", date_document="2026-11-28", emetteur="GARAGE DU PROTOTYPE", numero="005512", total_ht=90.0, tva=18.0, total_ttc=108.0)

    # bon de livraison : ni facture ni devis
    poser("p08.pdf", page([
        (18, 16, "Matériaux Virtuels", 16, True), (18, 40, "BON DE LIVRAISON N° BL-3321", 14, True), (18, 48, "Date : 07/12/2026", 10, False), (18, 70, "Sacs de ciment", 10, False), (150, 70, "12", 10, False), (18, 100, "Reçu en bon état. Signature :", 10, False)]),
        type="autre", a_verifier=True)

    # convocation administrative
    poser("p09.pdf", page([
        (18, 16, "SERVICE DES IMPÔTS IMAGINAIRES", 13, True), (18, 23, "Centre d'Exempleville", 9, False), (120, 40, "Société Modèle", 10, False), (120, 60, "À Exempleville, le 4 décembre 2026", 10, False),
        (18, 72, "N/Réf : CFE-2026-88120", 10, False), (18, 79, "Objet : demande de renseignements", 10, False), (18, 95, "Madame, Monsieur,", 11, False), (18, 107, "Merci de nous transmettre avant le 5 janvier 2027 la surface de votre local.", 11, False),
        (18, 121, "Je vous prie d'agréer, Madame, Monsieur, l'expression de ma considération distinguée.", 11, False)]),
        type="courrier", date_document="2026-12-04", emetteur="SERVICE DES IMPÔTS IMAGINAIRES", numero="CFE-2026-88120")

    # facture dont le total est faux : elle doit être signalée
    poser("p10.pdf", page([
        (18, 16, "Traiteur Chimère SARL", 16, True), (18, 44, "Facture n° 771", 14, True), (18, 52, "Date : 05/12/2026", 10, False), (100, 100, "Total HT", 10, False), (150, 100, "500,00 €", 10, False), (100, 107, "TVA 10 %", 10, False), (150, 107, "50,00 €", 10, False),
        (100, 114, "Total TTC", 10, True), (150, 114, "560,00 €", 10, True)]),
        type="facture", a_verifier=True)

    (dossier / "attendu.json").write_text(json.dumps(v, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(v)} documents dans {dossier}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "exemples" / "pieges")
