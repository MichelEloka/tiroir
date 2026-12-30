# Versions

Les numéros suivent le [versionnage sémantique](https://semver.org/lang/fr/).

## 0.2.0 — 30 décembre 2026

- L'IA locale se connecte seule : Tiroir retient le modèle le plus capable que l'ordinateur fait tourner sans peine, et en prend un plus petit si la mémoire manque.
- Un modèle ajouté plus tard est détecté et connecté sans réglage. On peut toujours choisir soi-même ou couper l'IA.
- L'installateur peut contenir le modèle d'IA (`construire.ps1 -Modele`).
- Mise à jour depuis la 0.1.0 : un modèle choisi à la main ou une IA coupée exprès ne changent pas.

## 0.1.0 — 30 décembre 2026

Première version.

- Lecture des PDF, scans, photos et e-mails `.eml` ; reconnaissance du texte sur l'ordinateur ; lecture directe des factures électroniques Factur-X.
- Renommage et rangement d'une copie selon un modèle réglable, à la demande ou à heure fixe.
- Page « À vérifier » pour les documents douteux, avec la valeur surlignée dans le document.
- Recherche, doublons, annulation, échéances, suivi des factures et des devis, tableau de bord, export Excel.
- Assistant avec import de documents, et IA locale facultative.
- Installateur, mise à jour par-dessus et désinstallateur, sans droits administrateur.
