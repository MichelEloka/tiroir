"""Catégories de documents : cinq d'origine, puis celles que Tiroir ou l'utilisateur ajoute.

La colonne « type » d'un document garde la clé de sa catégorie. Le nom peut changer, la clé jamais : renommer une catégorie
ne touche donc pas aux documents. Une catégorie supprimée garde sa ligne, avec celle qui la remplace : ni les règles ni
l'IA ne la recréent dans le dos de l'utilisateur.
"""

from __future__ import annotations

import re
from datetime import datetime

from .regles import cle, sans_accent

# clé : (nom, pluriel, genre). Tiroir s'en sert pour les montants, les échéances et le suivi : elles ne se suppriment pas.
BASE = {
    "facture": ("Facture", "Factures", "f"), "devis": ("Devis", "Devis", "m"), "courrier": ("Courrier", "Courriers", "m"),
    "avoir": ("Avoir", "Avoirs", "m"), "autre": ("Autre", "Autres", "m"),
}
CHIFFREES = ("facture", "avoir", "devis")  # celles qui portent des montants

# Documents courants d'un bureau, reconnus à leur titre, sans IA. La catégorie n'est créée qu'au premier document.
GENRES = [
    ("Contrat", "m", r"contrats?\b|conventions?\b(?! collective)|avenants?\b|baux\b|bail\b|conditions particulieres"),
    ("Conditions générales", "f", r"conditions generales"),
    ("Bon de commande", "m", r"(?:bons?|confirmation|accuse de reception|recapitulatif) de (?:votre |la )?commande"),
    ("Bon de livraison", "m", r"(?:bons?|bordereau) de (?:livraison|reception)"),
    ("Relevé de compte", "m", r"releves? (?:de compte|bancaire|d operations|de carte)"),
    ("RIB", "m", r"releve d identite bancaire|rib\b"),
    ("Bulletin de paie", "m", r"bulletins? de (?:paie|salaire)|fiches? de paie"),
    ("Attestation", "f", r"attestations?\b|certificats?\b"),
    ("Compte rendu", "m", r"comptes? rendus?\b|proces verbal|proces verbaux|releve de decisions|minutes de (?:la )?reunion"),
    ("Rapport", "m", r"rapports?\b|diagnostic\b|audit\b"),
    ("Cahier des charges", "m", r"cahier des (?:charges|clauses)|expression de(?:s)? besoins?"),
    ("Mode d'emploi", "m", r"modes? d emploi|notices?\b|guide (?:d|de|du|utilisateur|pratique)\b|manuel (?:d|de|utilisateur)\b|tutoriel"),
    ("Procédure", "f", r"procedures?\b|protocole\b|consignes?\b"),
    ("Note interne", "f", r"notes? (?:interne|de service|d information|aux? )"),
    ("Planning", "m", r"plannings?\b|emploi du temps|calendrier\b"),
    ("Ordre du jour", "m", r"ordre du jour"),
    ("CV", "m", r"curriculum vitae|cv\b"),
    ("Avis d'imposition", "m", r"avis d (?:impot|imposition)|taxe (?:fonciere|d habitation)|cotisation fonciere"),
    ("Déclaration", "f", r"declarations?\b"),
    ("Statuts", "m", r"statuts\b"),
    ("Extrait Kbis", "m", r"extrait (?:k ?bis|d immatriculation)|k ?bis\b"),
    ("Formulaire", "m", r"formulaires?\b|cerfa\b|demande (?:de|d) (?:conge|absence|inscription|remboursement)"),
    ("Reçu", "m", r"ticket de caisse|recu de (?:paiement|caisse|carte)|recu fiscal|note de frais"),
    ("Offre d'emploi", "f", r"offre d emploi"),
    ("État des lieux", "m", r"etat des lieux"),
    ("Communiqué de presse", "m", r"communique(?: de presse)?\b"),
    ("Jugement", "m", r"jugement\b"),
    ("Inventaire", "m", r"inventaire\b"),
    ("Pièce d'identité", "f", r"carte nationale d identite|passeport\b|titre de sejour|permis de conduire"),
    ("Présentation", "f", r"(?!)"), ("Tableau", "m", r"(?!)"), ("E-mail", "m", r"(?!)"),  # reconnues au format du fichier
]
SYNONYMES = {  # réponses courantes d'une IA pour un genre déjà connu
    "lettre": "courrier", "offre emploi": "offre-d-emploi", "annonce d emploi": "offre-d-emploi", "manuel d utilisation": "mode-d-emploi", "note d honoraires": "facture", "facture d acompte": "facture", "facture proforma": "devis", "proposition commerciale": "devis",
    "estimation": "devis", "note de credit": "avoir", "bail": "contrat", "bail commercial": "contrat", "convention": "contrat", "avenant": "contrat", "releve bancaire": "releve-de-compte",
    "releve": "releve-de-compte", "fiche de paie": "bulletin-de-paie", "bulletin de salaire": "bulletin-de-paie", "certificat": "attestation", "proces verbal": "compte-rendu",
    "compte rendu de reunion": "compte-rendu", "reunion": "compte-rendu", "notice": "mode-d-emploi", "guide": "mode-d-emploi", "manuel": "mode-d-emploi", "note de service": "note-interne", "note": "note-interne",
    "curriculum vitae": "cv", "email": "e-mail", "courriel": "e-mail", "mail": "e-mail", "calendrier": "planning", "commande": "bon-de-commande", "livraison": "bon-de-livraison",
    "note de frais": "recu", "ticket": "recu", "ticket de caisse": "recu", "cgv": "conditions-generales", "conditions generales de vente": "conditions-generales",
}
PAR_FORMAT = {".pptx": "presentation", ".ppsx": "presentation", ".odp": "presentation", ".xlsx": "tableau", ".xlsm": "tableau", ".ods": "tableau", ".csv": "tableau",
              ".tsv": "tableau", ".eml": "e-mail", ".msg": "e-mail"}
VAGUES = set("document documents fichier fichiers texte textes page pages autre autres divers inconnu inconnue general information informations contenu aucun aucune papier null none "
             "administratif administrative commercial professionnel officiel entreprise societe type categorie nouveau nouvelle nom mot mots genre sujet name answer title court francais".split())
VERS_BASE = {"lettre": "courrier", "courrier": "courrier", "facture": "facture", "devis": "devis", "avoir": "avoir"}  # « lettre de rappel », « facture d'eau »
MAXI = 30  # catégories ajoutées sans l'utilisateur : au-delà, il y aurait plus d'onglets que d'ordre
OUTILS = r"(?:de|d|du|des|a|au|aux|en|pour|sur|par|avec|sans|le|la|les|l|et|ou)"


def ident(nom: str) -> str:
    return cle(nom).replace(" ", "-")


CONNUS = {ident(n): (n, g) for n, g, _ in GENRES}


def pluriel(nom: str) -> str:
    """« Bulletin de paie » → « Bulletins de paie ». Les mots après la première préposition ne changent pas."""
    if ident(nom) in BASE:
        return BASE[ident(nom)][1]
    mots, res, fini = re.split(r"([ \-])", nom), [], False
    for m in mots:
        fini = fini or bool(re.fullmatch(OUTILS + r"|(?:d|l)['’].*", sans_accent(m).lower()))
        if fini or not m.strip(" -") or m.isupper() or re.search(r"[sxz\d]$", m) or ident(nom) in ("e-mail",) and m == "E":
            res.append(m)
        elif re.search(r"[^e]al$", m) and m.lower() not in ("bal", "carnaval", "festival", "regal"):
            res.append(m[:-1] + "ux")
        elif re.search(r"(?:eau|au|eu)$", m):
            res.append(m + "x")
        else:
            res.append(m + "s")
    return "".join(res)


def feminin(nom: str) -> bool:
    """Pour écrire « aucune attestation ». Le genre d'un mot inconnu se devine à sa fin."""
    mot = cle(nom).split(" ")[0] if nom.strip() else ""
    return bool(re.search(r"(?:tion|sion|ure|ette|ance|ence|ille|che|ite|ie|ee|ise|esse|ose|ude|ade|aine|ine|ique|ure|ele|asse)$", mot)) or mot in set(
        "note fiche piece lettre photo carte liste offre annonce norme charte preuve plainte enquete demande police quittance image vente garantie".split())


def propre(nom: str) -> str:
    """Nom présentable, ou vide s'il ne désigne pas un genre de document."""
    nom = re.sub(r"[^\w\s'’\-/&]", " ", str(nom or ""), flags=re.UNICODE)
    nom = " ".join(nom.replace("_", " ").replace("’", "'").split()).strip(" -'")[:40].strip()
    return nom[:1].upper() + nom[1:] if len(re.findall(r"[^\W\d_]", nom)) >= 2 else ""


def singulier(k: str) -> str:
    return re.sub(r"(\w{3,})s\b", r"\1", k)


class Categories:
    def __init__(self, base):
        self.base = base

    # ---- lecture

    def _lignes(self) -> dict[str, dict]:
        return {r["cle"]: r for r in self.base.lire("SELECT * FROM categories")}

    def toutes(self) -> dict[str, dict]:
        """Dans l'ordre des onglets : les plus courantes, les ajoutées par ordre alphabétique, puis « Autres »."""
        def decrire(c: str, nom: str, plur: str, genre: str, origine: str, creee: str | None) -> dict:
            return {"cle": c, "nom": nom, "pluriel": plur, "genre": genre, "origine": origine, "creee": creee}

        res = {c: decrire(c, *v, "base", None) for c, v in BASE.items() if c != "autre"}
        ajoutees = sorted((r for r in self._lignes().values() if r["vers"] is None), key=lambda r: cle(r["nom"]))
        for r in ajoutees:
            genre = CONNUS[r["cle"]][1] if CONNUS.get(r["cle"], ("",))[0] == r["nom"] else "f" if feminin(r["nom"]) else "m"
            res[r["cle"]] = decrire(r["cle"], r["nom"], pluriel(r["nom"]), genre, r["origine"], r["creee"])
        res["autre"] = decrire("autre", *BASE["autre"], "base", None)
        return res

    def suivre(self, c: str, lignes: dict | None = None) -> str:
        """La catégorie qui remplace une catégorie supprimée."""
        lignes = self._lignes() if lignes is None else lignes
        for _ in range(20):
            if c in BASE or c not in lignes or lignes[c]["vers"] is None:
                return c
            c = lignes[c]["vers"]
        return "autre"

    def reconnaitre(self) -> list[tuple[str, re.Pattern]]:
        """Titres qui désignent une catégorie : ceux des documents courants, et le nom des catégories ajoutées."""
        lignes = self._lignes()
        res = [(self.suivre(ident(n), lignes), re.compile(m)) for n, _, m in GENRES if m != r"(?!)"]
        perso = [(r["cle"], re.compile(re.escape(cle(r["nom"])) + r"s?\b")) for r in lignes.values() if r["vers"] is None and CONNUS.get(r["cle"], ("",))[0] != r["nom"]]
        return perso + res  # le nom choisi par l'utilisateur d'abord

    def apprises(self) -> dict[str, str]:
        lignes = self._lignes()
        return {r["titre"]: self.suivre(r["categorie"], lignes) for r in self.base.lire("SELECT titre, categorie FROM titres WHERE categorie<>''")}

    def apprendre(self, titre: str, c: str) -> None:
        """Un titre rangé par l'utilisateur dans deux catégories ne prouve plus rien : il est écarté."""
        if titre:
            self.base.ecrire("INSERT INTO titres VALUES(?,?) ON CONFLICT(titre) DO UPDATE SET categorie=CASE WHEN categorie=excluded.categorie THEN categorie ELSE '' END", titre, c)

    # ---- création

    def trouver(self, nom: str) -> str | None:
        """Catégorie déjà présente qui porte ce nom, au pluriel, sans accent ou sous un nom voisin."""
        k = cle(nom)
        if not k:
            return None
        lignes = self._lignes()
        for forme in (k, singulier(k)):
            i = SYNONYMES.get(forme, forme.replace(" ", "-"))
            if i in BASE or i in lignes:
                return self.suivre(i, lignes)
            for r in lignes.values():
                if r["vers"] is None and forme in (cle(r["nom"]), cle(pluriel(r["nom"])), singulier(cle(r["nom"]))):
                    return r["cle"]
        for i, v in BASE.items():
            if k == cle(v[1]):
                return i
        return None

    def adopter(self, nom: str | None, inedite: bool = True) -> str | None:
        """Catégorie pour un genre proposé par l'IA. Elle est créée si besoin, sauf si le nom ne veut rien dire.

        `inedite` : accepter un genre que Tiroir ne connaît pas. Non pour les modèles qui se trompent souvent."""
        nom = propre(nom or "")
        if not nom:
            return None
        if deja := self.trouver(nom):
            return deja
        k = cle(nom)
        simple = SYNONYMES.get(k) or SYNONYMES.get(singulier(k)) or next((ident(n) for n, _, m in GENRES if re.match(rf"(?:{m})", k)), None)
        if simple:
            nom = CONNUS[simple][0] if simple in CONNUS else nom
            if deja := self.trouver(nom):
                return deja
        mots = k.split()
        if mots[0] in VERS_BASE:
            return VERS_BASE[mots[0]]
        if not inedite and not simple or mots[0] in ("document", "fichier", "texte", "page"):
            return None
        if len(mots) > 4 or len(k) > 32 or re.search(r"\d", k) or not set(mots) - VAGUES - set("de d du des la le les l a et".split()):
            return None
        if self.base.un("SELECT COUNT(*) n FROM categories WHERE vers IS NULL AND origine<>'utilisateur'")["n"] >= MAXI:
            return None
        return self._ajouter(nom, "tiroir")

    def assurer(self, c: str | None) -> str | None:
        """La même, à partir de sa clé."""
        if not c or c in BASE:
            return c
        r = self._lignes().get(c)
        return self.suivre(c) if r else self._ajouter(CONNUS[c][0], "tiroir") if c in CONNUS else None

    def creer(self, nom: str) -> str:
        """Demandée par l'utilisateur."""
        nom = propre(nom)
        if not nom:
            raise ValueError("Donnez un nom à cette catégorie.")
        if self._pris(nom):
            raise ValueError(f"La catégorie « {nom} » existe déjà.")
        return self._ajouter(nom, "utilisateur")

    def _pris(self, nom: str, sauf: str = "") -> bool:
        k = cle(nom)
        return any(k in (cle(c["nom"]), cle(c["pluriel"])) for c in self.toutes().values() if c["cle"] != sauf)

    def _ajouter(self, nom: str, origine: str) -> str:
        i, n = ident(nom), 2
        lignes = self._lignes()
        if i in lignes and lignes[i]["vers"] is not None and origine == "utilisateur":  # supprimée, puis voulue de nouveau
            self.base.ecrire("UPDATE categories SET nom=?, origine=?, creee=?, vers=NULL WHERE cle=?", nom, origine, _quand(), i)
            return i
        while i in lignes or i in BASE:
            i, n = f"{ident(nom)}-{n}", n + 1
        self.base.ecrire("INSERT INTO categories(cle,nom,origine,creee) VALUES(?,?,?,?)", i, nom, origine, _quand())
        return i

    # ---- changements

    def renommer(self, c: str, nom: str) -> None:
        self._ajoutee(c)
        nom = propre(nom)
        if not nom:
            raise ValueError("Donnez un nom à cette catégorie.")
        if self._pris(nom, sauf=c):
            raise ValueError(f"La catégorie « {nom} » existe déjà.")
        self.base.ecrire("UPDATE categories SET nom=?, origine='utilisateur' WHERE cle=?", nom, c)

    def supprimer(self, c: str, vers: str) -> None:
        self._ajoutee(c)
        if vers == c or vers not in self.toutes():
            raise ValueError("Choisissez une autre catégorie pour ses documents.")
        self.base.ecrire("UPDATE categories SET vers=? WHERE cle=?", vers, c)

    def _ajoutee(self, c: str) -> None:
        if c in BASE:
            raise ValueError("Cette catégorie sert au calcul des montants et des échéances : elle ne peut pas être changée.")
        if c not in self.toutes():
            raise ValueError("Cette catégorie n'existe plus.")


def _quand() -> str:
    return datetime.now().isoformat(timespec="seconds")
