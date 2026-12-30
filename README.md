# Tiroir

Application Windows qui lit les courriers scannés, devis et factures, leur donne un nom clair et range une copie au bon endroit. Tout se passe sur l'ordinateur : aucun document ne part en ligne, et les originaux ne sont jamais modifiés.

![Page d'accueil de Tiroir, avec des documents fictifs](docs/accueil.png)

## Installer

1. Télécharger `Tiroir-Installation-….exe` depuis les [versions](../../releases/latest).
2. Double-cliquer dessus. Ni Python ni mot de passe administrateur ne sont nécessaires.
3. Choisir un modèle d'IA, ou continuer sans IA. L'installateur mesure l'ordinateur, coche le modèle adapté, avertit pour les autres et grise ceux qui ne peuvent pas fonctionner.

![Choix du modèle d'IA dans l'installateur](docs/installation-ia.png)

Internet ne sert qu'à télécharger le modèle choisi, une seule fois, à la première ouverture de Tiroir. Pour s'en passer, placer le fichier `.gguf` à côté du fichier d'installation, par exemple sur une clé USB.

| | Minimum, sans IA | Avec l'IA locale |
|---|---|---|
| Windows | 10 ou 11, 64 bits | 10 ou 11, 64 bits |
| Processeur | 2 cœurs, avec SSE4.2 (Intel depuis 2009 environ, AMD depuis 2011 environ) | 4 cœurs |
| Mémoire | 4 Go | 8 Go |
| Disque | 1 Go, plus les copies rangées | 4 Go, plus les copies rangées |

Aucune carte graphique n'est nécessaire. Mesure sans IA, sur un PC récent limité à 2 cœurs : 3,6 s pour un scan, 0,5 s pour un PDF, 650 Mo de mémoire au plus fort, fenêtre comprise.

Le fichier n'est pas encore signé : Windows peut afficher « Windows a protégé votre ordinateur ». Dans ce cas, choisir « Informations complémentaires », puis « Exécuter quand même ».

**Mettre à jour** : ouvrir le nouveau fichier d'installation. Les réglages, l'historique et les documents sont conservés. Si la mise à jour échoue, l'ancienne version est remise en place.

**Désinstaller** : Paramètres de Windows > Applications > Tiroir. Les documents rangés et les originaux restent à leur place. Une case permet d'effacer aussi les réglages, l'historique et les modèles d'IA.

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

## Publier une version

1. Changer le numéro dans `tiroir/__init__.py` et compléter `CHANGELOG.md`.
2. Si les tables de `tiroir/base.py` changent, ajouter la conversion dans `EVOLUTIONS`. Une sauvegarde de la base est faite avant chaque conversion.
3. Fabriquer : `powershell -ExecutionPolicy Bypass -File installeur\construire.ps1`
   Avec un modèle d'IA inclus : ajouter `-Modele chemin\modele.gguf` (1,8 Go au plus).
4. Essayer l'installation, la mise à jour et la désinstallation :
   `$env:TIROIR_INSTALLEUR = "1"; .venv\Scripts\python -m pytest tests\test_installeur.py`
5. Publier : `git tag vX.Y.Z`, `git push --tags`, puis `gh release create vX.Y.Z installeur\Tiroir-Installation-X.Y.Z.exe`

## Limites connues

- Pas de connexion à une boîte mail : on dépose les pièces jointes ou les e-mails enregistrés en `.eml`. Le format `.msg` d'Outlook n'est pas lu.
- Un seul utilisateur par installation.
- La recherche par le sens peut manquer un passage dont les mots sont très éloignés de la question, et montrer des passages sans rapport quand la réponse n'existe pas.
- La date du fichier est celle que donne Windows : une copie ou un téléchargement peut l'avoir changée.
- Essayé sur des documents fictifs uniquement, jamais sur de l'écriture manuscrite.
- Essayé sous Windows 11 uniquement.
