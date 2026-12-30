"""Essais avec les vrais processus : lecture, OCR, arrêt brutal et navigateur."""

import http.client
import json
import os
import re
import shutil
import time
from datetime import datetime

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
        page.get_by_role("button", name="Passer cette étape").click()  # la messagerie
        page.get_by_role("radio", name="À la demande").click()
        suite.click()
        page.get_by_role("button", name="+ Montant TTC").click()
        page.locator(".exemple strong", has_text="248,40€.pdf").wait_for()
        page.get_by_role("button", name="Ouvrir Tiroir").click()
        page.get_by_role("heading", name="2 nouveaux documents dans le dossier d’entrée").wait_for()
        page.get_by_role("button", name="Analyser maintenant").click()
        page.locator(".compteur[aria-label='1 à vérifier']").wait_for(timeout=20000)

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


def test_categories_regles_et_formats_dans_le_navigateur():
    """Word, Excel et e-mail rangés ; une catégorie créée, remplie par glisser-déposer, renommée puis supprimée ; une règle de nom."""
    from bureautique import docx, msg, xlsx

    with service(APPDATA="") as (d, i, p), fenetre(i) as page:
        preparer(d, i)
        e, sortie = d / "entree", d / "sortie"
        contrat = docx(["# CONTRAT DE MAINTENANCE", "Entre Ascenseurs Imaginaires SAS, d'une part, et Société Modèle", "Fait à Ville, le 3 février 2026"])
        (e / "a.docx").write_bytes(contrat)
        (e / "ventes.xlsx").write_bytes(xlsx([["Client", "Montant"], ["Atelier Fictif", 1250.5]], "Ventes"))
        (e / "Horaires.msg").write_bytes(msg("Changement d'horaires", "Garage Modèle", "contact@garage.example", "Bonjour, ouverture à 10 h.", datetime(2026, 12, 5, 14, 30)))
        for f in e.iterdir():
            os.utime(f, (time.time() - 60,) * 2)
        api(i, "POST", "/api/analyser", {})
        attendre(lambda: api(i, "GET", "/api/etat")["compte"]["classe"] == 3)
        assert (sortie / "Contrats/2026/2026-02-03_Contrat_Ascenseurs-Imaginaires-SAS.docx").exists()

        page.reload()
        page.get_by_role("link", name="Documents").click()
        page.get_by_role("tab", name="Tableaux").wait_for()
        page.get_by_role("button", name="Catégorie", exact=True).click()
        page.get_by_role("textbox", name="Nom").fill("Vie du local")
        page.keyboard.press("Enter")
        page.get_by_role("tab", name="Vies du local").wait_for()
        page.get_by_role("tab", name="Tout").click()
        page.locator(".table-ligne", has_text="Garage Modèle").drag_to(page.get_by_role("tab", name="Vies du local"))
        attendre(lambda: list(sortie.glob("Vies du local/2026/*.msg")))
        page.get_by_label(re.compile("Choisir .*Ascenseurs-Imaginaires")).check()
        page.get_by_label("Déplacer vers").select_option("vie-du-local")
        attendre(lambda: len(list(sortie.glob("Vies du local/2026/*"))) == 2)
        page.get_by_role("tab", name="Vies du local").click()
        page.get_by_role("button", name="Renommer").click()
        page.get_by_role("textbox", name="Nom").fill("Immeuble")
        page.keyboard.press("Enter")
        attendre(lambda: len(list(sortie.glob("Immeubles/2026/*_Immeuble_*"))) == 2 and not (sortie / "Vies du local").exists())
        page.get_by_role("button", name="Supprimer la catégorie…").click()
        page.get_by_label("Déplacer ses documents vers").select_option("contrat")
        page.get_by_role("button", name="Supprimer la catégorie", exact=True).click()
        attendre(lambda: len(list(sortie.glob("Contrats/2026/*"))) == 2)
        page.locator(".table-lien").first.click()
        page.locator(".feuille img").first.wait_for()
        page.get_by_text("Aperçu simplifié").wait_for()

        page.goto(page.url.split("#")[0] + "#/reglages/regles")
        (e / "plan 1.dwg").write_bytes(b"plan" * 40)
        os.utime(e / "plan 1.dwg", (time.time() - 60,) * 2)
        page.get_by_role("button", name="Nouvelle règle").click()
        page.get_by_label("Son nom").fill("Plans")
        page.get_by_label("Extension").fill("dwg")
        page.get_by_text("1 fichier en attente").wait_for()
        page.get_by_role("radio", name="Nom propre à cette règle").click()
        page.get_by_label("Dossier à ajouter").fill("Atelier")
        page.keyboard.press("Enter")
        page.get_by_role("button", name="+ Nom d’origine").click()
        page.get_by_role("button", name="Enregistrer la règle").click()
        page.get_by_text(".dwg : nom choisi par la règle").wait_for()
        api(i, "POST", "/api/analyser", {})
        attendre(lambda: list(sortie.rglob("Atelier/*_plan-1.dwg")))

        page.get_by_role("tab", name="Messagerie").click()
        page.get_by_role("heading", name="Votre messagerie").wait_for()
        assert page.erreurs == [] and page.exterieur == []


def test_noms_e_mails_heures_et_transfert_des_reglages(tmp_path):
    """Les deux noms d'un fichier, la pendule, le calendrier, les filtres d'e-mails expliqués, et les réglages donnés à un collègue."""
    from bureautique import docx

    boite = tmp_path / "Thunderbird"
    (boite / "Profiles/essai/Mail").mkdir(parents=True)
    (boite / "profiles.ini").write_text("[Profile0]\nPath=Profiles/essai\nIsRelative=1\nDefault=1\n", "utf-8")
    fichier = tmp_path / "reglages.json"
    with service(APPDATA=str(tmp_path)) as (d, i, p), fenetre(i, 924, 580) as page:
        preparer(d, i)
        (d / "entree/scan 7.docx").write_bytes(docx(["# CONTRAT DE MAINTENANCE", "Entre Ascenseurs Imaginaires SAS, d'une part, et Société Modèle", "Fait à Ville, le 3 février 2026"]))
        os.utime(d / "entree/scan 7.docx", (time.time() - 60,) * 2)
        api(i, "POST", "/api/analyser", {})
        attendre(lambda: api(i, "GET", "/api/etat")["compte"]["classe"] == 1)
        page.reload()

        # le nouveau nom d'abord, l'ancien d'un clic
        page.get_by_role("link", name="Documents").click()
        page.locator(".table-ligne", has_text="2026-02-03_Contrat_Ascenseurs-Imaginaires-SAS.docx").wait_for()
        page.get_by_role("radio", name="Noms d’origine").click()
        page.locator(".table-ligne", has_text="scan 7.docx").wait_for()
        page.get_by_role("radio", name="Nouveaux noms").click()

        # une date choisie sur le calendrier
        page.locator(".table-lien").first.click()
        page.get_by_role("button", name="Date du document : choisir").click()
        assert page.locator(".calendrier:popover-open").count() == 1 and page.locator(".volet-temps:visible").count() == 1
        page.get_by_role("button", name="Mois suivant").click()
        page.get_by_role("button", name="dimanche 15 mars 2026").click()
        assert page.locator("input[type=date]").first.input_value() == "2026-03-15"

        # une heure choisie sur la pendule, toujours entière à l'écran ; sur un ordinateur lent, aucun des choix rapprochés ne se perd
        page.goto(page.url.split("#")[0] + "#/reglages/dossiers")
        page.evaluate("""() => { const f = window.fetch; window.vite = f
            window.fetch = async (u, o) => { if (o?.method === 'PUT') await new Promise((r) => setTimeout(r, 1500)); return f(u, o) } }""")
        page.get_by_role("radio", name="Chaque semaine").click()
        page.get_by_role("radio", name="Mercredi").click()
        page.get_by_role("button", name="Heure de passage : choisir").click()
        cadran = page.locator(".pendule-cadran").bounding_box()
        assert cadran["y"] >= 0 and cadran["y"] + cadran["height"] <= 580
        page.get_by_role("radio", name="Matin").click()
        page.mouse.click(cadran["x"] + cadran["width"] * 0.86, cadran["y"] + cadran["height"] / 2)  # 3 h
        page.mouse.click(cadran["x"] + cadran["width"] / 2, cadran["y"] + cadran["height"] * 0.86)  # 30 min
        page.get_by_role("button", name="OK").click()
        attendre(lambda: api(i, "GET", "/api/etat")["reglages"]["frequence"] == {"mode": "semaine", "heure": "03:30", "jour": 2})
        page.evaluate("() => { window.fetch = window.vite }")

        # les e-mails : le titre seulement, avec un motif compris grâce à l'aide
        page.get_by_role("tab", name="Messagerie").click()
        page.locator("li", has_text="Thunderbird").get_by_role("button", name="Connecter").click()
        page.get_by_role("button", name="Comment ça marche ?").click()
        page.get_by_role("status").get_by_text("Cet e-mail est pris.").wait_for()
        page.get_by_label("Vous recevez un e-mail intitulé").fill("Bonnes vacances")
        page.get_by_text("Cet e-mail n’est pas pris.").wait_for()
        for exemple in page.locator(".exemples-motifs button").all():  # chaque exemple de l'aide dit vrai
            exemple.click()
            page.locator(".verdict.oui").wait_for()
        page.get_by_label("Vous écrivez dans Tiroir").fill("facture(")
        page.locator(".verdict.non").wait_for()
        page.get_by_role("button", name="J’ai compris").click()
        page.get_by_role("radio", name="Les titres").click()
        assert page.get_by_label("Adresse de l’expéditeur").count() == 0
        page.get_by_label("Titre contenant").fill("^(facture|devis)")
        page.locator(".filtre").get_by_label("Motif").check()
        page.get_by_role("button", name="Enregistrer", exact=True).click()
        m = attendre(lambda: (r := api(i, "GET", "/api/messagerie")["reglages"])["filtres"] and r)
        assert m["surveiller"] == "titres" and m["filtres"] == [{"expediteur": "", "titre": "^(facture|devis)", "motif": True}]

        page.get_by_role("tab", name="Cet ordinateur").click()
        with page.expect_download() as envoi:
            page.get_by_role("link", name="Enregistrer dans un fichier").click()
        envoi.value.save_as(fichier)
        assert page.erreurs == [] and page.exterieur == []

    with service(APPDATA="") as (d, i, p), fenetre(i) as page:  # le collègue, au premier lancement
        page.get_by_label("Fichier de réglages").set_input_files(str(fichier))
        page.get_by_role("heading", name="Charger ces réglages ?").wait_for()
        page.get_by_text("Chaque mercredi à 03:30").wait_for()
        page.get_by_role("button", name="Charger", exact=True).click()
        page.get_by_text("Réglages chargés.").wait_for()
        suite = page.get_by_role("button", name="Continuer")
        page.get_by_label("Dossier d’entrée").fill(str(d / "entree"))
        suite.click()
        page.get_by_label("Dossier de sortie").fill(str(d / "sortie"))
        suite.click()
        page.get_by_role("button", name="Passer cette étape").click()  # la messagerie
        assert page.get_by_role("radio", name="Mercredi").is_checked() and page.locator("input[type=time]").input_value() == "03:30"
        suite.click()
        page.get_by_role("button", name="Ouvrir Tiroir").click()
        page.get_by_role("link", name="Documents").wait_for()
        r = api(i, "GET", "/api/etat")["reglages"]
        assert r["frequence"]["heure"] == "03:30" and r["messagerie"]["filtres"][0]["titre"] == "^(facture|devis)" and not r["messagerie"]["actif"]
        assert r["entree"] == str(d / "entree")
        assert page.erreurs == [] and page.exterieur == []


def test_premier_lancement_relie_la_messagerie(tmp_path):
    """Relier sa messagerie dès le début, choisir les e-mails avec l'aide, et pouvoir passer chaque étape."""
    boite = tmp_path / "Thunderbird"
    (boite / "Profiles/essai/Mail").mkdir(parents=True)
    (boite / "profiles.ini").write_text("[Profile0]\nPath=Profiles/essai\nIsRelative=1\nDefault=1\n", "utf-8")
    with service(APPDATA=str(tmp_path)) as (d, i, p), fenetre(i, 1040, 640) as page:
        api(i, "PUT", "/api/reglages", {"entree": str(d / "entree"), "sortie": str(d / "sortie")})
        page.reload()
        passer, suite = page.get_by_role("button", name="Passer cette étape"), page.get_by_role("button", name="Continuer")
        page.get_by_label("Dossier d’entrée").fill("n'importe quoi")
        passer.click()  # ce qui était écrit est oublié
        passer.click()
        page.get_by_role("heading", name="Prendre aussi vos e-mails ?").wait_for()
        assert suite.count() == 0
        page.locator("li", has_text="Thunderbird").get_by_role("button", name="Connecter").click()

        # une fois reliée : ses e-mails, déjà réglés sur les titres les plus courants, avec la même aide que dans les réglages
        titre = page.get_by_label("Titre contenant")
        titre.wait_for()
        assert titre.input_value() == "facture, devis" and passer.count() == 0
        page.get_by_role("button", name="Comment ça marche ?").click()
        page.locator(".verdict.oui").wait_for()
        page.get_by_role("button", name="J’ai compris").click()
        page.get_by_role("radio", name="Les deux").click()
        page.get_by_label("Adresse de l’expéditeur").fill("@assureur.fr")
        titre.fill("^échéance")
        page.locator(".filtre").get_by_label("Motif").check()
        suite.click()
        page.get_by_role("heading", name="À quel rythme ?").wait_for()
        m = api(i, "GET", "/api/messagerie")["reglages"]
        assert m["actif"] and m["client"] == "thunderbird" and m["surveiller"] == "deux"
        assert m["filtres"] == [{"expediteur": "@assureur.fr", "titre": "^échéance", "motif": True}]

        page.get_by_role("button", name="Retour").click()  # rien n'est perdu en revenant
        assert titre.input_value() == "^échéance"
        suite.click()
        page.get_by_role("radio", name="À la demande").click()
        passer.click()
        page.get_by_role("button", name="+ Montant TTC").click()
        passer.click()
        page.locator(".temoin.messagerie", has_text="Thunderbird").wait_for()
        r = api(i, "GET", "/api/etat")["reglages"]
        assert r["pret"] and r["entree"] == str(d / "entree") and r["frequence"]["mode"] == "continu" and "ttc" not in json.dumps(r["modele"])
        assert page.erreurs == [] and page.exterieur == []


def test_plusieurs_dossiers_d_entree_dans_le_navigateur(tmp_path):
    """Un deuxième dossier d'entrée, avec sa propre sortie : ajouté, analysé seul, puis retiré."""
    from bureautique import docx

    def poser(f, titre):
        f.write_bytes(docx([titre, "Entre Ascenseurs Imaginaires SAS, d'une part, et Société Modèle", "Fait à Ville, le 3 février 2026"]))
        os.utime(f, (time.time() - 60,) * 2)

    with service() as (d, i, p), fenetre(i, 1100, 700) as page:
        preparer(d, i)
        (d / "atelier").mkdir()
        page.goto(page.url.split("#")[0] + "#/reglages/dossiers")
        page.get_by_role("button", name="Ajouter un dossier d’entrée").click()
        ajout = page.get_by_role("group", name="Nouveau dossier d’entrée")
        ajout.get_by_role("textbox", name="Nouveau dossier d’entrée").fill(str(d / "sortie" / "dedans"))
        ajout.get_by_role("button", name="Ajouter").click()
        page.get_by_text("doit être en dehors du dossier de sortie").wait_for()  # refusé, la saisie reste
        ajout.get_by_role("textbox", name="Nouveau dossier d’entrée").fill(str(d / "atelier"))
        ajout.get_by_label("Son dossier de sortie").fill(str(d / "classement atelier"))
        ajout.get_by_role("button", name="Ajouter").click()
        atelier = page.get_by_role("group", name="Dossier atelier")
        atelier.wait_for()
        assert api(i, "GET", "/api/etat")["reglages"]["autres"] == [{"entree": str(d / "atelier"), "sortie": str(d / "classement atelier")}]

        # les deux dossiers sont proposés à l'analyse, avec ce qui les attend
        poser(d / "entree/a.docx", "# CONTRAT DE MAINTENANCE"), poser(d / "atelier/b.docx", "# CONTRAT DE LOCATION")
        page.get_by_role("button", name="Choisir où analyser").click()
        page.locator(".menu-ligne", has_text="atelier").get_by_text("1 nouveau fichier").wait_for()
        page.locator(".menu-ligne button", has_text="atelier").first.click()
        attendre(lambda: list((d / "classement atelier").glob("Contrats/2026/*.docx")))
        assert not list((d / "sortie").rglob("*.docx"))
        page.goto(page.url.split("#")[0] + "#/")
        page.get_by_role("button", name="Ouvrir un dossier d’entrée").click()  # une petite liste : rien ne s'ouvre au hasard
        assert page.locator(".lieux:popover-open button").all_inner_texts() == ["entree", "atelier"]
        page.keyboard.press("Escape")
        page.locator(".ligne-doc, .liste a, .liste button").first.click()
        page.locator(".futur-nom").get_by_text("classement atelier › Contrats › 2026").wait_for()
        page.get_by_text("dans le dossier « atelier »").wait_for()

        page.goto(page.url.split("#")[0] + "#/reglages/dossiers")
        page.get_by_role("group", name="Dossier atelier").get_by_role("button", name="Ne plus regarder ce dossier").click()
        page.get_by_text("Tiroir ne regarde plus « atelier ».").wait_for()
        attendre(lambda: api(i, "GET", "/api/etat")["reglages"]["autres"] == [])
        assert list((d / "classement atelier").glob("Contrats/2026/*.docx")) and (d / "atelier/b.docx").exists()
        assert page.exterieur == []
