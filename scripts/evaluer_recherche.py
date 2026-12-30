"""Mesure la recherche de l'assistant : questions posées avec d'autres mots que ceux des documents (tous fictifs).

Usage : python scripts/evaluer_recherche.py [-v]
"""

import json
import sys
import tempfile
import textwrap
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE)]

LETTRES = {
    "bail": ("Régie Imaginaire", """Objet : votre bail commercial, 12 rue Inventée
Le présent bail est consenti pour neuf années entières. Le preneur peut y mettre fin à l'issue de chaque période triennale, par lettre recommandée, avec un préavis de six mois.
Le loyer annuel de 14 400 euros est révisé chaque année selon l'indice des loyers commerciaux.
Un dépôt de garantie égal à trois mois de loyer a été versé. Il sera restitué dans les deux mois qui suivent la remise des clés, déduction faite des réparations locatives."""),
    "assurance": ("Assurances Chimère", """Objet : contrat multirisque professionnelle n° CH-88120
En cas de dégât des eaux, une franchise de 450 euros est retenue sur l'indemnité. Le vol n'est garanti que si une effraction est constatée.
Tout sinistre doit être déclaré dans les cinq jours ouvrés, par courrier ou auprès de votre conseiller.
La cotisation annuelle est prélevée le 5 janvier."""),
    "mutuelle": ("Mutuelle Mirage", """Objet : vos garanties santé pour l'année 2027
Les verres correcteurs et la monture sont remboursés à hauteur de 320 euros tous les deux ans. Les soins dentaires sont pris en charge à 200 % du tarif de base.
Votre carte de tiers payant est jointe à ce courrier. Présentez-la chez votre pharmacien."""),
    "copieur": ("Bureautique Factice", """Objet : contrat d'entretien de votre copieur multifonction
Nos techniciens interviennent sous huit heures ouvrées après votre appel. Les pièces et le toner sont compris, le papier ne l'est pas.
Le contrat est conclu pour trois ans. Il se renouvelle par tacite reconduction, sauf dénonciation trois mois avant son terme."""),
    "banque": ("Banque de Papier", """Objet : évolution de votre carte professionnelle
À compter du 1er février 2027, le plafond des espèces passe à 1 500 euros par semaine et celui des achats à 8 000 euros par mois.
Votre autorisation de découvert reste fixée à 5 000 euros. Au-delà, des agios s'appliquent au taux de 9,5 %."""),
    "cotisations": ("Caisse Fictive des Indépendants", """Objet : votre échéancier de cotisations
Vos cotisations du premier trimestre s'élèvent à 2 318 euros. Elles sont exigibles le 5 février.
Tout versement effectué après cette date entraîne une majoration de 5 %, à laquelle s'ajoutent 0,2 % par mois."""),
    "energie": ("Énergie Virtuelle", """Objet : modification du prix de votre contrat
L'augmentation des coûts d'acheminement nous conduit à relever le prix du kilowattheure de 0,18 à 0,21 euro au 1er mars 2027.
Un agent passera relever votre compteur le 22 janvier au matin. Vous pouvez aussi transmettre l'index par téléphone."""),
    "telecom": ("Réseau Fantôme", """Objet : intervention sur votre ligne
Votre accès à la fibre sera interrompu le mardi 19 janvier, de 9 h à 12 h, pour le remplacement d'un équipement de quartier.
Votre téléphone mobile continuera de fonctionner. Il ne sera pas nécessaire de redémarrer votre box."""),
    "relance": ("Transports Sans Route", """Objet : mise en demeure
Malgré nos deux rappels, notre facture TR-771 de 1 960 euros demeure impayée.
Sans règlement de votre part sous huit jours, nous transmettrons le dossier à notre avocat, qui saisira le tribunal de commerce."""),
    "candidature": ("Alix Modèle", """Objet : poste de comptable
Diplômée d'un BTS et forte de six ans d'expérience en cabinet, je maîtrise la saisie, le lettrage et les déclarations de TVA.
Disponible dès le mois de mars, je serais heureuse de vous rencontrer pour vous présenter mon parcours."""),
    "reclamation": ("Camille Supposé", """Objet : commande n° 5512
Les six assiettes reçues samedi sont arrivées brisées, le carton était enfoncé sur un côté. J'en ai gardé des photographies.
Je suis très déçue et vous demande un échange ou un remboursement dans les meilleurs délais."""),
    "cafe": ("Expresso Imaginaire", """Objet : votre machine à expresso, modèle EX-20
Votre appareil est garanti vingt-quatre mois à partir de la date d'achat, pièces et main-d'œuvre. Le détartrage et les joints ne sont pas couverts.
Conservez votre ticket de caisse, il vous sera demandé en cas de réparation."""),
    "incendie": ("Prévention Exemple", """Objet : convocation à une session de formation
Deux de vos collaborateurs sont inscrits à la session « première intervention sur un départ de feu », le jeudi 4 février à 14 h, salle des fêtes d'Exempleville.
Ils manipuleront de vrais extincteurs. Prévoir des chaussures fermées."""),
    "medecine": ("Santé au Travail Fictive", """Objet : visite périodique
Dominique Essai, magasinier, est attendu le 27 janvier à 10 h 30 pour son examen médical d'aptitude. Cette visite est obligatoire.
Merci de nous signaler tout empêchement quarante-huit heures à l'avance."""),
    "copropriete": ("Syndic Illusion", """Objet : convocation à l'assemblée générale des copropriétaires
L'assemblée se tiendra le 11 mars à 18 h dans le hall de l'immeuble. À l'ordre du jour : le ravalement de la façade, confié à l'entreprise Crépi Rêvé pour 48 000 euros, et le changement des boîtes aux lettres.
Vous pouvez donner pouvoir à un voisin si vous êtes absent."""),
    "extincteurs": ("Contrôle Factice", """Objet : rapport de vérification annuelle
Sept appareils sur huit sont conformes. L'extincteur à poudre du local d'archives, fabriqué en 2014, est périmé et doit être changé.
L'éclairage de secours de la réserve ne s'allume plus."""),
    "voiture": ("Auto Mirage Location", """Objet : conditions de location du véhicule utilitaire
Le forfait comprend 1 500 kilomètres par mois. Chaque kilomètre supplémentaire est facturé 0,12 euro.
Le véhicule doit être rendu propre et avec le plein de carburant, faute de quoi des frais de 60 euros sont retenus."""),
}
QUESTIONS = [
    ("Combien de temps à l'avance dois-je prévenir pour quitter les locaux ?", "bail"), ("Quelle somme me rendra-t-on quand je partirai ?", "bail"),
    ("Que reste-t-il à ma charge si une canalisation fuit ?", "assurance"), ("Sous combien de temps faut-il signaler un accident ?", "assurance"),
    ("Est-ce que mes lunettes sont prises en charge ?", "mutuelle"), ("Le réparateur vient au bout de combien de temps si l'imprimante est en panne ?", "copieur"),
    ("Comment résilier l'abonnement de la photocopieuse ?", "copieur"), ("Jusqu'à combien puis-je retirer au distributeur ?", "banque"),
    ("Quelle pénalité si je règle mes charges sociales trop tard ?", "cotisations"), ("Pourquoi l'électricité va-t-elle coûter plus cher ?", "energie"),
    ("Quand serons-nous privés d'internet ?", "telecom"), ("Qui menace de nous poursuivre en justice ?", "relance"), ("Qui cherche un emploi ?", "candidature"),
    ("Quel client est mécontent ?", "reclamation"), ("La cafetière est-elle encore couverte si elle casse ?", "cafe"),
    ("Quand mes employés apprennent-ils à réagir face aux flammes ?", "incendie"), ("Quel salarié doit voir un docteur ?", "medecine"),
    ("Quand a lieu la réunion des propriétaires ?", "copropriete"), ("Combien coûtera la rénovation des murs extérieurs ?", "copropriete"),
    ("Quel matériel de sécurité faut-il remplacer ?", "extincteurs"), ("Que se passe-t-il si je roule trop avec la camionnette ?", "voiture"),
    ("Faut-il laver l'utilitaire avant de le ramener ?", "voiture"), ("Quand la rue sera-t-elle en chantier ?", "courrier_mairie.pdf"),
    ("Qui a changé notre système de chauffage ?", "chaudiere.pdf"), ("Quel juriste a écrit les règles de la société ?", "p03.pdf"),
]
ORDINAIRES = [
    ("Quel est le préavis du bail ?", "bail"), ("Quel est le montant du loyer annuel ?", "bail"), ("Quelle est la franchise en cas de dégât des eaux ?", "assurance"),
    ("Quand est prélevée la cotisation annuelle d'assurance ?", "assurance"), ("Quel est le remboursement des soins dentaires ?", "mutuelle"), ("Le toner est-il compris dans le contrat du copieur ?", "copieur"),
    ("Quel est mon découvert autorisé ?", "banque"), ("Quelle est la date limite des cotisations du premier trimestre ?", "cotisations"), ("Quel est le nouveau prix du kilowattheure ?", "energie"),
    ("Quand la fibre est-elle interrompue ?", "telecom"), ("Quelle facture est impayée chez Transports Sans Route ?", "relance"), ("Qui postule comme comptable ?", "candidature"),
    ("Que s'est-il passé avec la commande 5512 ?", "reclamation"), ("Combien de temps dure la garantie de la machine à expresso ?", "cafe"), ("Où a lieu la formation incendie ?", "incendie"),
    ("Quand est la visite médicale de Dominique Essai ?", "medecine"), ("Quand se tient l'assemblée générale des copropriétaires ?", "copropriete"), ("Quel extincteur est périmé ?", "extincteurs"),
    ("Combien de kilomètres par mois sont compris dans la location ?", "voiture"),
]
# Écrites en même temps que les autres, jamais utilisées pour régler la recherche.
CONTROLE = [
    ("De combien le propriétaire peut-il augmenter ce que je paie ?", "bail"), ("Suis-je couvert en cas de cambriolage ?", "assurance"), ("Que dois-je montrer à la pharmacie ?", "mutuelle"),
    ("Dois-je acheter moi-même les feuilles ?", "copieur"), ("Que se passe-t-il si mon compte est à découvert ?", "banque"), ("Combien dois-je à l'organisme social en début d'année ?", "cotisations"),
    ("Quand vient-on lire le compteur ?", "energie"), ("Mon portable marchera-t-il pendant la coupure ?", "telecom"), ("Combien doit-on encore au transporteur ?", "relance"),
    ("Qui sait faire une déclaration de TVA ?", "candidature"), ("Qui a reçu de la vaisselle cassée ?", "reclamation"), ("Le calcaire est-il pris en charge sur la machine ?", "cafe"),
    ("Quelles chaussures mettre pour l'exercice ?", "incendie"), ("Que faire si le magasinier ne peut pas venir au rendez-vous ?", "medecine"), ("Puis-je me faire représenter au vote ?", "copropriete"),
    ("Quelle lampe est en panne ?", "extincteurs"), ("Combien coûte un kilomètre en trop ?", "voiture"),
]
SANS_REPONSE = ["Où est mon parapluie ?", "Quelle est la capitale de l'Australie ?", "Quel est le numéro de passeport de Paul ?", "Quelle est la recette des crêpes ?",
                "Le chien est-il vacciné ?", "À quelle heure part le train pour Lyon ?", "Qui a gagné le match hier ?", "Comment tailler les rosiers ?"]


def segments(nom: str, texte: str) -> list[dict]:
    lignes, y = [nom, "Exempleville, le 14 décembre 2026", "", "Société Modèle"], 0.05
    for p in texte.split("\n"):
        lignes += ["", *textwrap.wrap(p, 95)]
    res = []
    for t in lignes + ["", "Nous vous prions d'agréer, Madame, Monsieur, nos salutations distinguées."]:
        if t:
            res.append({"p": 0, "x": 0.1, "y": y, "w": 0.8, "h": 0.014, "t": t, "s": 1.0})
        y += 0.02
    return res


def documents() -> dict[str, list[dict]]:
    from tiroir.ouvrier import traiter

    d = {n: segments(*x) for n, x in LETTRES.items()}
    tmp = tempfile.mkdtemp()
    for f in sorted([*(RACINE / "exemples").glob("*.pdf"), *(RACINE / "exemples/pieges").glob("*.pdf")]):
        d[f.name] = traiter({"chemin": str(f), "apercu": f"{tmp}/{f.stem}", "coeurs": 2})["segments"]
    return d


def main() -> None:
    from tiroir import nommage, regles, systeme
    from tiroir.base import DEFAUTS, Base
    from tiroir.lecture import Lecteur
    from tiroir.passages import Passages

    docs, lecteur = documents(), Lecteur()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = Base(Path(tmp) / "essai.db")
        p = Passages(base, lecteur.demander, lambda: 4, systeme.racine() / "vecteurs")
        noms = {}
        for n, (nom, s) in enumerate(docs.items(), 1):  # nom d'origine neutre : il ne doit pas donner la réponse ; nouveau nom comme dans l'application
            lus = {c: v.valeur for c, v in regles.extraire(s).items() if c in ("type", "emetteur", "numero", "objet", "date_document")}
            lus["sortie"] = nommage.nom_fichier(lus, DEFAUTS["modele"], ".pdf", f"scan_{n:04d}.pdf")
            i = base.ajouter(empreinte=nom, origine=f"scan_{n:04d}.pdf", chemin=nom, source="essai", statut="classe", segments=json.dumps(s), texte=regles.en_texte(s), **lus)
            base.indexer(i)
            noms[i] = nom
        debut = time.perf_counter()
        while p.avancer():
            pass
        n = p.etat()
        print(f"{len(docs)} documents, {n['passages']} passages appris en {time.perf_counter() - debut:.1f} s, mémoire du processus : {lecteur.memoire() / 1e6:.0f} Mo")
        for sens in (True, False):
            p.panne = not sens
            print("\nMots et sens" if sens else "\nMots seuls (sans le modèle)")
            for titre, jeu in (("ordinaires", ORDINAIRES), ("reformulées", QUESTIONS), ("contrôle", CONTROLE)):
                rangs, douteuses, perdues = [], 0, 0
                for q, attendu in jeu:
                    lus = p.chercher(q, mini=-1)
                    tout = list(dict.fromkeys(noms[x["document"]] for x in lus))
                    rangs.append(tout.index(attendu) + 1 if attendu in tout[:5] else 0)
                    if rangs[-1]:
                        douteuses += not lus[0]["sur"]
                        perdues += attendu not in [noms[x["document"]] for x in p.chercher(q)]
                    if "-v" in sys.argv and rangs[-1] != 1:
                        print(f"   rang {rangs[-1] or '-'} : {q} (attendu : {attendu}, trouvé : {tout[0] if tout else 'rien'})")
                print(f"  {titre:12} bon document en premier : {rangs.count(1):2}/{len(jeu)}, dans les 3 premiers : {sum(0 < r <= 3 for r in rangs):2}, dans les 5 premiers : {sum(r > 0 for r in rangs):2}"
                      f" (montrés avec réserve : {douteuses}, écartés : {perdues})")
            res = [p.chercher(q) for q in SANS_REPONSE]
            print(f"  sans réponse  « rien trouvé » : {sum(not r for r in res)}/{len(res)}, montrés avec réserve : {sum(bool(r) and not r[0]['sur'] for r in res)}, montrés à tort : {sum(bool(r) and r[0]['sur'] for r in res)}")
        p.panne = False
        debut = time.perf_counter()
        for q, _ in ORDINAIRES:
            p.chercher(q)
        print(f"\nUne recherche : {(time.perf_counter() - debut) / len(ORDINAIRES) * 1000:.0f} ms.")
        lecteur.arreter()
        base.fermer()


if __name__ == "__main__":
    main()
