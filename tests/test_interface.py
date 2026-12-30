"""L'interface avec beaucoup de documents, dans un vrai navigateur."""

from navigateur import fenetre, service
from test_reel import api, attendre, preparer


def remplir(d, combien):
    """Des documents déjà rangés, écrits directement dans la base : les lire un par un serait trop long pour un essai."""
    from tiroir.base import Base

    base = Base(d / "donnees" / "tiroir.db")
    with base.transaction():
        for n in range(combien):
            mois, nom = n % 24, f"Fournisseur {n % 30:02}"
            base.indexer(base.ajouter(
                empreinte=f"e{n}", origine=f"scan_{n:04}.pdf", chemin=f"scan_{n:04}.pdf", source="dossier", statut="classe", type="facture" if n % 3 else "courrier", suivi="payee" if n % 3 else None,
                date_document=f"{2026 - mois // 12}-{12 - mois % 12:02}-15", emetteur=nom if n % 10 else None, numero=f"F-{n:04}", total_ttc=100.0 if n % 3 else None, texte=f"document {n}"))
    base.fermer()


def test_beaucoup_de_documents_et_plusieurs_conversations():
    with service() as (d, i, p):
        preparer(d, i)
        remplir(d, 260)
        with fenetre(i) as page:
            # recherche rapide : Échap la referme sans casser la page
            page.locator(".depot").wait_for()
            page.keyboard.press("Control+k")
            page.get_by_role("combobox", name="Rechercher partout").fill("F-0007")
            page.get_by_role("option", name="Fournisseur 07").wait_for()
            page.keyboard.press("Escape")
            page.get_by_role("dialog").wait_for(state="detached")

            # pages, puis retour au même endroit après avoir ouvert un document
            page.get_by_role("link", name="Documents", exact=True).click()
            page.locator(".table-ligne").nth(49).wait_for()
            page.get_by_role("button", name="Page 2").click()
            page.get_by_role("button", name="Page 3").click()
            page.get_by_text("101 à 150 sur 260").wait_for()
            page.locator(".table-lien").nth(30).click()
            page.get_by_role("heading", name="Le fichier").wait_for()
            page.go_back()
            page.get_by_text("101 à 150 sur 260").wait_for()
            attendre(lambda: page.evaluate("scrollY") > 300, 5)

            # tout choisir, au-delà de la page
            page.evaluate("scrollTo(0, 0)")
            page.get_by_label("Tout choisir dans cette page").check()
            page.get_by_role("button", name="Choisir les 260 de la liste").click()
            page.get_by_text("260 documents choisis").wait_for()
            page.get_by_role("button", name="Ne plus rien choisir").click()

            # dossiers : par expéditeur, sans expéditeur, puis par mois
            page.get_by_role("radio", name="Dossiers").click()
            assert page.locator(".dossier").first.inner_text().startswith("Fournisseur")
            page.get_by_role("button", name="Sans expéditeur").click()
            page.get_by_text("26 documents", exact=False).first.wait_for()
            page.get_by_role("button", name="Tous les dossiers").click()
            page.get_by_role("radio", name="Par mois").click()
            page.get_by_role("button", name="Décembre").first.click()
            page.get_by_role("heading", name="Décembre 2026").wait_for()
            assert api(i, "GET", "/api/etat")["reglages"]["affichage"] == "dossiers"

            # clair ou sombre, gardé par le service
            page.get_by_role("button", name="Mode sombre").click()
            page.get_by_role("button", name="Mode clair").wait_for()
            attendre(lambda: api(i, "GET", "/api/etat")["reglages"]["theme"] == "sombre")
            page.reload()
            assert page.evaluate("document.documentElement.dataset.theme") == "sombre"

            # deux conversations ouvertes, chacune avec ses messages
            page.get_by_role("link", name="Assistant").click()
            question = page.locator(".conversation:not([hidden]) textarea")
            question.fill("Combien de factures en 2026 ?")
            question.press("Enter")
            page.locator(".message.assistant:visible", has_text="factures").wait_for()
            page.get_by_role("button", name="Nouvelle conversation", exact=True).click()
            page.get_by_role("heading", name="Que cherchez-vous ?").wait_for()
            question.fill("Combien de courriers en 2026 ?")
            question.press("Enter")
            page.locator(".message.assistant:visible", has_text="courriers").wait_for()
            onglets = page.locator(".conversations-ouvertes [role=tab]")
            assert onglets.count() == 2 and page.locator(".message.assistant:visible").count() == 1
            onglets.first.click()
            page.locator(".message.user:visible", has_text="factures").wait_for()
            page.get_by_role("link", name="Accueil").click()
            page.get_by_role("link", name="Assistant").click()
            assert onglets.count() == 2
            page.get_by_role("button", name="Fermer « Combien de factures en 2026 ? »").click()
            page.locator(".message.user:visible", has_text="courriers").wait_for()
            assert len(api(i, "GET", "/api/conversations")) == 2  # fermer un onglet ne supprime rien

            # analyse à la main : le résultat est dit
            page.get_by_role("button", name="Analyser maintenant").click()
            page.get_by_text("Rien de nouveau.").wait_for()
            page.get_by_role("button", name="Choisir où analyser").click()
            page.get_by_role("button", name="Un autre dossier…").wait_for()
            assert page.erreurs == [] and page.exterieur == []


def test_de_la_reponse_a_la_liste_et_resume_sur_la_fiche():
    with service() as (d, i, p):
        preparer(d, i)
        remplir(d, 60)
        from tiroir.base import Base

        base = Base(d / "donnees" / "tiroir.db")
        base.changer(8, resume="Nettoyage des bureaux et papier A4.")
        base.fermer()
        with fenetre(i) as page:
            page.get_by_role("link", name="Assistant", exact=True).click()
            page.get_by_label("Votre question").fill("Combien de courriers ai-je ?")
            page.keyboard.press("Enter")
            page.locator(".message.assistant strong", has_text="20").first.wait_for()
            page.get_by_role("button", name="Voir les 20 documents").click()

            # la liste montre exactement les documents comptés, puis tous
            page.get_by_text("Les documents de la réponse à « Combien de courriers ai-je ? »").wait_for()
            page.get_by_text("20 documents", exact=False).first.wait_for()
            assert page.locator(".table-ligne").count() == 20
            page.get_by_role("button", name="Tout afficher").click()
            page.get_by_text("60 documents", exact=False).first.wait_for()

            # le résumé d'un document cité s'affiche au survol, sur le document comme sur son nom dans le texte
            page.get_by_role("link", name="Assistant", exact=True).click()
            page.get_by_label("Votre question").fill("Comment s'appelle maintenant scan_0007.pdf ?")
            page.keyboard.press("Enter")
            bulle = page.get_by_role("tooltip")
            for cite in (page.locator(".source", has_text="scan_0007.pdf").last, page.locator(".lien-doc", has_text="scan_0007.pdf").last):
                cite.hover()
                bulle.get_by_text("Nettoyage des bureaux et papier A4.").wait_for()
                page.keyboard.press("Escape")
                bulle.wait_for(state="detached")
                page.mouse.move(2, 2)
            page.locator(".lien-doc", has_text="scan_0007.pdf").last.click()
            page.wait_for_url("**/#/document/8")
            assert bulle.count() == 0

            # sans IA connectée, un résumé déjà écrit reste lisible, mais ne se refait pas
            page.evaluate("location.hash = '/document/8'")
            page.get_by_role("heading", name="Résumé").wait_for()
            page.get_by_text("Nettoyage des bureaux et papier A4.").wait_for()
            assert page.get_by_role("button", name="Refaire").count() == 0
            page.evaluate("location.hash = '/document/9'")
            page.get_by_text("scan_0008.pdf").first.wait_for()
            assert page.get_by_role("heading", name="Résumé").count() == 0
            assert not page.erreurs
