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

## Organisation du code

| Dossier | Contenu |
|---|---|
| `interface/` | Interface React et TypeScript (Vite) |
| `tiroir/` | Service local en Python : lecture, règles, rangement, IA, serveur |
| `tiroir/web/` | Interface compilée, servie par le service |
| `installeur/` | Fabrication du fichier d'installation (PyInstaller et NSIS) |
| `scripts/` | Exemples fictifs, mesure de qualité, installation du moteur |
| `tests/` | Essais automatiques |

Trois processus au plus, pour ne garder en mémoire que l'utile :

- le **service**, toujours présent si une fréquence est choisie ;
- la **lecture** (PDF et OCR), arrêtée après 20 s sans travail ;
- le **moteur d'IA**, démarré à la demande et arrêté après 2 min sans question (réglable).

Le service n'écoute que sur `127.0.0.1` et exige une clé renouvelée à chaque démarrage. Les données sont dans `%LOCALAPPDATA%\Tiroir`.

## Développer

Avec Python 3.14 et Node.js : lancer `Installer-dev.cmd`, puis `Tiroir.cmd` pour ouvrir l'application.

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests               # le parcours complet utilise Edge
.venv\Scripts\python scripts\evaluer.py            # qualité de lecture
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
- Essayé sur des documents fictifs uniquement, jamais sur de l'écriture manuscrite.
- Essayé sous Windows 11 uniquement.
