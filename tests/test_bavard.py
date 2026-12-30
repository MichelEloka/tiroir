"""L'assistant compte, raconte, suit la conversation, et commente avec l'IA locale sans jamais lui confier les chiffres."""

from datetime import date

import pytest
from test_assistant import EMETTEURS, J, rempli  # noqa: F401

from tiroir import assistant, recit, tableau
from tiroir.assistant import comprendre
from tiroir.ia import IaIndisponible


def poser(t, question, conversation=None, joints=()):
    ev = list(assistant.repondre(t.base, t.ia, t.passages, question, list(joints), conversation))
    while t.passages.avancer():
        pass
    methode = [e["methode"] for e in ev if "methode" in e][-1]
    return ev[0]["conversation"], "".join(e.get("texte", "") for e in ev), next(e for e in ev if "sources" in e) | {"methode": methode, "etapes": [e["etape"] for e in ev if "etape" in e]}


# ---- comprendre

@pytest.mark.parametrize("question, but, plus", [
    ("Quelle est ma facture la plus élevée ?", "superlatif", dict(superlatif={"tri": "montant", "limite": 1})),
    ("Mes trois factures les plus chères", "superlatif", dict(superlatif={"tri": "montant", "limite": 3})),
    ("Les factures les plus chères", "superlatif", dict(superlatif={"tri": "montant", "limite": 3})),
    ("Mes 5 dernières factures", "superlatif", dict(superlatif={"tri": "date", "limite": 5})),
    ("Mes 3 courriers les plus récents", "superlatif", dict(superlatif={"tri": "date", "limite": 3}, filtres={"type": "courrier"})),
    ("La facture la moins chère", "superlatif", dict(superlatif={"tri": "petit", "limite": 1})),
    ("Quel est mon plus gros fournisseur ?", "repartition", dict(repartition="emetteur")),
    ("Combien de documents par expéditeur ?", "repartition", dict(repartition="emetteur")),
    ("Mes dépenses par mois", "repartition", dict(repartition="mois")),
    ("Combien de documents ai-je ?", "nombre", {}),
])
def test_demandes_nouvelles(question, but, plus):
    c = comprendre(question, EMETTEURS, J)
    assert (c["but"], c["reste"]) == (but, []) and {k: c[k] for k in plus} == plus


@pytest.mark.parametrize("question, du, au", [
    ("factures de la semaine dernière", "2026-12-21", "2026-12-27"),
    ("factures des 7 derniers jours", "2026-12-23", "2026-12-30"),
])
def test_periodes_relatives(question, du, au):
    f = comprendre(question, EMETTEURS, J)["filtres"]
    assert (f["du"], f["au"]) == (du, au)


# ---- compter et raconter, sans IA

def test_compte_et_detaille(rempli):  # noqa: F811
    _, texte, tete = poser(rempli, "Quelles factures sont à payer ?")
    assert texte.startswith("**2 factures à payer**, pour 1 100,00 € TTC.".replace(" ", " ")) or "2 factures à payer" in texte.replace("\u00a0", " ")
    assert "est en retard" in texte and "Papeterie Fictive" in texte and "Plomberie Imaginaire" in texte
    assert tete["methode"] == "calcul" and len(tete["sources"]) == 2 and tete["voir"] is None  # tout est déjà montré


def test_beaucoup_de_documents_se_voient_tous(rempli):  # noqa: F811
    for n in range(9):
        rempli.base.indexer(rempli.base.ajouter(empreinte=f"z{n}", origine=f"c{n}.pdf", chemin="x", source="dossier", statut="classe", type="courrier", emetteur="Mairie d'Exempleville", date_document=f"2026-12-0{n + 1}", texte="stationnement"))
    c, texte, tete = poser(rempli, "Combien de courriers ai-je ?")
    assert "**10 courriers**" in texte.replace("\u00a0", " ") and "tous de Mairie d'Exempleville" in texte.replace("de la ", "de ") or "viennent tous" in texte
    assert tete["voir"] == {"total": 10, "filtres": {"type": "courrier"}} and len(tete["sources"]) == 6
    assert tableau.lister(rempli.base, tete["voir"]["filtres"])["total"] == 10
    # compter ceux qui contiennent un mot
    _, texte, tete = poser(rempli, "Combien de courriers parlent de stationnement ?")
    assert "9 courriers" in texte.replace("\u00a0", " ") and "stationnement" in texte and tete["voir"]["total"] == 9


def test_la_plus_chere_et_par_expediteur(rempli):  # noqa: F811
    _, texte, tete = poser(rempli, "Quelle est ma facture la plus élevée ?")
    assert "Plomberie Imaginaire" in texte and [s["numero"] for s in tete["sources"]] == ["3"]
    _, texte, _ = poser(rempli, "Combien de documents par expéditeur ?")
    assert "- Papeterie Fictive : 3 documents" in texte.replace("\u00a0", " ") and "- Mairie d'Exempleville : un document" in texte.replace("\u00a0", " ") or "Mairie d'Exempleville : 1 document" in texte.replace("\u00a0", " ")


def test_rien_mais_dit_ce_qui_s_en_rapproche(rempli):  # noqa: F811
    _, texte, tete = poser(rempli, "Quelles factures de mars 2020 ?")
    assert texte.startswith("Je n'ai aucune facture") and "En revanche, j'ai 3 factures" in texte.replace("\u00a0", " ") and tete["sources"] == []


def test_politesses(rempli):  # noqa: F811
    _, texte, tete = poser(rempli, "Bonjour")
    assert texte.startswith("Bonjour ! J'ai") and "Que cherchez-vous" in texte and tete["sources"] == []
    assert "plaisir" in poser(rempli, "merci beaucoup !")[1]
    assert rempli.base.un("SELECT COUNT(*) n FROM souvenirs")["n"] == 0  # la mémoire ne garde pas les politesses
    assert "Retiens que" in poser(rempli, "Que sais-tu faire ?")[1]
    _, texte, _ = poser(rempli, "Fais-moi le point")
    assert "2 factures restent à payer" in texte.replace("\u00a0", " ")


def test_sans_document(t):
    assert "aucun document" in poser(t, "Bonjour")[1]


# ---- suivre la conversation

def test_une_question_continue_la_precedente(rempli):  # noqa: F811
    c, _, _ = poser(rempli, "Combien de factures en novembre 2026 ?")
    _, texte, tete = poser(rempli, "Et en décembre 2026 ?", c)
    assert "décembre" in texte and [s["numero"] for s in tete["sources"]] and {s["numero"] for s in tete["sources"]} == {"1", "2"}
    _, texte, tete = poser(rempli, "Lesquelles sont en retard ?", c)
    assert {s["numero"] for s in tete["sources"]} == {"1"}
    # dans une autre conversation, la même question ne s'appuie sur rien
    _, _, tete = poser(rempli, "Et en novembre 2026 ?")
    assert "5" not in {s["numero"] for s in tete["sources"]}


def test_un_document_de_la_reponse_precedente(rempli, monkeypatch):  # noqa: F811
    vus = brancher(rempli, monkeypatch, "Il faut payer 700 €.")
    c, _, tete = poser(rempli, "Quelles factures sont à payer ?")
    _, _, suite = poser(rempli, "Résume la deuxième", c)
    assert [s["id"] for s in suite["sources"]] == [tete["sources"][1]["id"]] and suite["methode"] == "ia"
    assert [m["role"] for m in vus[-2]] == ["system", "user", "assistant", "user"]  # l'IA connaît l'échange en cours


# ---- avec l'IA

def brancher(t, monkeypatch, dit):
    vus = []

    def flux(messages, **k):
        vus.append(messages)
        x = dit(messages) if callable(dit) else dit
        if isinstance(x, Exception):
            raise x
        return iter([x])

    monkeypatch.setattr(t.ia, "flux", flux)
    monkeypatch.setattr(t.ia, "disponible", lambda: True)
    t.base.regler(ia={**t.base.reglages()["ia"], "auto": False, "moteur": "ollama", "modele": "essai"})
    return vus


def test_l_ia_commente_un_compte_exact(rempli, monkeypatch):  # noqa: F811
    vus = brancher(rempli, monkeypatch, "Papeterie Fictive a livré des ramettes. Deux factures sont en retard. Plomberie Imaginaire a remplacé la chaudière. Elle date de 1998.")
    _, texte, tete = poser(rempli, "Combien reste-t-il à payer ?")
    exact, suite = texte.split("\n\n")
    assert "800,00" in exact and suite == "Papeterie Fictive a livré des ramettes. Plomberie Imaginaire a remplacé la chaudière." and tete["methode"] == "compte" and tete["etapes"] == ["commentaire"]
    assert "800" not in vus[0][-1]["content"] and "remplacement de la chaudière" in vus[0][-1]["content"]  # le contenu, pas les comptes
    m = rempli.base.un("SELECT * FROM messages WHERE role='assistant' ORDER BY id DESC LIMIT 1")
    assert '"methode": "compte"' in m["extra"] and m["contenu"] == texte


def test_un_chiffre_invente_est_signale(rempli, monkeypatch):  # noqa: F811
    brancher(rempli, monkeypatch, "Les travaux coûteront 4 321,00 €.")
    assert "4 321" not in poser(rempli, "Combien reste-t-il à payer ?")[1]  # à côté d'un compte exact : retiré
    texte = poser(rempli, "Quand auront lieu les travaux de voirie ?")[1]
    assert "Attention" in texte and "4 321,00 €" in texte.split("Attention")[1] and "ne figure pas" in texte


def test_l_ia_developpe_sa_reponse(rempli, monkeypatch):  # noqa: F811
    """Une seconde demande complète la réponse. N'en restent que les phrases nouvelles et écrites dans le document."""
    def dire(messages):
        if messages[-1]["content"] != assistant.DETAILS:
            return "Les travaux auront lieu du 11 au 15 janvier."
        return suite

    vus = brancher(rempli, monkeypatch, dire)
    suite = "Le document indique que le stationnement sera interdit rue Inventée. Les travaux auront lieu du 11 au 15 janvier. Il ne précise pas qui paie. Une amende de 135 € est prévue. Pensez à prévenir vos clients."
    monkeypatch.setattr(assistant, "extraits_pour_ia", lambda *a: "Travaux de voirie du 11 au 15 janvier. Le stationnement sera interdit rue Inventée.")
    c, texte, tete = poser(rempli, "Quand auront lieu les travaux de voirie ?")
    assert texte == "Les travaux auront lieu du 11 au 15 janvier.\n\nLe stationnement sera interdit rue Inventée." and tete["etapes"] == ["commentaire"]
    assert [m["role"] for m in vus[-1]] == ["system", "user", "assistant", "user"] and vus[-1][:2] == vus[-2]  # même début : l'IA ne relit rien
    assert rempli.base.un("SELECT contenu FROM messages WHERE conversation=? AND role='assistant'", c)["contenu"] == texte
    # une panne pendant la suite n'abîme pas la réponse
    suite = IaIndisponible("Plus assez de mémoire.")
    assert poser(rempli, "Quand auront lieu les travaux de voirie ?")[1] == "Les travaux auront lieu du 11 au 15 janvier."


def test_pas_de_suite_quand_l_ia_ne_sait_pas(rempli, monkeypatch):  # noqa: F811
    vus = brancher(rempli, monkeypatch, "Les documents ne précisent pas le prix des travaux.")
    poser(rempli, "Quand auront lieu les travaux de voirie ?")
    assert len(vus) == 1 and "trois à six phrases" in vus[0][0]["content"]
    rempli.base.regler(ia={**rempli.base.reglages()["ia"], "reponses": "courtes"})
    monkeypatch.setattr(rempli.ia, "flux", lambda m, **k: vus.append(m) or iter(["Du 11 au 15 janvier."]))
    poser(rempli, "Quand auront lieu les travaux de voirie ?")
    assert len(vus) == 2 and "une à trois phrases" in vus[1][0]["content"]


def test_un_modele_fragile_reste_bref(rempli, monkeypatch):  # noqa: F811
    """Plus il parle, plus il se trompe : ni longue réponse ni suite, même si l'utilisateur les a choisies."""
    vus = brancher(rempli, monkeypatch, "Du 11 au 15 janvier.")
    rempli.base.regler(ia={**rempli.base.reglages()["ia"], "modele": "Qwen3.5-0.8B-Q8_0.gguf", "reponses": "developpees"})
    assert poser(rempli, "Quand auront lieu les travaux de voirie ?")[1] == "Du 11 au 15 janvier."
    assert len(vus) == 1 and "une à trois phrases" in vus[0][0]["content"] and rempli.ia.etat()["courtes"]


def test_ia_en_panne_la_reponse_exacte_reste(rempli, monkeypatch):  # noqa: F811
    brancher(rempli, monkeypatch, IaIndisponible("Plus assez de mémoire."))
    _, texte, tete = poser(rempli, "Combien reste-t-il à payer ?")
    assert "800,00" in texte and "mémoire" not in texte and tete["methode"] == "calcul"
    _, texte, tete = poser(rempli, "Quand auront lieu les travaux de voirie ?")
    assert "Plus assez de mémoire." in texte and "Mairie d'Exempleville" in texte  # dit au moins ce qu'il a trouvé


def test_parle_des_documents_avec_leurs_resumes(rempli, monkeypatch):  # noqa: F811
    vus = brancher(rempli, monkeypatch, "La voirie est refaite en janvier.")
    _, texte, tete = poser(rempli, "Que dit le courrier de la mairie ?")
    assert texte == "La voirie est refaite en janvier." and tete["methode"] == "ia" and "travaux de voirie du 11 au 15 janvier" in vus[-1][-1]["content"]
    # plusieurs documents déjà résumés : la réponse est immédiate, sans rappeler l'IA
    ids = [d["id"] for d in rempli.base.lire("SELECT id FROM documents WHERE statut='classe' AND type='facture' AND suivi='a_payer'")]
    for i in ids:
        rempli.passages.resumer(i, f"Résumé numéro {i}.")
    n = len(vus)
    _, texte, tete = poser(rempli, "Parle-moi des factures à payer")
    assert len(vus) == n and all(f"Résumé numéro {i}." in texte for i in ids) and tete["methode"] == "calcul"


def test_ce_qui_presse(rempli):  # noqa: F811
    _, texte, tete = poser(rempli, "Que dois-je payer en premier ?")
    assert "la plus urgente est" in texte and [s["numero"] for s in tete["sources"]] == ["1"]
    _, texte, _ = poser(rempli, "Que dois-je faire cette semaine ?")
    assert "2 factures restent à payer" in texte.replace("\u00a0", " ") and "La plus urgente : Papeterie Fictive" in texte


def test_une_difference_exacte_n_est_pas_signalee(rempli, monkeypatch):  # noqa: F811
    dire = lambda x: assistant.mise_en_garde(x, [{"content": "Devis A : 2 576,11 €. Devis B : 1 552,33 €."}])  # noqa: E731
    assert dire("Le premier coûte 1 023,78 € de plus.") == "" and "1 100,00 €" in dire("Le premier coûte 1 100,00 € de plus.")


def test_ca_designe_les_documents_precedents(rempli, monkeypatch):  # noqa: F811
    vus = brancher(rempli, monkeypatch, "Aucun montant n'est indiqué.")
    c, _, avant = poser(rempli, "Quels courriers de la mairie ?")
    _, _, tete = poser(rempli, "Et est-ce que ça me coûte quelque chose ?", c)
    assert [s["id"] for s in tete["sources"]] == [s["id"] for s in avant["sources"]] and vus


def test_reponses_courtes(rempli, monkeypatch):  # noqa: F811
    vus = brancher(rempli, monkeypatch, "Commentaire.")
    rempli.base.regler(ia={**rempli.base.reglages()["ia"], "reponses": "courtes"})
    _, texte, tete = poser(rempli, "Combien reste-t-il à payer ?")
    assert vus == [] and tete["methode"] == "calcul" and "800,00" in texte


# ---- phrases

def test_enumerer_et_accorder(t):
    assert recit.enumerer(["a"]) == "a" and recit.enumerer(["a", "b", "c"]) == "a, b et c"
    assert recit.pluriel(1, "facture", "factures").replace("\u00a0", " ") in ("1 facture", "une facture") and recit.pluriel(1200, "facture", "factures").replace("\u202f", " ").replace("\u00a0", " ") == "1 200 factures"
    assert recit.jolie_date("2026-12-01") == "1er décembre 2026"
