# Tiroir

Application Windows qui lit les courriers scannés, devis et factures, leur donne un nom clair et range une copie au bon endroit. Tout se passe sur l'ordinateur : aucun document ne part en ligne, et les originaux ne sont jamais modifiés.

![Page d'accueil de Tiroir, avec des documents fictifs](docs/accueil.png)

## Installer

1. Télécharger `Tiroir-Installation-….exe` depuis les [versions](../../releases/latest).
2. Double-cliquer dessus. Ni Internet, ni Python, ni mot de passe administrateur ne sont nécessaires.

Il faut Windows 10 ou 11 en 64 bits. Le fichier n'est pas encore signé : Windows peut afficher « Windows a protégé votre ordinateur ». Dans ce cas, choisir « Informations complémentaires », puis « Exécuter quand même ».

**Mettre à jour** : ouvrir le nouveau fichier d'installation. Les réglages, l'historique et les documents sont conservés. Si la mise à jour échoue, l'ancienne version est remise en place.

**Désinstaller** : Paramètres de Windows > Applications > Tiroir. Les documents rangés et les originaux restent à leur place. Une case permet d'effacer aussi les réglages, l'historique et les modèles d'IA.

## IA locale (facultative)

Tiroir lit et range les documents courants sans IA. Une IA sert aux documents inhabituels et aux questions libres de l'assistant. Il n'y a rien à régler : Tiroir cherche les modèles présents, retient le plus capable que l'ordinateur fait tourner sans peine et s'y connecte. Le modèle n'occupe la mémoire que lorsqu'il travaille.

Le moteur (llama.cpp) est livré. Le modèle vient de l'une de ces sources :

- le fichier d'installation, s'il a été fabriqué avec un modèle ;
- un fichier `.gguf` copié dans le dossier des modèles (Réglages > IA locale > Dossier des modèles) ;
- Ollama, s'il est déjà installé.

## Assistant

Tout texte lu est découpé en passages, gardés dans la base de l'utilisateur avec leur page et leur place exacte. Une question est comparée aux passages par ses mots et par son sens. Sans modèle d'IA, l'assistant montre les passages trouvés ; avec, il rédige une réponse à partir de ces seuls passages.

Les totaux, les dates de réception et les emplacements sont toujours calculés à partir de la base, jamais par l'IA. Chaque réponse indique le fichier, la page, le jour et l'heure de réception.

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
