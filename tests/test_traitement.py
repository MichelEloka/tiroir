from datetime import datetime
from pathlib import Path

import pytest
from conftest import FACTURE, doutes, segs, traiter

from tiroir import ia as mod_ia
from tiroir.traitement import prochain_passage


def fichiers(d):
    return sorted(str(f.relative_to(d)).replace("\\", "/") for f in Path(d).rglob("*") if f.is_file())


def test_range_une_copie_et_garde_l_original(t, poser, tmp_path):
    f = poser("scan1.pdf")
    avant = f.read_bytes()
    [d] = traiter(t)
    assert d["statut"] == "classe" and d["suivi"] == "a_payer"
    assert fichiers(tmp_path / "sortie") == ["Factures/2026/2026-11-04_Facture_Plomberie-Imaginaire-SARL_FA-7.pdf"]
    assert f.read_bytes() == avant
    assert len(traiter(t)) == 1  # un deuxième passage ne reprend rien


def test_doublon_exact_non_copie(t, poser, tmp_path):
    poser("a.pdf", octets=b"meme" * 50)
    poser("b.pdf", octets=b"meme" * 50)
    assert [d["statut"] for d in traiter(t)] == ["classe", "doublon"]
    assert len(fichiers(tmp_path / "sortie")) == 1


def test_meme_facture_scannee_deux_fois_est_signalee(t, poser):
    poser("a.pdf")
    poser("b.pdf")
    a, b = traiter(t)
    assert (a["statut"], b["statut"]) == ("classe", "verifier") and "document n° 1" in b["doutes"]


def test_annuler_retire_la_copie_mais_pas_un_fichier_modifie(t, poser, tmp_path):
    poser("a.pdf")
    [d] = traiter(t)
    t.annuler(d["id"])
    assert fichiers(tmp_path / "sortie") == [] and not (tmp_path / "sortie/Factures").exists()
    t.valider(d["id"], {})
    copie = Path(t.base.document(d["id"])["sortie"])
    copie.write_text("annoté par l'utilisateur")
    t.annuler(d["id"])
    assert copie.exists()


def test_corriger_renomme_la_copie(t, poser, tmp_path):
    poser("a.pdf")
    [d] = traiter(t)
    t.valider(d["id"], {"numero": "FA-8", "date_document": "2025-01-02"})
    assert fichiers(tmp_path / "sortie") == ["Factures/2025/2025-01-02_Facture_Plomberie-Imaginaire-SARL_FA-8.pdf"]


def test_sortie_dans_l_entree_n_est_pas_relue(t, poser, tmp_path):
    t.base.regler(sortie=str(tmp_path / "entree" / "ranges"))
    poser("a.pdf")
    traiter(t)
    assert len(traiter(t)) == 1


def test_fichier_illisible_ne_bloque_pas_les_autres(t, poser):
    poser("a.pdf", "panne")
    poser("b.pdf")
    assert [d["statut"] for d in traiter(t)] == ["erreur", "classe"]


def test_fichier_en_cours_d_ecriture_attend(t, tmp_path):
    (tmp_path / "entree" / "scan.pdf").write_bytes(b"debut")
    assert traiter(t) == []


def test_dossier_d_entree_disparu(t, tmp_path):
    (tmp_path / "entree").rmdir()
    traiter(t)
    assert "introuvable" in t.message_dossier


def test_apprend_un_expediteur(t, poser):
    def doc(n):
        return segs("Zorglub", "Facture n° " + n, "Date : 05/12/2026", "SIRET 000 000 999 00011", "Total HT|10,00 €", "TVA 20 %|2,00 €", "Total TTC|12,00 €")

    poser("a.pdf", doc("Z-1"))
    [a] = traiter(t)
    assert doutes(a) == ["emetteur"]
    t.valider(a["id"], {"emetteur": "Zorglub"})
    poser("b.pdf", doc("Z-2"))
    assert traiter(t)[1]["statut"] == "classe"


def test_l_identifiant_du_destinataire_ne_trompe_pas(t, poser):
    """Mon propre SIREN figure sur toutes mes factures : il ne doit désigner aucun fournisseur."""
    def doc(nom, n):
        return segs(nom, "Facture n° " + n, "Date : 05/12/2026", "SIREN client 000 000 123", "Total HT|10,00 €", "TVA 20 %|2,00 €", "Total TTC|12,00 €")

    poser("a.pdf", doc("Zorglub", "1"))
    t.valider(traiter(t)[0]["id"], {})
    poser("b.pdf", doc("Bulgroz", "2"))
    b = traiter(t)[1]
    assert b["emetteur"] == "Bulgroz" and b["statut"] == "verifier"
    t.valider(b["id"], {})
    assert not [c for c in t.base.connus() if c.startswith("siren")]


# ------------------------------------------------------------------ IA


class IaFactice:
    def __init__(self, reponse):
        self.reponse, self.demandes = reponse, []

    def __call__(self, ia, texte, champs, noms, categories=None):
        self.demandes.append(champs)
        assert "Facture" in categories
        if isinstance(self.reponse, Exception):
            raise self.reponse
        return {c: self.reponse.get(c) for c in champs}


INCERTAINE = [s for s in FACTURE if "Échéance" not in s["t"] and "N°" not in s["t"]] + [dict(FACTURE[0], y=0.6, t="Dossier interne ZX-81")]


@pytest.fixture
def brancher(t, monkeypatch):
    def _brancher(reponse, usage="econome"):
        f = IaFactice(reponse)
        monkeypatch.setattr(mod_ia, "extraire", f)
        t.base.regler(ia={"connectee": True, "auto": False, "moteur": "ollama", "modele": "essai", "usage": usage, "repos": 60, "carte_graphique": False})
        t.ia.dernier_usage = 0
        return f

    return _brancher


def test_l_ia_ne_sert_pas_quand_tout_est_clair(t, poser, brancher):
    f = brancher({})
    poser("a.pdf")
    assert traiter(t)[0]["statut"] == "classe" and f.demandes == []


def test_l_ia_ne_recoit_que_les_champs_manquants(t, poser, brancher):
    f = brancher({"numero": "ZX-81"})
    poser("a.pdf", INCERTAINE)
    [d] = traiter(t)
    assert f.demandes == [["numero"]] and d["numero"] == "ZX-81" and d["statut"] == "classe" and d["avec_ia"] == 1


def test_une_reponse_inventee_n_est_pas_acceptee(t, poser, brancher):
    brancher({"numero": "INVENTE-99"})
    poser("a.pdf", INCERTAINE)
    [d] = traiter(t)
    assert d["statut"] == "verifier" and doutes(d) == ["numero"]


def test_ia_en_panne_le_document_va_a_verifier(t, poser, brancher):
    brancher(mod_ia.IaIndisponible("Mémoire insuffisante"))
    poser("a.pdf", INCERTAINE)
    [d] = traiter(t)
    assert d["statut"] == "verifier" and d["emetteur"] == "Plomberie Imaginaire SARL"


# ------------------------------------------------------------------ calendrier


@pytest.mark.parametrize("f, dernier, attendu", [
    ({"mode": "jour", "heure": "20:00"}, "2026-12-30T10:00:00", "2026-12-30T20:00"),
    ({"mode": "jour", "heure": "20:00"}, "2026-12-30T20:00:05", "2026-12-31T20:00"),
    ({"mode": "jour", "heure": "20:00"}, "2026-12-27T20:00:05", "2026-12-28T20:00"),  # PC éteint : rattrapage immédiat
    ({"mode": "semaine", "heure": "07:30", "jour": 0}, "2026-12-30T10:00:00", "2027-01-04T07:30"),
    ({"mode": "heure"}, "2026-12-30T10:00:00", "2026-12-30T11:00"),
    ({"mode": "manuel"}, "2026-12-30T10:00:00", None),
])
def test_calendrier(f, dernier, attendu):
    p = prochain_passage(f, dernier, datetime(2026, 12, 30, 12))
    assert (p.isoformat(timespec="minutes") if p else None) == attendu
