# Tiroir

[![Tests](../../actions/workflows/tests.yml/badge.svg?branch=main)](../../actions/workflows/tests.yml)

Application Windows qui lit les courriers scannés, devis, factures et autres documents, leur donne un nom clair et range une copie au bon endroit. Tout se passe sur l'ordinateur : aucun document ne part en ligne, et les originaux ne sont jamais modifiés.

![Page d'accueil de Tiroir, avec des documents fictifs](docs/accueil.png)

## Installer

1. Télécharger `Tiroir-Installation-….exe` depuis les [versions](../../releases/latest).
2. Double-cliquer dessus. Ni Python ni mot de passe administrateur ne sont nécessaires.
3. Choisir un modèle d'IA, ou continuer sans IA. L'installateur mesure l'ordinateur, coche le modèle adapté, avertit pour les autres et grise ceux qui ne peuvent pas fonctionner.

![Choix du modèle d'IA dans l'installateur](docs/installation-ia.png)

Le modèle choisi est téléchargé une seule fois, à la première ouverture de Tiroir. Pour se passer d'Internet, placer le fichier `.gguf` à côté du fichier d'installation, par exemple sur une clé USB.

| | Minimum, sans IA | Avec l'IA locale |
|---|---|---|
| Windows | 10 ou 11, 64 bits | 10 ou 11, 64 bits |
| Processeur | 2 cœurs, avec SSE4.2 (Intel depuis 2009 environ, AMD depuis 2011 environ) | 4 cœurs |
| Mémoire | 4 Go | 4 Go avec le modèle « Minimal », 8 Go pour les autres |
| Disque | 1 Go, plus les copies rangées | 4 Go, plus les copies rangées |

Aucune carte graphique n'est nécessaire : le moteur d'IA livré utilise seulement le processeur. Mesure sans IA, sur un PC récent limité à 2 cœurs : 3,6 s pour un scan, 0,5 s pour un PDF, 650 Mo de mémoire au plus fort, fenêtre comprise.

Le fichier n'est pas encore signé : Windows peut afficher « Windows a protégé votre ordinateur ». Dans ce cas, choisir « Informations complémentaires », puis « Exécuter quand même ».

**Mettre à jour** : depuis la version 0.4.0, Tiroir le propose à son ouverture, avec la liste de ce qui change. On choisit « Mettre à jour maintenant » ou « Plus tard » : il le propose de nouveau le lendemain. Le bouton « Chercher une mise à jour » se trouve dans Réglages > Cet ordinateur. Tiroir se ferme, se remplace, se rouvre et montre ce qui a changé. Les réglages, l'historique et les documents sont conservés. Si la mise à jour échoue, l'ancienne version est remise en place.

![Tiroir propose une mise à jour](docs/mise-a-jour.png)

Avant la 0.4.0, ou sans Internet : ouvrir le nouveau fichier d'installation par-dessus la version installée.

**Désinstaller** : Paramètres de Windows > Applications > Tiroir. Les documents rangés et les originaux restent à leur place. Une case permet d'effacer aussi les réglages, l'historique et les modèles d'IA.

## Ce qui passe par Internet

Aucun document, aucun réglage et aucune question ne quitte l'ordinateur. Tiroir va seulement chercher :

| Quoi | Où | Quand |
|---|---|---|
| La liste des versions | `api.github.com` | À l'ouverture de la fenêtre, au plus une fois par heure (réglable), et avec le bouton |
| La mise à jour | `github.com` | Si l'utilisateur l'accepte |
| Un modèle d'IA | `huggingface.co` | Si l'utilisateur en choisit un |

Ces sites voient l'adresse IP de l'ordinateur, comme pour toute page web, et le nom « Tiroir ». Chaque fichier reçu est comparé à son empreinte SHA-256 avant d'être utilisé : celle que GitHub annonce pour une mise à jour, celle inscrite dans Tiroir pour un modèle.

## Dossiers

Tiroir regarde autant de dossiers d'entrée que voulu (100 au plus), chacun avec son dossier de sortie : Réglages > Dossiers.

Le **dossier de sortie principal** reçoit tous les fichiers glissés dans Tiroir et ceux reçus par e-mail. Au départ, c'est le dossier de sortie choisi au premier lancement. Si on le change, les dossiers d'entrée qui s'en servaient suivent.

| Situation | Ce que fait Tiroir |
|---|---|
| Plusieurs entrées vers la même sortie | Permis |
| Un dossier d'entrée dans un autre | Ses fichiers sont pris une seule fois et suivent sa propre sortie |
| Un dossier d'entrée dans un dossier de sortie | Refusé : Tiroir reprendrait ses propres copies |
| Le même fichier dans deux dossiers d'entrée | Copié une seule fois, signalé comme doublon |
| Dossier introuvable (disque débranché, réseau coupé) | Signalé, les autres sont lus quand même |
| Dossier retiré de la liste | Rien n'est supprimé. Ses documents gardent leur sortie, même corrigés plus tard |

La fréquence, le modèle de nom et les règles valent pour tous les dossiers.

## Alertes

Tiroir peut **veiller en arrière-plan** : il démarre avec Windows, sans fenêtre, et surveille les dossiers et la messagerie. Son icône est près de l'heure, souvent derrière la flèche « ^ » de Windows 11 ; un clic droit permet d'analyser tout de suite, de voir l'état de la messagerie ou de l'arrêter. C'est proposé au premier lancement, puis dans Réglages > Alertes. Mesuré au repos : 24 Mo de mémoire, aucune activité du processeur en 20 secondes.

| Alerte Windows | Quand |
|---|---|
| Nouveau devis, nouvelle facture | Dès que le document est lu. Une seule alerte pour tout ce qui arrive ensemble, avec l'expéditeur, le montant et l'échéance |
| Facture à payer | Une fois par facture, 7 jours avant l'échéance (réglable de 3 à 30) |
| Messagerie fermée ou qui ne répond plus, dossier introuvable | Après 5 minutes, puis toutes les 4 heures tant que ce n'est pas réparé |
| Outlook ou Thunderbird présent, mais jamais connecté à Tiroir | Une fois par jour |

Un clic sur l'alerte ouvre le document ou le réglage concerné. Rien ne s'affiche quand la session est verrouillée ou que personne n'est devant l'ordinateur : l'alerte attend. Elle attend aussi pendant « Ne pas déranger », qui la ferait disparaître : Tiroir réessaie toutes les demi-heures. Chaque genre se coupe séparément. Dans la fenêtre, les nouveaux devis et factures restent sur l'accueil jusqu'à ce qu'ils aient été vus, et l'état de la messagerie est toujours affiché en bas à gauche.

Si les notifications de Windows sont coupées, Tiroir le signale et ouvre le bon réglage. Il ne le change jamais lui-même.

## Documents lus

| Genre | Formats |
|---|---|
| Scans et PDF | `.pdf`, `.png`, `.jpg`, `.tif`, `.bmp`, `.webp` |
| Texte | `.docx`, `.doc`, `.odt`, `.rtf`, `.txt`, `.md`, `.html` |
| Tableaux | `.xlsx`, `.ods`, `.csv`, `.tsv` |
| Présentations | `.pptx`, `.odp` |
| E-mails | `.eml`, `.msg`, avec leurs pièces jointes |

Ni Word, ni Excel, ni Outlook ne sont nécessaires. Les autres fichiers restent dans le dossier d'entrée, sauf si une règle dit quoi en faire.

**Catégories.** Courriers, devis et factures sont là au départ. Les autres (contrats, comptes rendus, attestations…) apparaissent avec leur onglet dès qu'un document en a besoin : Tiroir reconnaît le titre d'une trentaine de genres courants, et l'IA nomme la catégorie des documents sans titre clair. L'utilisateur peut créer, renommer ou supprimer une catégorie, et déplacer un ou plusieurs documents, par exemple en les faisant glisser sur un onglet. La copie rangée, la recherche et l'assistant suivent aussitôt.

**Règles** (Réglages > Règles). Une règle reconnaît des fichiers à leur nom, à leur extension, à un mot de leur contenu ou à leur catégorie. Elle peut leur donner leur propre nom, leur propre dossier et leur propre catégorie. Elle s'applique dès l'arrivée du fichier ou à son propre rythme. Un exemple s'affiche avant l'enregistrement.

## Messagerie

Tiroir prend les documents reçus par e-mail. Il propose de relier la messagerie dès le premier lancement, et tout se règle ensuite dans Réglages > Messagerie. Il surveille les adresses, les titres, ou les deux :

| On écrit | Tiroir prend |
|---|---|
| `compta@fournisseur.fr`, `@assureur.fr` | Une adresse précise, ou toutes celles d'un domaine |
| `facture, devis` | Un titre qui contient un de ces mots |
| `^facture`, `2026$`, `@(assureur\|banque)\.fr$` | Ce que décrit le motif (expression régulière), si la case « Motif » est cochée |

Les majuscules et les accents ne comptent pas. Le bouton « Comment ça marche ? » explique les motifs avec des exemples à essayer. Un motif qui pourrait bloquer la recherche est refusé.

| Messagerie | Fonctionnement |
|---|---|
| Outlook classique | Lu quand Outlook est ouvert |
| Thunderbird | Lu même quand il est fermé |
| Nouvel Outlook | Aucun programme de l'ordinateur ne peut le lire. Faire glisser l'e-mail jusqu'au dossier d'entrée |

Tiroir lit ce que la messagerie a déjà reçu sur l'ordinateur : pas de mot de passe, pas de connexion à un serveur. Aucun e-mail n'est marqué comme lu, déplacé ou supprimé. Un e-mail placé dans un dossier de messagerie nommé « Tiroir » est toujours pris.

## IA locale (facultative)

Tiroir lit et range les documents courants sans IA. Une IA sert aux documents inhabituels et aux questions libres de l'assistant. Le modèle n'occupe la mémoire que lorsqu'il travaille.

Modèles proposés à l'installation, puis dans Réglages > IA locale :

| Modèle | Paramètres | Mémoire utilisée | Réponse | Réponse et complément | Bonnes réponses (sur 49) | dont ignorance avouée (sur 14) | Champs lus correctement (sur 194) |
|---|---|---|---|---|---|---|---|
| Minimal, Qwen 3.5 | 0,8 milliard | 1,3 Go | 14 s | pas de complément | 33 | 6 | 179 |
| Léger, Qwen 3.5 | 2 milliards | 1,8 Go | 14 s | 16 s | 38 | 10 | 182 |
| Équilibré, Ministral 3 | 3 milliards | 2,8 Go | 33 s | 39 s | 44 | 13 | 184 |
| Rapide, Gemma 4 E2B | 4,6 milliards | 3,7 Go | 10 s | 10 s | 41 | 12 | 186 |

Tous sont sous licence Apache 2.0. Durées mesurées sur 4 cœurs lents d'un PC récent, dont 3 utilisés, sans carte graphique, chargement compris. Les 49 questions portent sur des documents fictifs : 35 dont la réponse est dans les documents ou dans une note, et 14 sans réponse, où le modèle doit avouer qu'il ne sait pas. Les autres fois, il a répondu quand même. Chaque note est la moyenne de trois passages, jugés automatiquement ; d'un passage à l'autre, elle varie de un ou deux points. Un écart de trois points ou moins entre deux modèles n'est pas significatif : dans ce cas, le plus rapide est conseillé. Le modèle minimal se trompe trop pour développer : ses réponses restent courtes. Les champs sont lus sur 27 documents d'exemple, sans l'aide des règles de Tiroir.

Sous 8 Go de mémoire, Tiroir conseille « Minimal » : c'est le seul qui y soit à l'aise. Essai sur une machine Windows bloquée à 4 Go et deux cœurs : 7 documents lus en 9 s, première réponse en 20 s, la suivante en 10 s, et au moins 0,9 Go resté libre. Avec 0,6 Go pris par d'autres logiciels, les durées sont les mêmes. Un vieux processeur sera plus lent ; s'il l'est trop, Tiroir conseille de se passer d'IA.

Pour nommer la catégorie de 10 documents sans titre clair, avec `scripts/evaluer_categories.py` : Ministral 3 3B en trouve 10, Qwen3.5 2B en trouve 8. Qwen3.5 0.8B se trompe trop : avec lui, Tiroir ne crée pas de catégorie et demande de vérifier. La consigne donnée à l'IA a été réglée sur ces mêmes 10 documents fictifs : sur de vrais documents, le résultat sera sans doute moins bon.

Pour les refaire : `scripts/evaluer_ia.py`. Tiroir déduit la durée sur un autre ordinateur d'un court calcul d'essai. C'est une estimation : elle n'a pas encore été comparée à des mesures sur d'autres ordinateurs.

Autres sources possibles :

- un fichier `.gguf` copié dans le dossier des modèles (Réglages > IA locale > Dossier des modèles) ;
- Ollama, s'il est déjà installé ;
- un fichier d'installation fabriqué avec un modèle.

Sans choix de l'utilisateur, Tiroir se connecte au plus capable des modèles présents que l'ordinateur fait tourner sans peine.

## Transférer les réglages

Réglages > Cet ordinateur > « Enregistrer dans un fichier » crée un fichier `.json`, à charger sur un autre ordinateur, y compris au premier lancement.

| Dans le fichier | Pas dans le fichier |
|---|---|
| Nom des fichiers et rangement, règles, catégories créées, filtres d'e-mails, noms de l'utilisateur, fréquence, alertes, réponses de l'assistant, affichage | Documents, conversations, dossiers d'entrée et de sortie, modèle d'IA, messagerie connectée |

Avant de charger, Tiroir montre ce que contient le fichier et chaque partie peut être décochée. Règles, catégories, noms et filtres s'ajoutent à ceux qui existent ; le reste est remplacé. Le contenu est contrôlé comme une saisie : un fichier abîmé ou piégé est refusé en entier (`tiroir/partage.py`).

## Assistant

Tout texte lu est découpé en passages, gardés dans la base de l'utilisateur avec leur page et leur place exacte. Une question est comparée aux passages par ses mots et par son sens. Sans modèle d'IA, l'assistant montre les passages trouvés ; avec, il rédige une réponse à partir de ces seuls passages.

Les comptes, les totaux, les retards, les dates de réception et les emplacements sont toujours calculés à partir de la base, jamais par l'IA (`tiroir/recit.py`). Chaque réponse indique le fichier, la page, le jour et l'heure de réception, et un bouton ouvre la liste de tous les documents comptés.

| Demande | Réponse |
|---|---|
| « Combien de factures ai-je ? » | Tiroir compte et détaille ; l'IA dit ensuite de quoi parlent ces documents |
| « Lesquelles sont en retard ? », « Et en décembre ? », « Résume la deuxième » | Reprend la réponse précédente |
| « Que dois-je payer en premier ? », « Mes dépenses par mois », « Fais-moi le point » | Calculée par Tiroir, sans IA |
| « Résume-moi les courriers de la mairie » | Résumés déjà écrits, ou lecture du document par l'IA |
| « Que dit mon bail sur le préavis ? » | L'IA lit les passages trouvés, répond et cite le fichier |

**Résumés.** Après la lecture, l'IA locale écrit deux ou trois phrases sur chaque document (`tiroir/resumes.py`), une seule fois. Le résumé rejoint les passages : une question peut retrouver le document par lui. Les nouveaux documents sont résumés à leur arrivée ; les anciens, ou un arrivage de plus de 20 documents, quand l'ordinateur ne sert pas depuis trois minutes et qu'il est branché. Une question posée à l'assistant passe toujours avant.

**Noms des fichiers.** Le nom d'origine et le nouveau sont gardés avec les passages. L'assistant cite le nouveau, et répond aussi à « Comment s'appelle maintenant scan_0042.pdf ? » ou « Quel était l'ancien nom de… ? ».

**Garde-fous.** Un petit modèle se trompe parfois de chiffre. Une phrase de résumé dont un nombre ou une date n'est pas dans le document est retirée. À côté d'un compte exact, l'IA n'a le droit de parler que du contenu : ses phrases sur les montants, les paiements ou les retards ne sont pas affichées. Dans une réponse libre, un montant ou une date absents des documents sont signalés.

Les conversations sont gardées elles aussi, avec leur titre, leur sujet, leur date et leur heure. Elles servent aux réponses suivantes :

- « Retiens que le copieur est au bureau 12 » garde une note, que l'assistant ressort au bon moment ;
- « De quoi avons-nous parlé hier ? », « Qu'est-ce que je t'avais demandé sur le bail ? » retrouvent les échanges ;
- l'IA reçoit au plus deux notes ou échanges passés, avec leur date et à part des documents, qui font foi. Les anciens totaux et les réponses vides ne lui sont jamais transmis ;
- une conversation supprimée est oubliée aussitôt.

La recherche par le sens utilise [bekko-embedding-v1-a8m](https://huggingface.co/hotchpotch/bekko-embedding-v1-a8m) (licence MIT), réduit à l'alphabet latin par `scripts/preparer_vecteurs.py`. Mesure sur 43 documents fictifs, avec `scripts/evaluer_recherche.py` :

| Questions | Bon document parmi les 5 premiers | Sans ce modèle, par mots seulement |
|---|---|---|
| Avec les mots du document (19) | 19 | 19 |
| Avec d'autres mots, jeu de réglage (25) | 20 | 6 |
| Avec d'autres mots, jeu de contrôle (17) | 16 | 10 |

Pour 8 questions sans réponse dans les documents, il a répondu « rien trouvé » 3 fois, montré des passages avec réserve 3 fois et sans réserve 2 fois.

## Organisation du code

| Dossier | Contenu |
|---|---|
| `interface/` | Interface React et TypeScript (Vite) |
| `tiroir/` | Service local en Python : lecture, règles, rangement, IA, serveur |
| `tiroir/web/` | Interface compilée, servie par le service |
| `installeur/` | Fabrication du fichier d'installation (PyInstaller et NSIS) |
| `scripts/` | Exemples fictifs, mesures de qualité, préparation du moteur et du modèle de recherche |
| `tests/` | Essais automatiques |

Trois processus au plus, pour ne garder en mémoire que l'utile :

- le **service**, qui reste présent s'il veille en arrière-plan et s'arrête sinon avec la fenêtre, une fois tout lu ;
- la **lecture** (PDF, OCR et recherche par le sens), arrêtée après 20 s sans travail ;
- le **moteur d'IA**, démarré à la demande et arrêté après 2 min sans question (réglable).

Le service n'écoute que sur `127.0.0.1` et exige une clé renouvelée à chaque démarrage. Les données sont dans `%LOCALAPPDATA%\Tiroir`.

## Développer

Avec Python 3.14 et Node.js : lancer `Installer-dev.cmd`, puis `Tiroir.cmd` pour ouvrir l'application.

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests               # le parcours complet utilise Edge
.venv\Scripts\python scripts\evaluer.py            # qualité de lecture
.venv\Scripts\python scripts\evaluer_recherche.py  # qualité de l'assistant
.venv\Scripts\python scripts\evaluer_categories.py MODELE.gguf  # choix de la catégorie
.venv\Scripts\python scripts\evaluer.py exemples\pieges --ia ollama:MODELE
.venv\Scripts\python scripts\evaluer_ia.py qualite MODELE.gguf   # comparer des modèles d'IA

cd interface
npm install
npm test
npm run build                                      # compile vers tiroir\web
```

`scripts\creer_exemples.py` et `scripts\creer_pieges.py` recréent les documents d'exemple. Ils sont tous fictifs.

## Modifier et publier

| Branche | Rôle | Règles |
|---|---|---|
| `develop` | Développement de tous les jours | Les contrôles tournent à chaque envoi. Elle ne peut être ni effacée ni réécrite |
| `main` | Prête pour la production | Pas d'écriture directe : seulement une demande de fusion (pull request) dont les trois contrôles réussissent |
| étiquette `vX.Y.Z` | Version pour les utilisateurs | Prise sur `main`, puis publiée à la main |

Les contrôles sont dans `.github/workflows/tests.yml` :

| Contrôle | Contenu |
|---|---|
| `interface` | Types, essais et compilation de l'interface ; `tiroir/web` doit être à jour |
| `service` | Lecture, règles, assistant, mises à jour, et parcours complet dans Edge |
| `installateur` | Vraie installation, mise à jour manuelle puis automatique, retour à l'ancienne version, désinstallation |

```powershell
git switch develop
# modifier, essayer, enregistrer
git push                                          # les contrôles tournent sur GitHub

# quand c'est prêt pour la production
gh pr create --base main --head develop --fill
gh pr merge develop --merge --auto                # fusionne dès que les contrôles réussissent
```

Pour publier une version :

1. Changer le numéro dans `tiroir/__init__.py` et compléter `CHANGELOG.md`, dans des mots que l'utilisateur comprend : Tiroir les lui affiche. Correction seule : 0.4.0 devient 0.4.1. Nouvelle fonction : 0.5.0.
2. Si les tables de `tiroir/base.py` changent, ajouter la conversion dans `EVOLUTIONS`. Une sauvegarde de la base est faite avant chaque conversion.
3. Fusionner `develop` dans `main`, puis `git fetch`, `git tag vX.Y.Z origin/main` et `git push origin vX.Y.Z`.
4. GitHub refait les contrôles, fabrique l'installateur et prépare un brouillon dans les [versions](../../releases). L'essayer.
5. Publier le brouillon. **À partir de là, Tiroir le propose à tous les utilisateurs** à partir de la 0.4.0.

Fabriquer l'installateur sur son ordinateur : `powershell -ExecutionPolicy Bypass -File installeur\construire.ps1`. Avec un modèle d'IA inclus : ajouter `-Modele chemin\modele.gguf` (1,8 Go au plus). Essayer l'installation : `construire.ps1 -SansInstallateur -Essai 0.0.1`, puis `$env:TIROIR_INSTALLEUR = "1"; .venv\Scripts\python -m pytest tests\test_installeur.py`.

## Limites connues

- Le nouvel Outlook et les messageries consultées dans un navigateur ne sont pas lus : on dépose l'e-mail enregistré.
- La lecture de Thunderbird a été essayée sur des boîtes fictives, pas encore sur une vraie boîte.
- Outlook doit être ouvert pour que ses e-mails soient lus. Tiroir rappelle quand il est fermé, mais ne l'ouvre pas tout seul.
- L'aperçu des fichiers de bureau est simplifié : il montre le texte et les tableaux, pas la mise en page.
- Les fichiers protégés par un mot de passe ne sont pas lus.
- Un seul utilisateur par installation.
- La recherche par le sens peut manquer un passage dont les mots sont très éloignés de la question, et montrer des passages sans rapport quand la réponse n'existe pas.
- La date du fichier est celle que donne Windows : une copie ou un téléchargement peut l'avoir changée.
- Essayé sur des documents fictifs uniquement, jamais sur de l'écriture manuscrite.
- Essayé sous Windows 11, et sous Windows Server par les tests automatiques.
