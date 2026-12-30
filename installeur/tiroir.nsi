; Installateur de Tiroir. Construit par construire.ps1, qui fournit VERSION, SOURCE et SORTIE,
; et MODELE si le modèle d'IA est livré avec. RAPIDE sert aux essais : sans compression, et à côté du vrai Tiroir.
;
; Principes :
; - installation pour l'utilisateur seul, donc sans mot de passe administrateur ;
; - la mise à jour se fait par-dessus : l'ancienne version n'est effacée qu'une fois la nouvelle en place ;
; - les données (%LOCALAPPDATA%\Tiroir) ne sont touchées que si l'utilisateur le demande en désinstallant ;
; - les documents rangés ne sont jamais touchés ;
; - l'IA est facultative : Tiroir mesure l'ordinateur (tiroir\catalogue.py) et cette page affiche son conseil.
;   Un modèle placé à côté de ce fichier, ou dans un dossier « modeles », est copié au lieu d'être téléchargé.
;
; /MAJ : lancé par Tiroir lui-même (tiroir\maj.py). Seul l'avancement s'affiche, puis Tiroir se rouvre, dans la nouvelle version ou dans l'ancienne.
; Sans fenêtre : /S, et /D=dossier en dernier. Désinstallation : /S, et /DONNEES pour effacer aussi les réglages.

Unicode true
!ifdef RAPIDE
  !define ID "TiroirEssai"
  SetCompress off
!else
  !define ID "Tiroir"
!ifdef MODELE ; le modèle ne se compresse pas : il lui faut une compression fichier par fichier
  SetCompressor lzma
!else
  SetCompressor /SOLID lzma
!endif
  SetCompressorDictSize 64
!endif
ManifestDPIAware true
ManifestSupportedOS Win10
RequestExecutionLevel user
AllowSkipFiles off
BrandingText "Tiroir ${VERSION}"

!include MUI2.nsh
!include LogicLib.nsh
!include WinVer.nsh
!include x64.nsh
!include WordFunc.nsh
!include FileFunc.nsh
!include nsDialogs.nsh

!define FICHE "Software\Microsoft\Windows\CurrentVersion\Uninstall\${ID}"
!define DEMARRAGE "Software\Microsoft\Windows\CurrentVersion\Run"

Name "Tiroir"
OutFile "${SORTIE}"
InstallDir "$LOCALAPPDATA\Programs\${ID}"
InstallDirRegKey HKCU "${FICHE}" "InstallLocation"

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1036 "ProductName" "Tiroir"
VIAddVersionKey /LANG=1036 "FileDescription" "Installation de Tiroir"
VIAddVersionKey /LANG=1036 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1036 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1036 "LegalCopyright" ""

Var Installee ; version déjà présente, vide si c'est une première installation
Var Maj ; 1 si Tiroir se met à jour lui-même
Var Titre
Var Texte
Var Effacer
Var CaseEffacer
Var Conseil ; fichier écrit par Tiroir : modèles, avis et explications
Var ChoixIa ; numéro dans ce fichier, 0 pour aucun
Var Avertissement
Var Hauteur

; ---------------------------------------------------------------- pages

!define MUI_ICON "..\tiroir\icone.ico"
!define MUI_UNICON "..\tiroir\icone.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "images\laterale.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "images\laterale.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "images\entete.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "images\entete.bmp"
!define MUI_ABORTWARNING

!define MUI_PAGE_CUSTOMFUNCTION_PRE PasserSiMaj
!define MUI_WELCOMEPAGE_TITLE "$Titre"
!define MUI_WELCOMEPAGE_TEXT "$Texte"
!insertmacro MUI_PAGE_WELCOME

!define MUI_PAGE_CUSTOMFUNCTION_PRE PasserSiMiseAJour
!insertmacro MUI_PAGE_DIRECTORY

!insertmacro MUI_PAGE_INSTFILES

Page custom PageIa LireIa

!define MUI_FINISHPAGE_TITLE "Tiroir est prêt"
!define MUI_FINISHPAGE_TEXT "Vous le retrouverez dans le menu Démarrer."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Tiroir.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Ouvrir Tiroir"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Ajouter une icône sur le Bureau"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION IconeBureau
!define MUI_PAGE_CUSTOMFUNCTION_PRE PasserSiMaj
!define MUI_PAGE_CUSTOMFUNCTION_SHOW FinMiseAJour
!insertmacro MUI_PAGE_FINISH

UninstPage custom un.PageConfirmer un.LireConfirmer
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "French"

; ---------------------------------------------------------------- installation

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "Tiroir demande Windows 10 ou 11, en 64 bits." /SD IDOK
    SetErrorLevel 3
    Quit
  ${EndIf}

  ReadRegStr $Installee HKCU "${FICHE}" "DisplayVersion"
  ReadRegStr $0 HKCU "${FICHE}" "InstallLocation"
  ${IfNot} ${FileExists} "$0\Tiroir.exe"
    StrCpy $Installee ""
  ${EndIf}
  StrCpy $Maj 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/MAJ" $1
  ${IfNot} ${Errors}
  ${AndIf} $Installee != ""
    StrCpy $Maj 1
  ${EndIf}

  ${If} $Installee == ""
    StrCpy $Titre "Installer Tiroir"
    StrCpy $Texte "Tiroir lit vos courriers, devis et factures, leur donne un nom clair et range une copie au bon endroit.$\r$\n$\r$\nTout se passe sur cet ordinateur : aucun document n'est envoyé en ligne.$\r$\n$\r$\nL'installation ne demande pas de mot de passe administrateur. Internet ne sert qu'à chercher les mises à jour de Tiroir et, si vous en choisissez un, à recevoir un modèle d'IA."
  ${Else}
    ${VersionCompare} "$Installee" "${VERSION}" $1
    ${If} $1 == 1
      MessageBox MB_ICONINFORMATION "Une version plus récente de Tiroir ($Installee) est déjà installée. Ce fichier contient la version ${VERSION} : rien n'a été changé." /SD IDOK
      SetErrorLevel 2
      Quit
    ${ElseIf} $1 == 0
      StrCpy $Titre "Réparer Tiroir"
      StrCpy $Texte "Tiroir ${VERSION} est déjà installé. Continuer remet en place les fichiers de l'application."
    ${Else}
      StrCpy $Titre "Mettre à jour Tiroir"
      StrCpy $Texte "Tiroir passera de la version $Installee à la version ${VERSION}."
    ${EndIf}
    StrCpy $Texte "$Texte$\r$\n$\r$\nVos réglages, votre historique et vos documents sont conservés. Si Tiroir est ouvert, il sera fermé pendant l'opération."
  ${EndIf}
FunctionEnd

Function PasserSiMaj
  ${If} $Maj == 1
    Abort
  ${EndIf}
FunctionEnd

Function PasserSiMiseAJour
  ${If} $Installee != ""
    Abort ; une mise à jour garde le même dossier
  ${EndIf}
FunctionEnd

Function FinMiseAJour
  ${If} $Installee != ""
    SendMessage $mui.FinishPage.ShowReadme ${BM_SETCHECK} ${BST_UNCHECKED} 0
    ShowWindow $mui.FinishPage.ShowReadme ${SW_HIDE}
  ${EndIf}
FunctionEnd

Function IconeBureau
  CreateShortcut "$DESKTOP\${ID}.lnk" "$INSTDIR\Tiroir.exe"
FunctionEnd

; ---------------------------------------------------------------- choix du modèle d'IA

; Une ligne de la liste : un bouton, puis une explication. ETAT « impossible » : grisé.
!macro LigneIa NUMERO NOM DETAIL ETAT
  StrCpy $9 "$Hauteur" ; « $Hauteuru » serait lu comme une autre variable
  ${NSD_CreateRadioButton} 0 $9u 100% 10u "${NOM}"
  Pop $1
  nsDialogs::SetUserData $1 "${NUMERO}"
  ${If} $Hauteur == 13
    ${NSD_AddStyle} $1 ${WS_GROUP}
  ${EndIf}
  ${NSD_OnClick} $1 ChangerIa
  IntOp $Hauteur $Hauteur + 10
  StrCpy $9 "$Hauteur"
  ${NSD_CreateLabel} 12u $9u 96% 9u "${DETAIL}"
  Pop $2
  SetCtlColors $2 0x5A6A67 transparent
  ${If} "${ETAT}" == "impossible"
    EnableWindow $1 0
    SetCtlColors $2 0x9A9A9A transparent
  ${ElseIf} $ChoixIa == ${NUMERO}
    ${NSD_Check} $1
  ${EndIf}
  IntOp $Hauteur $Hauteur + 11
!macroend

Function PageIa
  ${If} $Maj == 1
    Abort
  ${EndIf}
  ReadINIStr $R9 "$Conseil" "pc" "nombre"
  ReadINIStr $R8 "$Conseil" "pc" "deja"
  ${If} $R9 == ""
    Abort ; la mesure n'a pas abouti : le choix reste possible dans les réglages
  ${EndIf}
  ${If} $Installee != ""
  ${AndIf} $R8 != ""
    Abort ; mise à jour avec une IA déjà en place
  ${EndIf}
  !insertmacro MUI_HEADER_TEXT "IA locale (facultative)" "Elle rédige les réponses de l'assistant et aide sur les documents difficiles."
  nsDialogs::Create 1018
  Pop $0
  ReadINIStr $0 "$Conseil" "pc" "texte"
  ${NSD_CreateLabel} 0 0 100% 10u "$0"
  Pop $0
  ReadINIStr $ChoixIa "$Conseil" "pc" "defaut"
  StrCpy $Hauteur 13
  ${For} $R0 1 $R9
    ReadINIStr $R1 "$Conseil" "$R0" "nom"
    ReadINIStr $R2 "$Conseil" "$R0" "detail"
    ReadINIStr $R3 "$Conseil" "$R0" "etat"
    !insertmacro LigneIa $R0 "$R1" "$R2" "$R3"
  ${Next}
  ${If} $R8 == ""
    StrCpy $R1 "Continuer sans IA"
    ${If} $ChoixIa == 0
      StrCpy $R1 "Continuer sans IA - conseillé pour cet ordinateur"
    ${EndIf}
    !insertmacro LigneIa 0 "$R1" "Tiroir classe, cherche et calcule sans elle. Vous pourrez l'ajouter dans Réglages > IA locale." "possible"
  ${Else}
    !insertmacro LigneIa 0 "Ne rien ajouter" "Tiroir utilisera $R8, déjà présent sur cet ordinateur." "possible"
  ${EndIf}
  IntOp $Hauteur $Hauteur + 2
  StrCpy $9 "$Hauteur"
  ${NSD_CreateLabel} 0 $9u 100% 18u ""
  Pop $Avertissement
  Call AfficherAvertissement
  GetDlgItem $0 $HWNDPARENT 3 ; revenir en arrière relancerait la copie des fichiers
  ShowWindow $0 ${SW_HIDE}
  nsDialogs::Show
FunctionEnd

Function ChangerIa
  Pop $0
  nsDialogs::GetUserData $0
  Pop $ChoixIa
  Call AfficherAvertissement
FunctionEnd

Function AfficherAvertissement
  ReadINIStr $0 "$Conseil" "$ChoixIa" "etat"
  ${If} $0 == "prudence"
    ReadINIStr $0 "$Conseil" "$ChoixIa" "raison"
    SetCtlColors $Avertissement 0xA33A00 transparent
    ${NSD_SetText} $Avertissement "Attention. $0"
  ${ElseIf} $ChoixIa == 0
    ${NSD_SetText} $Avertissement ""
  ${Else}
    SetCtlColors $Avertissement 0x1F2A28 transparent
    ReadINIStr $0 "$Conseil" "$ChoixIa" "raison"
    ${If} $0 == ""
      ${NSD_SetText} $Avertissement "S'il faut le télécharger, Tiroir le fera à son ouverture, pendant que vous travaillez. Vos documents ne quittent jamais cet ordinateur."
    ${Else} ; conseillé faute de mieux : il garde son avertissement
      ${NSD_SetText} $Avertissement "$0 S'il faut le télécharger, Tiroir le fera à son ouverture."
    ${EndIf}
  ${EndIf}
  ShowWindow $Avertissement ${SW_HIDE} ; efface l'ancien texte, le fond étant transparent
  ShowWindow $Avertissement ${SW_SHOW}
FunctionEnd

Function LireIa
  ${If} $ChoixIa != 0
    ReadINIStr $0 "$Conseil" "$ChoixIa" "id"
    ${NSD_SetText} $Avertissement "Préparation du modèle..."
    ExecWait '"$INSTDIR\Tiroir.exe" --role=choisir-ia "$0" "$EXEDIR\."'
  ${EndIf}
FunctionEnd

; Met de côté un élément de l'ancienne version. Échoue s'il est encore utilisé, avant d'avoir rien abîmé.
!macro MettreDeCote NOM
  ${If} ${FileExists} "$INSTDIR\${NOM}"
    ClearErrors
    Rename "$INSTDIR\${NOM}" "$INSTDIR\ancienne-version\${NOM}"
    ${If} ${Errors}
      StrCpy $1 "${NOM}"
    ${EndIf}
  ${EndIf}
!macroend

; Remet l'ancienne version en place si la nouvelle n'a pas pu être copiée.
!macro Remettre NOM
  ${If} ${FileExists} "$INSTDIR\ancienne-version\${NOM}"
    RMDir /r "$INSTDIR\${NOM}"
    Delete "$INSTDIR\${NOM}"
    Rename "$INSTDIR\ancienne-version\${NOM}" "$INSTDIR\${NOM}"
  ${EndIf}
!macroend

Function Restaurer
  !insertmacro Remettre "_internal"
  !insertmacro Remettre "moteur"
  !insertmacro Remettre "vecteurs"
  !insertmacro Remettre "Tiroir.exe"
  RMDir "$INSTDIR\ancienne-version"
FunctionEnd

Section "Tiroir"
  ${If} $Maj == 1
    SetAutoClose true
    BringToFront
  ${EndIf}
  SetOutPath "$INSTDIR"
  Call Restaurer ; une mise à jour précédente a pu être coupée

  ${If} ${FileExists} "$INSTDIR\Tiroir.exe"
    DetailPrint "Fermeture de Tiroir..."
    ExecWait '"$INSTDIR\Tiroir.exe" --role=quitter'
  ${EndIf}

  deCote:
  StrCpy $1 ""
  CreateDirectory "$INSTDIR\ancienne-version"
  !insertmacro MettreDeCote "Tiroir.exe"
  !insertmacro MettreDeCote "_internal"
  !insertmacro MettreDeCote "moteur"
  !insertmacro MettreDeCote "vecteurs"
  ${If} $1 != ""
    Call Restaurer
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Tiroir est encore utilisé. Fermez-le, puis réessayez." /SD IDCANCEL IDRETRY deCote
    SetErrorLevel 4
    ${If} $Maj == 1 ; l'ancienne version se rouvre et explique ce qui s'est passé
      Exec '"$INSTDIR\Tiroir.exe"'
      Quit
    ${EndIf}
    Abort "Installation annulée. Rien n'a été changé."
  ${EndIf}

  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*.*"
!ifdef MODELE
  DetailPrint "Installation de l'IA locale..."
  Delete "$INSTDIR\modeles\*.gguf" ; celui d'une version précédente
  SetOutPath "$INSTDIR\modeles"
  SetCompress off
  File "${MODELE}"
  SetCompress auto
  SetOutPath "$INSTDIR"
!endif
  RMDir /r "$INSTDIR\ancienne-version"

  WriteUninstaller "$INSTDIR\Désinstaller Tiroir.exe"
  CreateShortcut "$SMPROGRAMS\${ID}.lnk" "$INSTDIR\Tiroir.exe"

  ; fiche dans Paramètres > Applications
  WriteRegStr HKCU "${FICHE}" "DisplayName" "Tiroir"
  WriteRegStr HKCU "${FICHE}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${FICHE}" "Publisher" "Tiroir"
  WriteRegStr HKCU "${FICHE}" "DisplayIcon" "$INSTDIR\Tiroir.exe"
  WriteRegStr HKCU "${FICHE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${FICHE}" "UninstallString" '"$INSTDIR\Désinstaller Tiroir.exe"'
  WriteRegStr HKCU "${FICHE}" "QuietUninstallString" '"$INSTDIR\Désinstaller Tiroir.exe" /S'
  WriteRegDWORD HKCU "${FICHE}" "NoModify" 1
  WriteRegDWORD HKCU "${FICHE}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${FICHE}" "EstimatedSize" "$0"

  ; Tiroir démarrait avec Windows : il reprend son travail sans attendre la prochaine session
  ReadRegStr $0 HKCU "${DEMARRAGE}" "${ID}"
  ${If} $0 == '"$INSTDIR\Tiroir.exe" --role=service'
    Exec $0
  ${EndIf}

  ${IfNot} ${Silent}
  ${AndIf} $Maj == 0
    DetailPrint "Mesure de cet ordinateur pour l'IA locale..."
    InitPluginsDir
    StrCpy $Conseil "$PLUGINSDIR\conseil.ini"
    ExecWait '"$INSTDIR\Tiroir.exe" --role=conseil-ia "$Conseil" "$EXEDIR\."'
  ${EndIf}
SectionEnd

Function .onInstSuccess
  ${If} $Maj == 1
    Exec '"$INSTDIR\Tiroir.exe"'
  ${EndIf}
FunctionEnd

Function .onInstFailed ; appelée quand l'utilisateur ferme la fenêtre après un échec
  Call Restaurer
  ${If} $Maj == 1
    Exec '"$INSTDIR\Tiroir.exe"'
  ${EndIf}
FunctionEnd

; ---------------------------------------------------------------- désinstallation

Function un.onInit
  StrCpy $Effacer 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/DONNEES" $1
  ${IfNot} ${Errors}
    StrCpy $Effacer 1
  ${EndIf}
FunctionEnd

Function un.PageConfirmer
  !insertmacro MUI_HEADER_TEXT "Désinstaller Tiroir" "Vos documents restent à leur place."
  nsDialogs::Create 1018
  Pop $0
  ${NSD_CreateLabel} 0 0 100% 36u "L'application va être retirée de cet ordinateur. Les documents rangés et vos originaux ne seront pas touchés."
  Pop $0
  ${NSD_CreateCheckbox} 0 46u 100% 12u "Effacer aussi mes réglages, l'historique et les modèles d'IA"
  Pop $CaseEffacer
  ${If} $Effacer == 1
    ${NSD_Check} $CaseEffacer
  ${EndIf}
  ${NSD_CreateLabel} 12u 60u 95% 24u "Laissez décoché si vous comptez réinstaller Tiroir : vous le retrouverez comme avant."
  Pop $0
  GetDlgItem $0 $HWNDPARENT 1
  SendMessage $0 ${WM_SETTEXT} 0 "STR:Désinstaller"
  nsDialogs::Show
FunctionEnd

Function un.LireConfirmer
  ${NSD_GetState} $CaseEffacer $Effacer
FunctionEnd

Section "Uninstall"
  DetailPrint "Fermeture de Tiroir..."
  ExecWait '"$INSTDIR\Tiroir.exe" --role=quitter --desinstaller'

  ; seulement ce que l'installateur a posé : le dossier choisi peut contenir autre chose
  Delete "$INSTDIR\Tiroir.exe"
  Delete "$INSTDIR\LICENCES.txt"
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\moteur"
  RMDir /r "$INSTDIR\vecteurs"
  Delete "$INSTDIR\modeles\*.gguf"
  RMDir "$INSTDIR\modeles"
  RMDir /r "$INSTDIR\ancienne-version"
  Delete "$INSTDIR\Désinstaller Tiroir.exe"
  RMDir "$INSTDIR"

  Delete "$SMPROGRAMS\${ID}.lnk"
  Delete "$DESKTOP\${ID}.lnk"
  DeleteRegKey HKCU "${FICHE}"

  ${If} $Effacer == 1
    DetailPrint "Effacement des réglages..."
    RMDir /r "$LOCALAPPDATA\${ID}"
  ${EndIf}
SectionEnd
