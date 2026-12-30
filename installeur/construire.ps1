# Fabrique installeur\Tiroir-Installation-<version>.exe
#   Le numéro de version se change dans tiroir\__init__.py.
#   -Modele fichier.gguf : livre l'IA avec l'application (moins de 1,8 Go, limite de NSIS). Tiroir s'y connecte seul.
#   -SansInterface : ne recompile pas l'interface React
#   -SansInstallateur : s'arrête au programme, suffisant pour tests\test_installeur.py
#   -Essai 0.0.1 : fabrique aussi une fausse version précédente (construction\essai), pour essayer la mise à jour automatique
param([string]$Modele, [switch]$SansInterface, [switch]$SansInstallateur, [string]$Essai, [string]$Version)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$ici = $PSScriptRoot; $racine = Split-Path $ici
$travail = Join-Path $ici 'construction'; $source = Join-Path $travail 'Tiroir'
$python = Join-Path $racine '.venv\Scripts\python.exe'
function Test-Etape($nom) { if ($LASTEXITCODE) { throw "Échec : $nom" } }

if (-not $Version) { $Version = [regex]::Match((Get-Content "$racine\tiroir\__init__.py" -Raw), '__version__ = "([\d.]+)"').Groups[1].Value }
if (-not (Test-Path "$racine\moteur\llama-server.exe")) { & "$racine\scripts\installer-moteur.ps1" }
if (-not (Test-Path "$racine\vecteurs\reseau.onnx")) { & $python "$racine\scripts\preparer_vecteurs.py"; Test-Etape 'modèle de recherche' }

# NSIS (licence libre zlib), téléchargé une seule fois et vérifié
$nsis = Join-Path $travail 'nsis\nsis-3.13\makensis.exe'
if (-not (Test-Path $nsis)) {
  New-Item -ItemType Directory -Force "$travail\nsis" | Out-Null
  $zip = "$travail\nsis\nsis.zip"; $ProgressPreference = 'SilentlyContinue'
  Invoke-WebRequest 'https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip' -OutFile $zip -UseBasicParsing -UserAgent 'curl/8'
  if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne 'ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8') { Remove-Item $zip; throw 'NSIS : fichier altéré.' }
  Expand-Archive $zip "$travail\nsis" -Force; Remove-Item $zip
}

if (-not $SansInterface) {
  '1/4 Interface'; Push-Location "$racine\interface"
  try { if (-not (Test-Path node_modules)) { npm.cmd ci --silent }; npm.cmd run build --silent | Out-Null; Test-Etape 'interface' } finally { Pop-Location }
}
'2/4 Programme'
& $python -m PyInstaller --noconfirm --log-level ERROR --workpath "$travail\pyinstaller" --distpath $travail "$ici\tiroir.spec"; Test-Etape 'PyInstaller'
if ($Essai) {
  $env:TIROIR_VERSION_ESSAI = $Essai
  try { & $python -m PyInstaller --noconfirm --log-level ERROR --workpath "$travail\pyinstaller-essai" --distpath "$travail\essai" "$ici\tiroir.spec"; Test-Etape 'PyInstaller, version d''essai' }
  finally { Remove-Item Env:TIROIR_VERSION_ESSAI }
}
'3/4 Moteur, recherche, licences et contrôle'
Copy-Item "$racine\moteur" "$source\moteur" -Recurse
Copy-Item "$racine\vecteurs" "$source\vecteurs" -Recurse
# bibliothèques Visual C++ : le moteur en a besoin et elles manquent sur certains PC
'msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll' | ForEach-Object { Copy-Item "$source\_internal\$_" "$source\moteur\$_" }
& $python "$ici\licences.py" "$source\LICENCES.txt"; Test-Etape 'licences'
& $python "$ici\verifier_dll.py" "$source\_internal" "$source\moteur"; Test-Etape 'il manque des bibliothèques'
if ($SansInstallateur) { "Programme : $source"; return }
'4/4 Installateur'
$options = @(); $suffixe = ''
if ($Modele) {
  $Modele = (Resolve-Path $Modele).Path
  if ((Get-Item $Modele).Length -gt 1.8GB) { throw 'Modèle trop gros pour un seul fichier d''installation (1,8 Go au plus).' }
  $options += "/DMODELE=$Modele"; $suffixe = '-avec-IA'
}
$sortie = Join-Path $ici "Tiroir-Installation-$Version$suffixe.exe"
& $nsis /V2 /WX /INPUTCHARSET UTF8 "/DVERSION=$Version" "/DSOURCE=$source" "/DSORTIE=$sortie" @options "$ici\tiroir.nsi"; Test-Etape 'NSIS'
'{0} : {1:N0} Mo' -f $sortie, ((Get-Item $sortie).Length / 1MB)
"SHA-256 : $((Get-FileHash $sortie -Algorithm SHA256).Hash)"
