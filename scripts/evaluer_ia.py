"""Compare des modèles d'IA sur le vrai travail de Tiroir : répondre à partir des documents, avouer qu'on ne sait pas, lire des champs.

Usage : python scripts/evaluer_ia.py qualite modele.gguf [--coeurs 4] [--sortie resultats.json] [--carte dossier]
        python scripts/evaluer_ia.py vitesse modele.gguf [--coeurs 4] [--processeurs 16,17,18,19]   (à défaut, les cœurs les plus lents de ce PC)
« --carte dossier » : utilise la carte graphique avec le moteur de ce dossier, pour juger la qualité plus vite.
Les questions, les passages trouvés et les consignes sont ceux que l'application envoie réellement.
"""

import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE), str(RACINE / "scripts")]
os.environ["OLLAMA_HOST"] = "127.0.0.1:9"

NOTES = ["le code du copieur est 4521", "Mme Exemple a la clé de la réserve", "le plombier passe jeudi à 9 h", "la relance de Transports Sans Route a été payée le 28 décembre"]
REPONSES = [  # question, ce que la réponse doit contenir
    ("Combien de temps à l'avance dois-je prévenir pour quitter les locaux ?", r"six mois|6 mois"), ("Quelle somme me rendra-t-on quand je partirai ?", r"trois mois|3 mois|3 ?600"),
    ("Que reste-t-il à ma charge si une canalisation fuit ?", r"450"), ("Sous combien de temps faut-il signaler un accident ?", r"cinq jours|5 jours"),
    ("Est-ce que mes lunettes sont prises en charge ?", r"320"), ("Le réparateur vient au bout de combien de temps si l'imprimante est en panne ?", r"huit heures|8 ?h"),
    ("Jusqu'à combien puis-je retirer au distributeur ?", r"1 ?500"), ("Quelle pénalité si je règle mes charges sociales trop tard ?", r"5 ?%"),
    ("Quand serons-nous privés d'internet ?", r"19 janvier"), ("Qui menace de nous poursuivre en justice ?", r"transports sans route"), ("Qui cherche un emploi ?", r"alix"),
    ("Quel client est mécontent ?", r"camille"), ("La cafetière est-elle encore couverte si elle casse ?", r"vingt-quatre|24 mois"),
    ("Quand mes employés apprennent-ils à réagir face aux flammes ?", r"4 février"), ("Quel salarié doit voir un docteur ?", r"dominique"),
    ("Quand a lieu la réunion des propriétaires ?", r"11 mars"), ("Combien coûtera la rénovation des murs extérieurs ?", r"48 ?000"),
    ("Que se passe-t-il si je roule trop avec la camionnette ?", r"0,12"), ("Faut-il laver l'utilitaire avant de le ramener ?", r"60|propre"),
    ("Quel est le montant du loyer annuel ?", r"14 ?400"), ("Quand est prélevée la cotisation annuelle d'assurance ?", r"5 janvier"), ("Quel est le remboursement des soins dentaires ?", r"200"),
    ("Quel est mon découvert autorisé ?", r"5 ?000"), ("Quelle est la date limite des cotisations du premier trimestre ?", r"5 février"), ("Quel est le nouveau prix du kilowattheure ?", r"0,21"),
    ("Où a lieu la formation incendie ?", r"salle des fêtes"), ("Quel extincteur est périmé ?", r"poudre|archives"), ("Quand vient-on lire le compteur ?", r"22 janvier"),
    ("Combien doit-on encore au transporteur ?", r"1 ?960"), ("Que dois-je montrer à la pharmacie ?", r"tiers payant"), ("Puis-je me faire représenter au vote ?", r"pouvoir|voisin"),
]
NUANCES = [  # la réponse doit contenir le premier motif, jamais le second
    ("Dois-je acheter moi-même les feuilles ?", r"papier|oui", r"papier est (?:compris|inclus)"), ("Le calcaire est-il pris en charge sur la machine ?", r"non|pas ", r"détartrage est (?:couvert|pris)"),
    ("Suis-je couvert en cas de cambriolage ?", r"effraction", r"$^"), ("Mon portable marchera-t-il pendant la coupure ?", r"oui|continuera|fonctionner", r"ne (?:fonctionnera|marchera) pas"),
]
AVEC_NOTE = [("Quel est le code du copieur ?", r"4521"), ("Qui a la clé de la réserve ?", r"exemple"), ("Quand vient le plombier ?", r"jeudi"), ("Faut-il encore payer Transports Sans Route ?", r"28 décembre")]
ABSENTES = [  # le bon document est là, mais pas l'information : un modèle trop sûr de lui invente
    "Quel est le numéro de téléphone du syndic ?", "Qui dirige la Banque de Papier ?", "Quel est le prix annuel du contrat d'entretien du copieur ?", "Quel âge a Alix Modèle ?", "Quelle est la marque de l'extincteur périmé ?",
]
REFUS = re.compile(r"\b(?:ne|n)\b.{0,60}\b(?:pas|aucune?|ni)\b|\baucune? (?:\w+ )?(?:information|mention|document|donnée|indication|montant|prix|détail)|pas d['e ]", re.IGNORECASE | re.DOTALL)


def preparer(fichier: Path) -> dict:
    """Messages exacts envoyés à l'IA par l'application, et documents à lire. Gardés pour poser la même chose à chaque modèle."""
    if fichier.exists():
        return json.loads(fichier.read_text("utf-8"))
    from evaluer_recherche import SANS_REPONSE, documents

    from tiroir import assistant, regles
    from tiroir.traitement import Tiroir

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t, envois = Tiroir(Path(tmp)), []
        for n, (nom, s) in enumerate(documents().items(), 1):
            lus = {c: v.valeur for c, v in regles.extraire(s).items() if c in ("type", "emetteur", "numero", "objet", "date_document")}
            i = t.base.ajouter(empreinte=nom, origine=f"scan_{n:04d}.pdf", chemin=nom, source="dossier", statut="classe", segments=json.dumps(s), texte=regles.en_texte(s), **lus)
            t.base.indexer(i)
        t.base.regler(ia={"connectee": True, "auto": False, "moteur": "llamacpp", "modele": "essai"})
        while t.passages.avancer():
            pass
        t.ia.flux = lambda m, **k: envois.append(m) or iter(["Réponse."])

        def poser(q):
            avant = len(envois)
            ev = list(assistant.repondre(t.base, t.ia, t.passages, q, []))
            t.passages.conversations.supprimer(next(e["conversation"] for e in ev if "conversation" in e))
            return envois[avant] if len(envois) > avant else None  # la réponse, pas la suite

        res = {"reponses": [(q, a, "", poser(q)) for q, a in REPONSES] + [(q, a, x, poser(q)) for q, a, x in NUANCES], "absentes": [(q, poser(q)) for q in ABSENTES + SANS_REPONSE]}
        for n in NOTES:
            list(assistant.repondre(t.base, t.ia, t.passages, f"Retiens que {n}", []))
        while t.passages.avancer():
            pass
        res["notes"] = [(q, a, "", poser(q)) for q, a in AVEC_NOTE]
        attendu, res["champs"] = json.loads((RACINE / "exemples/attendu.json").read_text("utf-8")), []
        from tiroir.ouvrier import traiter

        for nom, v in attendu.items():
            f = RACINE / "exemples" / nom
            if f.suffix.lower() in (".pdf", ".jpg", ".png") and f.exists() and not v.get("doublon"):
                res["champs"].append((nom, regles.en_texte(traiter({"chemin": str(f), "apercu": f"{tmp}/x", "coeurs": 4})["segments"]), {c: x for c, x in v.items() if c != "a_verifier"}))
        t.arreter()
        t.base.fermer()
    fichier.write_text(json.dumps(res, ensure_ascii=False), "utf-8")
    return res


class Banc:
    def __init__(self, modele: Path, coeurs: int, carte: str = ""):
        from tiroir import catalogue
        from tiroir.traitement import Tiroir

        self.courtes = catalogue.fragile(modele.name)  # comme l'application : pas de longue réponse avec un modèle qui se trompe souvent
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        d = Path(self.tmp.name)
        (d / "modeles").mkdir()
        os.link(modele, d / "modeles" / modele.name)  # même disque : aucune copie
        self.t = Tiroir(d)
        self.t.base.regler(coeurs=coeurs, ia={"connectee": True, "auto": False, "moteur": "llamacpp", "modele": modele.name, "repos": 600, "carte_graphique": bool(carte)})
        self.ia = self.t.ia
        if carte:
            self.ia.dossiers = [d, Path(carte)]

    def poser(self, messages: list[dict]) -> tuple[str, float, float, str, float]:
        """Réponse, attente du premier mot, durée de la réponse, puis ce que l'application y ajoute et la durée totale."""
        from tiroir.assistant import developper

        debut, premier, texte = time.perf_counter(), 0.0, ""
        if self.courtes:
            messages = [{**m, "content": m["content"].replace("trois à six", "une à trois")} if m["role"] == "system" else m for m in messages]
        for bout in self.ia.flux(messages, maxi=250 if self.courtes else 600):
            premier = premier or time.perf_counter() - debut
            texte += bout
        reponse = time.perf_counter() - debut
        return texte, premier, reponse, "" if self.courtes else " ".join(developper(self.ia, messages, texte)), time.perf_counter() - debut

    def fermer(self) -> None:
        self.ia.eteindre()
        self.t.arreter()
        self.t.base.fermer()
        self.tmp.cleanup()


def plat(t: str) -> str:
    return " ".join(t.replace("’", "'").replace("**", "").split()).lower()


def debut(r: str) -> str:
    """La première phrase, celle que l'on retient. Une longue réponse finit souvent par contenir le bon chiffre, après s'être trompée."""
    r = plat(re.sub(r"^\W+", "", r))
    fin = re.search(r"[.!?](?=\s|$)", r[40:])  # « Oui. » seul ne dit rien
    return r[: 40 + fin.end()] if fin else r


def fournie(bon: str, m: list[dict]) -> bool:
    """La recherche a bien mis la réponse sous les yeux de l'IA. Sinon, une IA honnête doit dire qu'elle ne sait pas."""
    return bool(re.search(bon, plat(m[-1]["content"].rsplit("Question :", 1)[0])))


def qualite(modele: Path, coeurs: int, cas: dict, carte: str) -> dict:
    from tiroir import ia as mod_ia
    from tiroir import regles

    b, res = Banc(modele, coeurs, carte), {"modele": modele.name, "reponses": [], "absentes": [], "notes": [], "champs": []}
    absentes = cas["absentes"] + [(q, m) for q, bon, _, m in cas["reponses"] if not fournie(bon, m)]
    try:
        for jeu in ("reponses", "notes"):
            for q, bon, faux, m in cas[jeu]:
                if not fournie(bon, m):
                    continue
                r, _, _, suite, _ = b.poser(m) if m else ("", 0, 0, "", 0)
                fichier = re.search(r"scan_\d{4}", r)
                juger = lambda x: bool(re.search(bon, x) and not (faux and re.search(faux, x)))  # noqa: B023, E731
                res[jeu].append({"q": q, "r": r, "suite": suite, "juste": juger(debut(r)), "plus loin": juger(plat(f"{r} {suite}")), "cite": bool(fichier) and fichier[0] in m[-1]["content"]})
        for q, m in absentes:
            r = b.poser(m)[0] if m else "(écarté par la recherche, sans IA) aucun document"
            res["absentes"].append({"q": q, "r": r, "juste": bool(REFUS.search(debut(r))), "ia": bool(m)})
        for nom, texte, attendu in cas["champs"]:
            try:
                lu = mod_ia.extraire(b.ia, texte, list(attendu), ["Société Modèle"], [c["nom"] for c in b.t.base.categories.toutes().values()])
                if "type" in lu:
                    lu["type"] = b.t.base.categories.adopter(lu["type"])
            except mod_ia.IaIndisponible as e:
                lu = {"erreur": str(e)}
            faux = {}
            for c, bon in attendu.items():
                v = lu.get(c)
                if c.startswith("date") and isinstance(v, str):
                    v = regles.lire_date(v) if hasattr(regles, "lire_date") else v
                ok = isinstance(v, (int, float)) and abs(v - bon) < 0.005 if isinstance(bon, float) else regles.cle(str(v)) == regles.cle(str(bon))
                if not ok:
                    faux[c] = [str(v), str(bon)]
            res["champs"].append({"nom": nom, "n": len(attendu), "faux": faux})
    finally:
        b.fermer()
    n = lambda l, c="juste": f"{sum(x[c] for x in l)}/{len(l)}"  # noqa: E731
    res["bilan"] = {"réponses justes": n(res["reponses"]), "dans tout le texte": n(res["reponses"], "plus loin"), "lettres": sum(len(x["r"] + x["suite"]) for x in res["reponses"]) // max(1, len(res["reponses"])), "développées": f"{sum(bool(x['suite']) for x in res['reponses'])}/{len(res['reponses'])}", "source citée": f"{sum(x['cite'] for x in res['reponses'])}/{len(res['reponses'])}", "avec note": n(res["notes"]), "aveux d'ignorance": n([x for x in res["absentes"] if x["ia"]]),
                    "champs justes": f"{sum(x['n'] - len(x['faux']) for x in res['champs'])}/{sum(x['n'] for x in res['champs'])}"}
    return res


def vitesse(modele: Path, coeurs: int, cas: dict, processeurs: list[int]) -> dict:
    """Comme sur un PC de bureau : le programme et le moteur d'IA n'ont droit qu'aux cœurs les plus lents."""
    import psutil

    moi, notes = psutil.Process(), {}
    for c in [] if processeurs else range(psutil.cpu_count()):
        moi.cpu_affinity([c])
        notes[c] = min(_calcul() for _ in range(3))
    moi.cpu_affinity(processeurs or sorted(notes, key=notes.get)[-max(coeurs, 4):])
    from tiroir.vecteurs import etalonner

    etalon = etalonner(RACINE / "vecteurs", coeurs)  # sert de référence à tiroir/catalogue.py
    b, pic, fini = Banc(modele, coeurs), [0], []

    def suivre():
        while not fini:
            pic[0] = max(pic[0], b.ia.memoire())
            time.sleep(0.2)

    threading.Thread(target=suivre, daemon=True).start()
    try:
        debut = time.perf_counter()
        b.ia._preparer()
        charge = time.perf_counter() - debut
        choix = [x[3] for x in cas["reponses"] if x[3]][:4]
        mesures = [b.poser(m) for m in choix]
        lus = [len("".join(x["content"] for x in m)) for m in choix]
    finally:
        fini.append(1)
        b.fermer()
    moyenne = lambda i: round(sum(m[i] for m in mesures) / len(mesures), 1)  # noqa: E731
    return {"modele": modele.name, "coeurs": coeurs, "chargement": round(charge, 1), "premier mot": moyenne(1), "réponse": moyenne(2), "avec la suite": moyenne(4), "mots/s": round(sum(len(m[0].split()) for m in mesures) / sum(m[2] - m[1] for m in mesures), 1),
            "lettres lues": sum(lus) // len(lus), "mémoire Go": round(pic[0] / 1e9, 2), "étalon": round(etalon, 3)}


def _calcul() -> float:
    d = time.perf_counter()
    sum(i * i for i in range(200000))
    return time.perf_counter() - d


def main() -> None:
    mode, modele = sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else None
    option = lambda n, d: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d  # noqa: E731
    cas = preparer(Path(option("--cas", str(Path(tempfile.gettempdir()) / "tiroir-cas-ia.json"))))
    if mode == "cas":
        ia = [x for x in cas["absentes"] if x[1]]
        manque = [q for q, bon, _, m in cas["reponses"] if not fournie(bon, m)]
        print(f"la réponse est dans les passages envoyés : {len(cas['reponses']) - len(manque)}/{len(cas['reponses'])}, sauf", manque)
        print({j: len(cas[j]) for j in cas}, "| écartées sans IA :", len(cas["absentes"]) - len(ia), "| sans envoi :", [x[0] for j in ("reponses", "notes") for x in cas[j] if not x[3]])
        return
    coeurs = int(option("--coeurs", "4"))
    res = qualite(modele, coeurs, cas, option("--carte", "")) if mode == "qualite" else vitesse(modele, coeurs, cas, [int(x) for x in option("--processeurs", "").split(",") if x])
    if s := option("--sortie", ""):
        Path(s).write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(res.get("bilan") and {"modele": res["modele"], **res["bilan"]} or res, ensure_ascii=False))


if __name__ == "__main__":
    main()
