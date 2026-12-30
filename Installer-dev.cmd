@echo off
rem Installe Tiroir dans ce dossier. Internet n'est utile que pendant cette etape.
cd /d "%~dp0"
py -3 --version >nul 2>&1
if errorlevel 1 (
  echo Python est introuvable. Installez-le depuis python.org, puis relancez ce fichier.
  if not "%~1"=="/auto" pause
  exit /b 1
)
echo 1/3 Installation de l'application...
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo L'installation a echoue. Verifiez la connexion Internet, puis relancez ce fichier.
  if not "%~1"=="/auto" pause
  exit /b 1
)
echo 2/3 Installation du moteur d'IA local...
if not exist "moteur\llama-server.exe" powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\installer-moteur.ps1"
if errorlevel 1 echo Le moteur d'IA n'a pas pu etre installe. Tiroir fonctionne quand meme, sans IA.
echo 3/3 Preparation de la recherche par le sens (120 Mo)...
if not exist "vecteurs\reseau.onnx" (
  ".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check onnx
  ".venv\Scripts\python.exe" scripts\preparer_vecteurs.py
)
if errorlevel 1 echo La recherche par le sens n'a pas pu etre preparee. Tiroir cherche quand meme par mots.
echo Termine. Double-cliquez sur Tiroir.cmd pour ouvrir l'application.
if not "%~1"=="/auto" pause
exit /b 0
