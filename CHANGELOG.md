# Versions

Les numéros suivent le [versionnage sémantique](https://semver.org/lang/fr/). Tiroir affiche ces lignes à l'utilisateur avant et après chaque mise à jour : elles doivent être écrites pour lui. Une ligne qui commence par « Correction : » est montrée à part.

## 0.8.1 — 30 décembre 2026

- Sur un ordinateur de moins de 8 Go de mémoire, Tiroir conseille maintenant le plus petit modèle d'IA, « Minimal », au lieu de s'en passer. Il se trompe plus souvent que les autres : vérifiez toujours le document montré.
- Le réglage de la carte graphique n'apparaît plus quand il ne sert à rien : l'IA livrée avec Tiroir utilise seulement le processeur.

## 0.8.0 — 30 décembre 2026

- Au premier lancement, Tiroir propose de relier la messagerie de votre ordinateur, Outlook ou Thunderbird, et de choisir les e-mails à prendre. « facture, devis » est déjà écrit, et l'aide montre comment aller plus loin.
- Chaque étape du premier lancement peut être passée : Tiroir garde ce qu'il propose, et tout se change plus tard dans les réglages.
- Dans le menu, un clic sur l'état de votre messagerie ouvre ses réglages : une flèche le montre maintenant.
- Correction : sur un petit écran, ou quand Windows agrandit le texte, la fenêtre s'ouvrait plus grande que l'écran et ses boutons du bas étaient cachés.
- Correction : dans l'installateur, une ligne de la page « IA locale » était coupée.

## 0.7.0 — 30 décembre 2026

- Tiroir vous prévient dans Windows quand un devis ou une facture arrive, avec l'expéditeur, le montant et l'échéance. Un clic sur l'alerte ouvre le document. Ce qui arrive ensemble ne fait qu'une alerte.
- Il vous prévient aussi avant l'échéance d'une facture à payer.
- Les nouveaux devis et factures restent en haut de l'accueil jusqu'à ce que vous les ayez vus.
- Tiroir peut veiller en arrière-plan : il démarre avec Windows, sans fenêtre, et surveille vos dossiers et votre messagerie. Son icône reste près de l'heure. Un clic droit permet d'analyser tout de suite ou de l'arrêter.
- Le menu montre en permanence si Outlook ou Thunderbird est connecté. S'il ne l'est pas, s'il est fermé ou si un dossier devient introuvable, Windows vous le rappelle, même fenêtre fermée.
- Nouveau dossier de sortie principal : tous les fichiers que vous glissez dans Tiroir y sont rangés. Il se change dans Réglages > Dossiers.
- Chaque alerte se règle ou se coupe dans Réglages > Alertes, où un bouton permet d'en essayer une.

## 0.6.0 — 30 décembre 2026

- L'assistant répond avec des phrases : combien de documents, de qui, ce qu'il reste à payer, et de quoi ils parlent. Les chiffres sont toujours calculés par Tiroir, jamais par l'IA.
- Un clic sur un fichier cité dans une réponse l'ouvre.
- Il suit la conversation : « et en décembre ? », « lesquelles sont en retard ? », « résume la deuxième ». Un bouton ouvre la liste des documents dont il parle.
- Il comprend « mes dépenses par mois », « ma facture la plus élevée », « que dois-je payer en premier ? », « quels courriers parlent de travaux ? ».
- Avec l'IA locale, chaque document reçoit un court résumé, affiché sur sa fiche et au survol des documents cités par l'assistant, qui s'en sert aussi pour ses recherches. À arrêter si besoin dans Réglages > IA locale.
- Plusieurs conversations restent ouvertes à la fois, une par onglet.
- Autant de dossiers d'entrée que vous voulez, chacun avec son dossier de sortie : Réglages > Dossiers et fréquence.
- Nouveau bouton « Analyser maintenant » : vos dossiers, votre messagerie ou un autre dossier, tout de suite.
- Quand les documents sont nombreux : pages, liste serrée, dossiers par expéditeur ou par mois, et recherche rapide avec Ctrl + K.
- La liste montre les nouveaux noms ou les noms d'origine, au choix. L'assistant connaît les deux : « comment s'appelle maintenant scan_0042.pdf ? ».
- Un clic sur le nom d'un dossier l'ouvre sur l'ordinateur.
- Messagerie : surveillez les adresses, les titres, ou les deux. Les motifs (« regex ») sont acceptés, et une aide permet de les essayer.
- Les heures se choisissent sur une pendule, les dates sur un calendrier.
- Vos réglages s'enregistrent dans un fichier, à donner à un collègue ou à charger sur un autre ordinateur : Réglages > Cet ordinateur.
- Interface plus lisible, et mode sombre avec le bouton en bas à gauche.
- Correction : si l'IA cite un montant ou une date absents des documents, Tiroir le signale sous sa réponse.

## 0.5.0 — 30 décembre 2026

- Tiroir lit et range aussi les fichiers Word, Excel, PowerPoint, LibreOffice, texte et les e-mails Outlook (.msg), sans que ces logiciels soient installés.
- De nouvelles catégories apparaissent toutes seules, avec leur onglet : contrats, comptes rendus, attestations… Tiroir les crée quand un document en a besoin.
- Vous pouvez aussi créer, renommer ou supprimer une catégorie, et déplacer des documents : cochez-les, ou faites-les glisser sur un onglet. L'assistant et la recherche suivent aussitôt.
- Nouveau, Réglages > Règles : reconnaissez des fichiers à leur nom, leur extension ou leur contenu, et choisissez leur nom, leur dossier, leur catégorie et le moment où ils sont rangés. Une règle peut aussi ranger des fichiers que Tiroir ne sait pas lire, comme des plans.
- Nouveau, Réglages > Messagerie : Tiroir prend les documents reçus dans Outlook classique ou Thunderbird, selon l'expéditeur ou le titre. Rien n'est modifié dans votre messagerie et aucun mot de passe n'est demandé.
- Un e-mail glissé dans un dossier de messagerie nommé « Tiroir » est toujours pris.
- Le tableau de bord montre les documents par catégorie.
- Correction : le bouton « Télécharger » d'un document ne fonctionnait plus depuis la 0.4.0.
- Correction : la date de fin d'un contrat pouvait être prise pour la date du document.

## 0.4.0 — 30 décembre 2026

- Tiroir se met à jour depuis sa propre fenêtre. Quand une version est disponible, il le dit à l'ouverture et vous choisissez : mettre à jour maintenant ou plus tard. Un bouton permet aussi de chercher une mise à jour dans Réglages > Cet ordinateur.
- Après une mise à jour, Tiroir se rouvre seul et montre ce qui a changé. Si elle échoue, l'ancienne version est remise en place et Tiroir l'explique.
- À l'installation, Tiroir mesure votre ordinateur et propose le modèle d'IA qui lui convient. Les autres restent possibles, avec un avertissement clair. Ceux que l'ordinateur ne peut pas faire tourner sont grisés. « Continuer sans IA » est toujours possible.
- La même liste se trouve dans Réglages > IA locale, pour changer de modèle plus tard ou le supprimer.
- Le modèle choisi est téléchargé pendant que vous travaillez. Le téléchargement reprend où il en était après une coupure. Un modèle placé à côté du fichier d'installation est utilisé sans Internet.
- L'IA répond plus vite, sans gêner les autres programmes.
- Correction : les questions contenant « combien », « quelle somme » ou « dois-je » ne cherchaient que dans les factures. La réponse est maintenant trouvée aussi dans un bail, un contrat ou une lettre.
- Correction : les petits modèles d'IA perdaient les centimes des montants.
- Correction : une réponse de l'IA pouvait se répéter sans fin. Elle est maintenant coupée.

## 0.3.0 — 30 décembre 2026

- L'assistant garde en mémoire tous les textes lus, découpés en passages. Il les retrouve par leurs mots et par leur sens, même sans modèle d'IA, et l'IA ne lit plus que les passages utiles.
- Chaque réponse montre sa source : le passage, le fichier, la page, le jour et l'heure de réception. Un clic ouvre le document à cet endroit.
- L'assistant comprend les noms de fichier (« Que dit scan_0042.pdf ? »), les jours, les heures et la provenance (« documents reçus hier à 14 h », « scannés le 3 décembre », « reçus par e-mail »).
- « Quand ai-je reçu… ? » et « Où est rangé… ? » reçoivent une réponse exacte, tirée de la base et non de l'IA.
- Les conversations sont gardées, datées et classées par sujet, avec une page pour les parcourir, y chercher et les supprimer. L'assistant s'en sert pour ses réponses suivantes.
- « Retiens que… » confie une information à l'assistant. « De quoi avons-nous parlé hier ? » retrouve les échanges.
- La fiche d'un document montre les conversations qui l'ont cité.
- Les questions posées avec une version précédente sont conservées, regroupées par jour.
- La date et l'heure du fichier d'origine sont conservées, y compris pour les fichiers déposés dans la fenêtre et les pièces jointes.
- Page Documents : tri par année et par expéditeur, nombre de documents par type, mot trouvé surligné, et passages proches quand aucun document ne contient les mots tapés.
- Fiche d'un document : texte lu, à relire ou à copier, et provenance complète.
- Export Excel : nom d'origine, date de réception et date du fichier.
- Correction : « Ville, le 14 décembre 2026 » n'est plus pris pour un expéditeur.
- Les documents déjà lus par une version précédente sont appris en arrière-plan, sans nouvelle lecture.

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
