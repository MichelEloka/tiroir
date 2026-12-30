"""Mesure les catégories choisies par Tiroir sur des documents de bureau fictifs, avec ou sans IA.

Usage : python scripts/evaluer_categories.py [modele.gguf] [--coeurs 4] [--carte dossier]
Les premiers documents ont un titre que les règles connaissent ; les suivants n'en ont pas : l'IA doit trouver le genre seule.
"""

import json
import re
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE), str(RACINE / "scripts")]

CLAIRS = [  # (texte, catégorie attendue)
    ("CONTRAT DE MAINTENANCE\n\nEntre les soussignés :\nSociété Modèle, d'une part,\nAscenseurs Imaginaires SAS, d'autre part,\nil a été convenu ce qui suit.\n\nArticle 1 : le prestataire visite l'installation chaque mois. "
     "Chaque facture est payable à trente jours.\nArticle 2 : le contrat dure trois ans.\n\nFait à Ville, le 3 février 2026", "contrat"),
    ("Compte rendu de la réunion d'équipe du 12 mars 2026\n\nPrésents : Camille, Dominique, Alix\n\nPoints abordés\n- La facture n° 4512 du chauffagiste est contestée.\n- Les congés d'été sont à poser avant le 15 avril.\n\nProchaine réunion le 9 avril.", "compte-rendu"),
    ("Bulletin de paie\n\nPériode : novembre 2026\nSalarié : Alix Modèle\nEmploi : assistante\n\nSalaire de base\t2 150,00\nCotisations salariales\t473,00\nNet à payer avant impôt\t1 677,00", "bulletin-de-paie"),
    ("ATTESTATION\n\nJe soussigné, Dominique Exemple, gérant de Société Modèle, atteste que Alix Modèle est salariée de l'entreprise depuis le 4 mai 2021.\n\nFait pour servir et valoir ce que de droit.\nVille, le 8 octobre 2026", "attestation"),
    ("Relevé de compte n° 11\n\nBanque de Papier\nCompte courant de Société Modèle\nAncien solde au 31/10/2026\t12 450,20\nVirement reçu\t3 000,00\nPrélèvement énergie\t-412,80\nNouveau solde au 30/11/2026\t15 037,40", "releve-de-compte"),
    ("Société Modèle\nService achats\n\nBON DE COMMANDE N° 2026-118\n\nDate : 14/09/2026\nFournisseur : Papeterie Fictive\n\nRamettes A4\t20\t4,10 €\t82,00 €\nTotal HT\t82,00 €", "bon-de-commande"),
    ("Jugement du 14 mai 2026\n\nTribunal fictif de Ville. Attendu que la société Transports Sans Route n'a pas livré la marchandise dans le délai prévu ; que le retard est établi ; par ces motifs, le tribunal condamne la société au paiement des dépens.", "jugement"),
    ("Madame, Monsieur,\n\nNous vous informons que le contrat n° 8841 arrive à échéance le 31 janvier 2027. Sans réponse de votre part, il sera reconduit.\n\nNous vous prions d'agréer, Madame, Monsieur, nos salutations distinguées.\n\nAssurances de l'Exemple", "courrier"),
]
FLOUS = [  # (texte, réponses acceptables) : aucun titre connu
    ("Menu de la semaine 12\n\nLundi : velouté de courge, poulet rôti, compote\nMardi : salade de lentilles, poisson en papillote, yaourt\nMercredi : quiche aux légumes, salade verte, fruit", r"menu"),
    ("Tarte aux pommes pour huit personnes\n\nIngrédients : 6 pommes, 1 pâte brisée, 80 g de sucre, 2 œufs, 20 cl de crème\n\nPréchauffer le four à 180 degrés. Étaler la pâte, disposer les pommes en quartiers, verser l'appareil et cuire quarante minutes.", r"recette"),
    ("Assistant administratif H/F, temps plein\n\nNous recherchons une personne organisée pour rejoindre notre équipe de dix salariés.\nMissions : accueil téléphonique, suivi des dossiers, classement.\nProfil : deux ans d'expérience.\nSalaire : 24 000 à 27 000 euros par an.\nPour postuler, envoyez votre candidature avant le 20 janvier.", r"offre|annonce|recrutement|emploi|poste"),
    ("Pour diffusion immédiate\n\nSociété Modèle ouvre un nouvel atelier à Ville\n\nVille, le 2 juin 2026. L'entreprise annonce l'ouverture d'un atelier de 400 m² et la création de douze emplois. « C'est une étape importante », déclare sa gérante.\n\nContact presse : Camille Exemple", r"communique|presse|annonce"),
    ("Chantier rue des Tilleuls, visite du 18 novembre\n\nÉtat des lieux d'entrée du local commercial\nMurs : bon état, une fissure près de la porte.\nSol : carrelage usé, deux carreaux cassés.\nCompteur électrique : 045 112 kWh\nLe locataire et le bailleur reconnaissent l'exactitude de ce constat.", r"etat des lieux|constat|inspection|visite"),
    ("Satisfaction des clients, automne 2026\n\nÊtes-vous satisfait de nos délais ? Oui 62 %, Non 38 %\nRecommanderiez-vous notre société ? Oui 81 %\n\nNombre de réponses : 214\nPrincipal reproche : l'attente au téléphone.", r"enquete|sondage|questionnaire|satisfaction|etude"),
    ("Clé du local : armoire du couloir\nAlarme : prévenir le gardien avant 20 h\nSerrurier : Serrures Imaginaires\nChauffage : baisser à 16 degrés en partant\nÉteindre la machine à café\nFermer les volets côté rue", r"procedure|consigne|memo|liste|note|instruction|check"),
    ("Aux termes d'une délibération du 6 avril 2026, l'associé unique décide d'approuver les comptes de l'exercice clos le 31 décembre 2025, d'affecter le bénéfice de 18 400 euros aux réserves et de renouveler le mandat de la gérante.", r"compte rendu|decision|deliberation|resolution|assemblee|contrat|acte"),
    ("Livret d'accueil du salarié\n\nBienvenue dans l'entreprise. Vous trouverez ici les horaires, les règles de sécurité, les contacts utiles et la marche à suivre en cas d'absence.\nHoraires : 8 h 30 à 17 h, pause d'une heure.", r"livret|guide|emploi|manuel"),
    ("Quatuor de l'Exemple\n\nPremière partie : sonate en ré, vingt minutes. Entracte. Seconde partie : trois danses anciennes.\nPlaces numérotées. Ouverture des portes à 19 h 30. Les téléphones doivent rester éteints.", r"programme|concert|spectacle"),
]


def main() -> int:
    from evaluer_ia import Banc

    from tiroir import textes
    from tiroir.regles import cle
    from tiroir.traitement import Tiroir

    args = sys.argv[1:]
    option = lambda n, d="": args[args.index(n) + 1] if n in args else d  # noqa: E731
    modele = next((a for a in args if a.endswith(".gguf")), "")
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    banc = Banc(Path(modele), int(option("--coeurs", "4")), option("--carte")) if modele else None
    t = banc.t if banc else Tiroir(Path(tmp.name) / "donnees")
    entree = Path(tmp.name) / "sources"
    entree.mkdir()
    t.base.regler(pret=True, entree=str(entree), sortie=str(Path(tmp.name) / "sortie"), mes_noms=["Société Modèle"], **({} if banc else {"ia": {"connectee": False}}))
    justes, duree = [0, 0], 0.0
    for lot, docs in enumerate((CLAIRS, FLOUS)):
        for n, (texte, attendu) in enumerate(docs):
            f = entree / f"doc_{lot}{n}.txt"
            f.write_text(texte, "utf-8")
            [i] = t.recevoir(f, "depot")
            debut = time.perf_counter()
            while t._un_document():
                pass
            duree = max(duree, time.perf_counter() - debut)
            d = t.base.document(i)
            nom = t.base.categories.toutes().get(d["type"], {"nom": "?"})["nom"]
            ok = d["type"] == attendu if not lot else bool(re.search(attendu, cle(nom))) and d["statut"] == "classe"
            justes[lot] += ok
            print(f"{'  ' if ok else '✗ '}{nom:24} ia={d['avec_ia']} {d['statut']:9} {Path(d['sortie'] or '-').name}  {json.loads(d['doutes']) or ''}")
    print(f"\n{Path(modele).name or 'sans IA'} : titres connus {justes[0]}/{len(CLAIRS)}, sans titre connu {justes[1]}/{len(FLOUS)}, {duree:.1f} s au plus par document")
    if banc:
        banc.fermer()
    else:
        t.arreter()
        t.base.fermer()
    tmp.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
