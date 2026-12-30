"""Essais avec les vrais processus : lecture, OCR, arrêt brutal et navigateur."""

import http.client
import json
import os
import re
import shutil
import time

import psutil
import pytest
from navigateur import RACINE, fenetre, service

EX = RACINE / "exemples"


def api(i, methode, chemin, corps=None):
    c = http.client.HTTPConnection("127.0.0.1", i["port"], timeout=30)
    c.request(methode, chemin, json.dumps(corps) if corps is not None else None, {"X-Tiroir": "1", "X-Tiroir-Cle": i["cle"]})
    r = c.getresponse()
    v = json.loads(r.read())
    assert r.status == 200, v
    return v


def attendre(f, delai=40):
    fin = time.time() + delai
    while time.time() < fin:
        if v := f():
            return v
        time.sleep(0.15)
    raise AssertionError("délai dépassé")


def preparer(d, i, *noms):
    e = d / "entree"
    e.mkdir()
    for n in noms:
        shutil.copy(EX / n, e)
        os.utime(e / n, (time.time() - 60,) * 2)
    api(i, "PUT", "/api/reglages", dict(entree=str(e), sortie=str(d / "sortie"), frequence=dict(mode="manuel", heure="20:00", jour=0), mes_noms=["Société Modèle"], pret=True))


@pytest.mark.skipif(not (EX / "attendu.json").exists(), reason="lancer scripts/creer_exemples.py")
def test_processus_et_arret_brutal():
    """La lecture s'arrête seule, et rien ne survit si le service est tué."""
    with service() as (d, i, p):
        preparer(d, i, "scan_0021.jpg", "facture_electronique.pdf")
        api(i, "POST", "/api/analyser", {})
        docs = attendre(lambda: (r := api(i, "GET", "/api/documents?statut=classe")["documents"]) and len(r) == 2 and r)
        assert {x["methode"] for x in docs} == {"ocr", "facturx"}
        assert api(i, "GET", "/api/etat")["memoire"]["service"] < 90e6
        reel = psutil.Process(i["pid"])
        # le processus de l'OCR s'arrête après le scan, puis un autre, plus léger, apprend les textes
        attendre(lambda: (x := api(i, "GET", "/api/etat")["passages"])["passages"] >= 2 and not x["attente"])
        enfants = reel.children(recursive=True)
        assert enfants, "la lecture devrait encore être en mémoire"
        reel.kill()
        assert not psutil.wait_procs(enfants, timeout=5)[1]


@pytest.mark.skipif(not (EX / "attendu.json").exists(), reason="lancer scripts/creer_exemples.py")
def test_parcours_complet_dans_le_navigateur():
    with service() as (d, i, p), fenetre(i) as page:
        e = d / "entree"
        e.mkdir()
        for n in ("graphiste.pdf", "chaudiere.pdf"):
            shutil.copy(EX / n, e)
            os.utime(e / n, (time.time() - 60,) * 2)
        suite = page.get_by_role("button", name="Continuer")
        page.get_by_label("Dossier d’entrée").fill(str(e))
        suite.click()
        page.get_by_label("Dossier de sortie").fill(str(d / "sortie"))
        suite.click()
        page.get_by_role("radio", name="À la demande").click()
        suite.click()
        page.get_by_role("button", name="+ Montant TTC").click()
        page.locator(".exemple strong", has_text="248,40€.pdf").wait_for()
        page.get_by_role("button", name="Ouvrir Tiroir").click()
        page.get_by_role("heading", name="2 nouveaux documents dans le dossier d’entrée").wait_for()
        page.get_by_role("button", name="Analyser maintenant").click()
        page.locator(".compteur", has_text="1").wait_for(timeout=20000)

        page.get_by_role("link", name="À vérifier").click()
        page.get_by_label("Expéditeur").fill("Camille Exemple")
        page.locator(".futur-nom strong", has_text="Camille-Exemple_CE").wait_for()
        page.get_by_role("button", name="Ranger ce document").click()
        page.get_by_role("heading", name="Rien à vérifier").wait_for()
        assert (d / "sortie/Factures/2026/2026-12-02_Facture_Camille-Exemple_CE-2026-031_350,00€.pdf").exists()

        page.get_by_role("link", name="Documents").click()
        page.get_by_role("searchbox").fill("chaudiere")
        page.get_by_text("1 document", exact=False).first.wait_for()
        page.get_by_title("Marquer comme payée").first.click()
        page.locator(".pastille", has_text="Payée").wait_for()

        page.get_by_role("link", name="Tableau de bord").click()
        page.get_by_role("heading", name="Dépenses par mois").wait_for()

        page.get_by_role("link", name="Assistant").click()
        page.set_input_files(".saisie input[type=file]", str(EX / "courrier_mairie.pdf"))
        page.locator(".joints .s-classe").wait_for(timeout=20000)
        page.get_by_label("Votre question").fill("Combien reste-t-il à payer ?")
        page.locator(".joints button").click()
        page.keyboard.press("Escape")
        page.get_by_label("Votre question").press("Enter")
        page.locator(".message.assistant", has_text="350,00 €").wait_for()

        # la mémoire de l'assistant : retrouver par le sens, dire d'où cela vient, ouvrir au bon endroit
        attendre(lambda: (p := api(i, "GET", "/api/etat")["passages"])["passages"] and not p["attente"] and p["sens"])
        page.get_by_label("Votre question").fill("Quand la rue sera-t-elle en chantier ?")
        page.get_by_label("Votre question").press("Enter")
        source = page.locator(".source:has(q)").first
        source.locator("q", has_text="travaux").wait_for()
        assert "Mairie" in source.inner_text() and "page 1" in source.inner_text() and "sous le nom courrier_mairie.pdf" in source.inner_text()
        page.get_by_label("Votre question").fill("Quand ai-je reçu courrier_mairie.pdf ?")
        page.get_by_label("Votre question").press("Enter")
        page.locator(".message.assistant", has_text=re.compile(r"reçu le .+ à \d+ h \d\d")).wait_for()
        source.click()
        page.locator(".segment.passage").first.wait_for()
        page.get_by_role("radio", name="Texte lu").click()
        page.locator(".texte-lu", has_text="voirie").wait_for()

        # consulter les documents classés
        page.get_by_role("link", name="Documents").click()
        page.get_by_role("heading", name="Documents", exact=True).wait_for()  # la fiche quittée a aussi un champ « Expéditeur »
        page.get_by_label("Expéditeur").select_option("Camille Exemple")
        page.get_by_text("1 document", exact=False).first.wait_for()
        page.get_by_role("button", name="Tout afficher").click()
        page.get_by_role("searchbox").fill("rue en chantier")
        page.locator(".proches .source", has_text="Mairie").wait_for()

        assert page.erreurs == [] and page.exterieur == []
