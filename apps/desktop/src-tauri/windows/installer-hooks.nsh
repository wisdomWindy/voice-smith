; VoiceSmith NSIS installer hooks (Tauri v2 hook macros).

; Close the app before touching any file. With the default close behaviour the
; app keeps living in the tray, which locks voice-smith.exe and makes the file
; copy fail with "Error opening file for writing".
;
; The bundled engine (runtime\python.exe) is a child of the app and survives a
; plain taskkill of the app, so the app also records its pid; stop that tree as
; well instead of guessing by image name and risking other Python installs.
!macro NSIS_HOOK_PREINSTALL
  DetailPrint "VoiceSmith: closing running instances"
  ; nsExec runs console tools with a hidden window; plain ExecWait flashes a
  ; black console window for every taskkill call.
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /IM voice-smith.exe'
  Pop $0
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /IM voicesmith-engine.exe'
  Pop $0

  ClearErrors
  FileOpen $0 "$INSTDIR\data\engine.pid" r
  ${IfNot} ${Errors}
    FileRead $0 $1
    FileClose $0
    ${If} $1 != ""
      DetailPrint "VoiceSmith: stopping the bundled engine"
      nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /PID $1'
      Pop $0
    ${EndIf}
  ${EndIf}
  Delete "$INSTDIR\data\engine.pid"
  Sleep 800

  ; Updates must never reuse the previous Python runtime or vendored engine
  ; sources: the runtime pack carries the sidecar code, so a stale copy can
  ; silently keep old behaviour. User data (data/, projects/) is preserved.
  ; If the runtime is still locked, park it instead of leaving stale code.
  DetailPrint "VoiceSmith: removing previous runtime and engine files"
  RMDir /r "$INSTDIR\runtime.old"
  RMDir /r "$INSTDIR\runtime"
  ${If} ${FileExists} "$INSTDIR\runtime\python.exe"
    DetailPrint "VoiceSmith: runtime is still locked, parking it as runtime.old"
    Rename "$INSTDIR\runtime" "$INSTDIR\runtime.old"
  ${EndIf}
  RMDir /r "$INSTDIR\runtime-staging"
  Delete "$INSTDIR\runtime-*.7z"
  RMDir /r "$INSTDIR\upstream"
!macroend

; Force VoiceSmith shortcuts to use the bundled application icon.
!macro NSIS_HOOK_POSTINSTALL
  ${If} ${FileExists} "$DESKTOP\${PRODUCTNAME}.lnk"
    CreateShortCut "$DESKTOP\${PRODUCTNAME}.lnk" "$INSTDIR\${MAINBINARYNAME}.exe" "" "$INSTDIR\icon.ico" 0
  ${EndIf}
  ${If} ${FileExists} "$SMPROGRAMS\${PRODUCTNAME}.lnk"
    CreateShortCut "$SMPROGRAMS\${PRODUCTNAME}.lnk" "$INSTDIR\${MAINBINARYNAME}.exe" "" "$INSTDIR\icon.ico" 0
  ${EndIf}
!macroend
