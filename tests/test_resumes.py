"""Résumés écrits par l'IA locale : vérifiés, gardés dans la mémoire de l'assistant, faits au bon moment."""

import time
from datetime import datetime, timedelta

import pytest

from tiroir import assistant, resumes, systeme
from tiroir.ia import IaCedee, IaIndisponible
from tiroir.serveur import Actions, Refus

LETTRE = ("Mairie d'Exempleville. Objet : travaux de voirie. Madame, Monsieur, des travaux de réfection de la chaussée auront lieu "
          "du 11 au 15 janvier 2027 rue des Essais. Le stationnement sera interdit. Une participation de 1 480,31 € vous est demandée.")
BON = "La mairie annonce des travaux rue des Essais du 11 au 15 janvier 2027. Le stationnement sera interdit."


@pytest.mark.parametrize("texte, faux", [
    ("Il faut payer 1480,31 € avant le 15 janvier.", []),
    ("Il faut payer 1.480,31 euros.", []),
    ("Il faut payer environ 1 480 €.", []),
    ("Il faut payer 1 840,31 €.", ["1 840,31 €"]),
    ("Les travaux finissent le 19 janvier.", ["19 janvier"]),
    ("Voici deux ou trois points, sur 4 lignes.", []),
    ("Les travaux ont lieu en 2031.", ["2031"]),
])
def test_nombres_inventes(texte, faux):
    assert resumes.inventes(texte, LETTRE) == faux


def test_dates():
    assert resumes.jours("du 11 au 15 janvier, le 1er mars 2027, 04/12/2026 et 2026-11-30") == {(11, 1), (15, 1), (1, 3), (4, 12), (30, 11)}
    preuve = "Courrier du 14 décembre 2026. Visite le 27 janvier, avec 19 personnes."
    assert resumes.verifier("La visite a lieu le 27 janvier 2026.", preuve) == "La visite a lieu le 27 janvier."  # l'année n'est pas écrite
    assert resumes.verifier("La visite a lieu le 19 janvier.", preuve) == ""  # 19 est écrit, mais pas pour une date


def test_un_resume_ne_garde_que_ses_phrases_sures():
    assert resumes.verifier(f"**Résumé :** {BON} Il reste 2 500 € à payer. Cette phrase est coup", LETTRE) == BON
    assert resumes.verifier("Il faut payer 99 €.", LETTRE) == ""
    assert resumes.verifier("La mairie écrit.\nLa mairie écrit.", LETTRE) == "La mairie écrit."
    assert len(resumes.verifier(" ".join(f"La mairie écrit une phrase {m} sans intérêt particulier." for m in "très assez peu trop bien mal vite tard tôt".split()), LETTRE)) <= resumes.MAXI


@pytest.fixture
def avec_ia(t, monkeypatch):
    """Une IA toujours prête, qui note ce qu'on lui demande."""
    t.vus, t.dit = [], BON

    def flux(messages, **k):
        t.vus.append((messages, k))
        if isinstance(t.dit, Exception):
            raise t.dit
        return iter([t.dit])

    monkeypatch.setattr(t.ia, "flux", flux)
    monkeypatch.setattr(t.ia, "disponible", lambda: True)
    monkeypatch.setattr(systeme, "inactivite", lambda: 0)
    monkeypatch.setattr(systeme, "sur_secteur", lambda: True)
    return t


def au_travail(t):
    """Un tour de la file, une fois réveillée."""
    t.reveil.clear()
    return t._des_resumes()


def lettre(t, recu=None, texte=LETTRE, **v):
    i = t.base.ajouter(**(dict(empreinte=f"{time.time_ns()}", origine="lettre.pdf", chemin="x", source="dossier", statut="classe", type="courrier", emetteur="Mairie d'Exempleville", texte=texte) | v))
    if recu:
        t.base.changer(i, recu=recu.isoformat(timespec="seconds"))
    t.base.indexer(i)
    t.passages.ranger(i)
    while t.passages.avancer():
        pass
    return i


def test_un_nouveau_document_est_resume_et_retrouve_par_son_resume(avec_ia):
    t = avec_ia
    i = lettre(t)
    assert t.passages.etat()["a_resumer"] == 1
    t.dit = "La mairie prévient d'une chaussée refaite et d'une fourrière possible."
    assert au_travail(t) and t.base.document(i)["resume"] == t.dit
    assert t.vus[0][1]["patient"] is True and "Mairie d'Exempleville" in t.vus[0][0][-1]["content"]
    assert (t.passages.etat()["resumes"], t.passages.etat()["a_resumer"]) == (1, 0)
    assert not au_travail(t)  # une seule fois
    # le mot « fourrière » n'est que dans le résumé : l'assistant le retrouve, mais ne dit pas que le document le mentionne
    assert not t.base.lire("SELECT rowid FROM recherche WHERE recherche MATCH 'fourriere'")
    trouve = [p for p in t.passages.chercher("fourrière") if p["document"] == i]
    x = t.passages.extraits("fourrière", trouve)[i]
    assert x["resume"] is True and "fourrière" in x["texte"] and x["segments"] == []
    # mais un vrai passage passe avant
    assert "resume" not in t.passages.extraits("travaux de voirie", t.passages.chercher("travaux de voirie"))[i]
    t.passages.ranger(i)  # relu ou reclassé : le résumé reste
    assert t.passages.etat()["resumes"] == 1


def test_refaire_un_resume_remplace_l_ancien(avec_ia):
    t = avec_ia
    i = lettre(t)
    au_travail(t)
    t.dit = "La mairie interdit le stationnement."
    t.resumer(i)
    assert t.resumes_voulus == [i] and au_travail(t) and t.resumes_voulus == []
    assert t.base.document(i)["resume"] == t.dit
    assert t.base.un("SELECT COUNT(*) n FROM passages WHERE document=? AND rang=-1", i)["n"] == 1


def test_rien_de_sur_a_dire_ou_trop_court(avec_ia):
    t = avec_ia
    t.dit = "Il faut payer 777 €."
    a, b = lettre(t), lettre(t, texte="Merci.")
    au_travail(t)
    assert [t.base.document(i)["resume"] for i in (a, b)] == ["", ""] and len(t.vus) == 1  # le court n'est pas soumis à l'IA
    assert t.passages.etat()["resumes"] == t.passages.etat()["a_resumer"] == 0


def test_les_anciens_attendent_que_l_ordinateur_ne_serve_plus(avec_ia, monkeypatch):
    t = avec_ia
    ancien = lettre(t, datetime.now() - timedelta(days=3))
    assert not au_travail(t)
    monkeypatch.setattr(systeme, "inactivite", lambda: 600)
    monkeypatch.setattr(systeme, "sur_secteur", lambda: False)
    assert not au_travail(t)  # sur batterie
    monkeypatch.setattr(systeme, "sur_secteur", lambda: True)
    t.ia.derniere_demande = time.time()
    assert not au_travail(t)  # l'utilisateur est en train de discuter
    t.ia.derniere_demande = 0
    assert au_travail(t) and t.base.document(ancien)["resume"] == BON


def test_un_arrivage_important_attend_aussi(avec_ia):
    t = avec_ia
    for _ in range(21):
        lettre(t)
    assert not au_travail(t) and not t.vus


def test_cede_la_place_puis_reprend(avec_ia):
    t = avec_ia
    i = lettre(t)
    t.dit = IaCedee("essai")
    assert au_travail(t) and t.base.document(i)["resume"] is None  # reste à faire
    t.dit = IaIndisponible("essai")
    assert not au_travail(t) and t.pause_resumes > time.time() + 800
    t.dit, n = BON, len(t.vus)
    assert not au_travail(t) and len(t.vus) == n  # n'insiste pas
    t.resumer(i)  # sauf si l'utilisateur le demande
    assert au_travail(t) and t.base.document(i)["resume"] == BON


def test_desactive(avec_ia):
    t = avec_ia
    i = lettre(t)
    t.base.regler(ia={**t.base.reglages()["ia"], "resumes": False})
    assert not au_travail(t)
    t.resumer(i)
    assert au_travail(t) and t.base.document(i)["resume"] == BON


def test_une_nouvelle_lecture_efface_le_resume(avec_ia, tmp_path):
    t = avec_ia
    f = tmp_path / "facture.pdf"
    f.write_bytes(b"%PDF essai")
    i = lettre(t, statut="verifier", chemin=str(f))
    au_travail(t)
    assert t.base.document(i)["resume"]
    t.relancer(i)
    t._lire(i)
    assert t.base.document(i)["resume"] is None


def test_l_assistant_se_sert_du_resume(avec_ia):
    t = avec_ia
    i = lettre(t)
    t.passages.resumer(i, BON)
    ev = list(assistant.repondre(t.base, t.ia, t.passages, "Combien de courriers ai-je ?", []))
    assert BON in "".join(e.get("texte", "") for e in ev)  # un seul document : la réponse le raconte
    list(assistant.repondre(t.base, t.ia, t.passages, "Que se passe-t-il rue des Essais ?", []))
    assert any(f"Résumé : {BON}" in m[-1]["content"] for m, _ in t.vus)


def test_service(avec_ia, monkeypatch):
    t = avec_ia
    api = Actions.__new__(Actions)
    api.t = t
    i, court = lettre(t), lettre(t, texte="Merci.")
    assert api.resumer(None, i) == {} and api.document(None, i)["resume_demande"] is True
    au_travail(t)
    assert api.document(None, i)["resume_demande"] is False and api.document(None, i)["resume"] == BON
    with pytest.raises(Refus, match="trop peu de texte"):
        api.resumer(None, court)
    monkeypatch.setattr(t.ia, "disponible", lambda: False)
    with pytest.raises(Refus, match="IA locale"):
        api.resumer(None, i)


def test_une_facture_se_resume_sans_ses_montants(avec_ia):
    t = avec_ia
    t.dit = "Remplacement d'une chaudière, désinfection complète, travaux de voirie et remplacement d'une chaudière. Le total est de 1 480,31 € TTC."
    i = lettre(t, texte=LETTRE + " Remplacement d'une chaudière.", type="facture", total_ttc=1480.31, suivi="a_payer")
    au_travail(t)
    assert t.base.document(i)["resume"] == "Remplacement d'une chaudière et travaux de voirie."  # ni montant, ni ajout du modèle
    assert resumes.fidele("Remplacement d'une chaudière.", "REMPLACEMENT CHAUDIERE 3 460,00") and not resumes.fidele("Nettoyage avec désinfection et ramassage des déchets.", "Nettoyage des locaux")


def test_seules_les_phrases_sur_le_contenu_passent():
    preuve = "Mairie d'Exempleville, courrier. Des travaux auront lieu du 11 au 15 janvier. Plomberie : une chaudière."
    bouts = ["La mairie annonce des tra", "vaux du 11 au 15 janvier. La plomb", "erie est payée. Vous avez trois factures.\n", "- La plomberie remplace une chaudière.\n", "Elle finit le 20 janvier. Il reste 12 €. Une phrase sans"]
    assert list(resumes.phrases_sures(iter(bouts), preuve)) == ["La mairie annonce des travaux du 11 au 15 janvier.", "La plomberie remplace une chaudière."]


def test_phrases_neuves():
    doc = "Votre accès à la fibre sera interrompu le mardi 19 janvier, de 9 h à 12 h. Votre téléphone mobile continuera de fonctionner. Un technicien passera le 22 janvier."
    dire = lambda *p: list(resumes.phrases_neuves(iter(p), "La fibre sera interrompue le mardi 19 janvier.", doc))  # noqa: E731
    assert dire("Le document précise que votre téléphone ", "mobile continuera de fonctionner (scan_0008.pdf, page 1).") == ["Votre téléphone mobile continuera de fonctionner."]
    assert dire("Un technicien passera le 22 janvier, mais il ne précise pas à quelle heure.") == ["Un technicien passera le 22 janvier."]
    assert dire("Un technicien passera le 23 janvier.") == []  # date inventée
    assert dire("La fibre sera interrompue mardi 19 janvier.") == []  # déjà dit
    assert dire("Le document ne mentionne aucun remboursement.", "\nVérifiez votre box avant de repartir.", "\nLe fichier scan_0008.pdf a été reçu hier.") == []
    assert dire("Les pannes seront indemnisées par un avocat spécialisé.") == []  # brodé
