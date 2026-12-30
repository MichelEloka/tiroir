# Tiroir

[![Tests](../../actions/workflows/tests.yml/badge.svg?branch=main)](../../actions/workflows/tests.yml)

Application Windows qui lit les courriers scannés, devis et factures, leur donne un nom clair et range une copie au bon endroit. Tout se passe sur l'ordinateur : aucun document ne part en ligne, et les originaux ne sont jamais modifiés.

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
| Mémoire | 4 Go | 8 Go |
| Disque | 1 Go, plus les copies rangées | 4 Go, plus les copies rangées |

Aucune carte graphique n'est nécessaire. Mesure sans IA, sur un PC récent limité à 2 cœurs : 3,6 s pour un scan, 0,5 s pour un PDF, 650 Mo de mémoire au plus fort, fenêtre comprise.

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

## IA locale (facultative)

Tiroir lit et range les documents courants sans IA. Une IA sert aux documents inhabituels et aux questions libres de l'assistant. Le modèle n'occupe la mémoire que lorsqu'il travaille.

Modèles proposés à l'installation, puis dans Réglages > IA locale :

| Modèle | Mémoire utilisée | Réponse complète | Bonnes réponses (sur 49) | Champs lus correctement (sur 194) |
|---|---|---|---|---|
| Minimal, Qwen3.5 0.8B | 1,3 Go | 15 s | 31, il invente parfois | 160 |
| Léger, Qwen3.5 2B | 1,8 Go | 13 s | 37, il invente parfois | 183 |
| Équilibré, Ministral 3 3B | 2,8 Go | 29 s | 46 | 184 |
| Rapide, Gemma 4 E2B | 3,7 Go | 11 s | 43 | 185 |

Tous sont sous licence Apache 2.0. Durées mesurées sur 4 cœurs lents d'un PC récent, dont 3 utilisés, sans carte graphique, chargement compris. Les 49 questions portent sur des documents fictifs : 35 dont la réponse est dans les documents ou dans une note, et 14 sans réponse, où le modèle doit avouer qu'il ne sait pas. Les réponses à ces 14 questions ont été relues à la main. Un écart de deux ou trois points n'est pas significatif : dans ce cas, le plus rapide est conseillé. Les champs sont lus sur 27 documents d'exemple, sans l'aide des règles de Tiroir.

Pour les refaire : `scripts/evaluer_ia.py`. Tiroir déduit la durée sur un autre ordinateur d'un court calcul d'essai. C'est une estimation : elle n'a pas encore été comparée à des mesures sur d'autres ordinateurs.

Autres sources possibles :

- un fichier `.gguf` copié dans le dossier des modèles (Réglages > IA locale > Dossier des modèles) ;
- Ollama, s'il est déjà installé ;
- un fichier d'installation fabriqué avec un modèle.

Sans choix de l'utilisateur, Tiroir se connecte au plus capable des modèles présents que l'ordinateur fait tourner sans peine.

## Assistant

Tout texte lu est découpé en passages, gardés dans la base de l'utilisateur avec leur page et leur place exacte. Une question est comparée aux passages par ses mots et par son sens. Sans modèle d'IA, l'assistant montre les passages trouvés ; avec, il rédige une réponse à partir de ces seuls passages.

Les totaux, les dates de réception et les emplacements sont toujours calculés à partir de la base, jamais par l'IA. Chaque réponse indique le fichier, la page, le jour et l'heure de réception.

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

- le **service**, toujours présent si une fréquence est choisie ;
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

- Pas de connexion à une boîte mail : on dépose les pièces jointes ou les e-mails enregistrés en `.eml`. Le format `.msg` d'Outlook n'est pas lu.
- Un seul utilisateur par installation.
- La recherche par le sens peut manquer un passage dont les mots sont très éloignés de la question, et montrer des passages sans rapport quand la réponse n'existe pas.
- La date du fichier est celle que donne Windows : une copie ou un téléchargement peut l'avoir changée.
- Essayé sur des documents fictifs uniquement, jamais sur de l'écriture manuscrite.
- Essayé sous Windows 11, et sous Windows Server par les tests automatiques.
