; KnowLens per-user installer (unsigned; sign in release pipeline).
Unicode true
!include "MUI2.nsh"

!define APPNAME "KnowLens"
!define APPEXE "KnowLens.exe"
!define VERSION "0.3.0"
!define SOURCE "..\dist\KnowLens"
!define OUT "..\dist\KnowLens-Setup-${VERSION}.exe"

Name "${APPNAME}"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\KnowLens"
InstallDirRegKey HKCU "Software\KnowLens" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APPEXE}"
!define MUI_FINISHPAGE_RUN_TEXT "启动 KnowLens"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

Section "KnowLens" SecMain
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*.*"
  WriteRegStr HKCU "Software\KnowLens" "InstallDir" "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\KnowLens"
  CreateShortCut "$SMPROGRAMS\KnowLens\KnowLens.lnk" "$INSTDIR\${APPEXE}"
  CreateShortCut "$SMPROGRAMS\KnowLens\卸载.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\KnowLens.lnk" "$INSTDIR\${APPEXE}"
  ; knowlens:// deep links (single instance forwards to the running window)
  WriteRegStr HKCU "Software\Classes\knowlens" "" "URL:KnowLens Protocol"
  WriteRegStr HKCU "Software\Classes\knowlens" "URL Protocol" ""
  WriteRegStr HKCU "Software\Classes\knowlens\DefaultIcon" "" "$INSTDIR\${APPEXE},0"
  WriteRegStr HKCU "Software\Classes\knowlens\shell\open\command" "" '"$INSTDIR\${APPEXE}" "%1"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KnowLens" "DisplayName" "KnowLens"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KnowLens" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KnowLens" "DisplayIcon" "$INSTDIR\${APPEXE}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KnowLens" "UninstallString" "$INSTDIR\Uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\KnowLens.lnk"
  RMDir /r "$SMPROGRAMS\KnowLens"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "Software\KnowLens"
  DeleteRegKey HKCU "Software\Classes\knowlens"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KnowLens"
SectionEnd
