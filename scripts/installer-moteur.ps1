# Installe le moteur d'IA llama.cpp (licence MIT) dans le dossier « moteur ».
# Seule étape qui demande Internet. Ensuite, tout fonctionne hors ligne.
#   -Carte : version Vulkan, qui utilise aussi la puce ou la carte graphique
param([switch]$Carte, [string]$Destination = (Join-Path $PSScriptRoot '..\moteur'))
$ErrorActionPreference = 'Stop'
$version = 'b13812'
if ($Carte) { $nom = "llama-$version-bin-win-vulkan-x64.zip"; $attendue = 'a4a2ee6046c8ddab423a899805f8bc7ccd0789a5918518572b51f2bc59ee2b40' }
else { $nom = "llama-$version-bin-win-cpu-x64.zip"; $attendue = '5fb0f8e5a6bb51305d41cb6134ab5c3512fd0af3c67894575e1f287dbbddd351' }
$zip = Join-Path ([IO.Path]::GetTempPath()) $nom
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Invoke-WebRequest "https://github.com/ggml-org/llama.cpp/releases/download/$version/$nom" -OutFile $zip -UseBasicParsing
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $attendue) { Remove-Item $zip; throw 'Fichier altéré : installation annulée.' }
New-Item -ItemType Directory -Force $Destination | Out-Null
Expand-Archive $zip -DestinationPath $Destination -Force
Remove-Item $zip
# seul le serveur est utile : on retire les autres outils
Get-ChildItem $Destination -Recurse -Filter '*.exe' | Where-Object Name -ne 'llama-server.exe' | Remove-Item
"Moteur installé dans $((Resolve-Path $Destination).Path)"
