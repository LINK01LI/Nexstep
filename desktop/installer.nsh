; Nexstep NSIS installer customizations: data workspace choice + optional Edge extension setup.
;
; Privacy/data-safety contract:
;   The data workspace page only checks fixed standard locations and the directory the user
;   explicitly chooses. It never scans disks, never reads file contents, and never copies,
;   moves, or deletes user data during installation. It only writes a non-sensitive path
;   pointer (data-root.txt) into $INSTDIR. The application itself opens the selected root
;   in place on first launch; nothing is copied or deleted.
;
; Fixed checks performed:
;   - HKCU/HKLM Uninstall DisplayName exact match (Nexstep) or fixed default install paths
;   - %APPDATA%\Nexstep\workspace
;   - %APPDATA%\Job-auto\workspace
;   - %APPDATA%\job-auto-desktop\workspace
;   - $INSTDIR\..\Job-auto-Data and $INSTDIR\..\Nexstep-Data (FileExists directory marker only)

!include "LogicLib.nsh"
!include "nsDialogs.nsh"
!include "MUI2.nsh"

!define NEXSTEP_UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${UNINSTALL_APP_KEY}"
!define NEXSTEP_UNINSTALL_ROOT "Software\Microsoft\Windows\CurrentVersion\Uninstall"

!ifndef BUILD_UNINSTALLER
Var NexstepDataRoot
Var NexstepDataMode
Var NexstepDetectedRoot
Var NexstepManualRoot
Var NexstepInstallFound
Var NexstepAppData
Var NexstepLocalAppData
Var NexstepPageDialog
Var NexstepRadioReuse
Var NexstepRadioNew
Var NexstepRadioManual
Var NexstepManualEdit
Var NexstepManualBrowse
Var NexstepInfoLabel
Var NexstepCandidateLabel
Var NexstepCandidateText

; Read the current user's roaming/local AppData from the environment once. This is
; independent of SetShellVarContext (install mode) so data candidates always map to
; %APPDATA% for the installing user.
Function NexstepLoadUserEnv
  ReadEnvStr $NexstepAppData APPDATA
  ReadEnvStr $NexstepLocalAppData LOCALAPPDATA
FunctionEnd

; Exact DisplayName comparison only. $R0 is the registry DisplayName; $R1 receives 1/0.
Function NexstepExactDisplayName
  StrCpy $R1 "0"
  ${If} $R0 == "Nexstep"
  ${OrIf} $R0 == "Nexstep ${VERSION}"
  ${OrIf} $R0 == "Job-auto"
    StrCpy $R1 "1"
  ${EndIf}
FunctionEnd

; Check only three fixed markers; do not read their contents or enumerate the directory.
Function NexstepHasWorkspaceMarker
  StrCpy $R1 "0"
  IfFileExists "$R0\data\job_agent.db" 0 nexstep_marker_config
    StrCpy $R1 "1"
    Return
  nexstep_marker_config:
  IfFileExists "$R0\config\user_config.yaml" 0 nexstep_marker_flag
    StrCpy $R1 "1"
    Return
  nexstep_marker_flag:
  IfFileExists "$R0\.nexstep-workspace" 0 nexstep_marker_done
    StrCpy $R1 "1"
  nexstep_marker_done:
FunctionEnd

; Check HKCU/HKLM uninstall entries by exact DisplayName (fixed registry roots only).
Function NexstepCheckRegistry
  StrCpy $NexstepInstallFound "0"

  ReadRegStr $R0 HKCU "${NEXSTEP_UNINSTALL_KEY}" DisplayName
  Call NexstepExactDisplayName
  ${If} $R1 == "1"
    StrCpy $NexstepInstallFound "1"
    Return
  ${EndIf}

  ReadRegStr $R0 HKLM "${NEXSTEP_UNINSTALL_KEY}" DisplayName
  Call NexstepExactDisplayName
  ${If} $R1 == "1"
    StrCpy $NexstepInstallFound "1"
    Return
  ${EndIf}

  StrCpy $R2 0
  ${Do}
    EnumRegKey $R3 HKCU "${NEXSTEP_UNINSTALL_ROOT}" $R2
    ${If} $R3 == ""
      ${ExitDo}
    ${EndIf}
    ReadRegStr $R0 HKCU "${NEXSTEP_UNINSTALL_ROOT}\$R3" DisplayName
    Call NexstepExactDisplayName
    ${If} $R1 == "1"
      StrCpy $NexstepInstallFound "1"
      Return
    ${EndIf}
    IntOp $R2 $R2 + 1
  ${Loop}

  StrCpy $R2 0
  ${Do}
    EnumRegKey $R3 HKLM "${NEXSTEP_UNINSTALL_ROOT}" $R2
    ${If} $R3 == ""
      ${ExitDo}
    ${EndIf}
    ReadRegStr $R0 HKLM "${NEXSTEP_UNINSTALL_ROOT}\$R3" DisplayName
    Call NexstepExactDisplayName
    ${If} $R1 == "1"
      StrCpy $NexstepInstallFound "1"
      Return
    ${EndIf}
    IntOp $R2 $R2 + 1
  ${Loop}
FunctionEnd

; Fixed default install locations (bounded list; no disk scan).
Function NexstepCheckFixedInstall
  ${If} $NexstepInstallFound == "1"
    Return
  ${EndIf}
  IfFileExists "$NexstepLocalAppData\Programs\Nexstep\Nexstep.exe" 0 nexstep_fixed_pf64
    StrCpy $NexstepInstallFound "1"
    Return
  nexstep_fixed_pf64:
  IfFileExists "$PROGRAMFILES64\Nexstep\Nexstep.exe" 0 nexstep_fixed_pf32
    StrCpy $NexstepInstallFound "1"
    Return
  nexstep_fixed_pf32:
  IfFileExists "$PROGRAMFILES\Nexstep\Nexstep.exe" 0 nexstep_fixed_done
    StrCpy $NexstepInstallFound "1"
  nexstep_fixed_done:
FunctionEnd

; Detect fixed candidate locations only. Directory markers use FileExists only.
Function NexstepDetectExistingData
  Call NexstepLoadUserEnv
  StrCpy $NexstepDetectedRoot ""

  ; %APPDATA%\Nexstep\workspace
  StrCpy $R0 "$NexstepAppData\Nexstep\workspace"
  Call NexstepHasWorkspaceMarker
  ${If} $R1 != "1"
    Goto nexstep_try_job_auto
  ${EndIf}
    StrCpy $NexstepDetectedRoot "$NexstepAppData\Nexstep\workspace"
    Goto nexstep_appdata_done
  nexstep_try_job_auto:
  ; %APPDATA%\Job-auto\workspace
  StrCpy $R0 "$NexstepAppData\Job-auto\workspace"
  Call NexstepHasWorkspaceMarker
  ${If} $R1 != "1"
    Goto nexstep_try_job_auto_desktop
  ${EndIf}
    StrCpy $NexstepDetectedRoot "$NexstepAppData\Job-auto\workspace"
    Goto nexstep_appdata_done
  nexstep_try_job_auto_desktop:
  ; %APPDATA%\job-auto-desktop\workspace
  StrCpy $R0 "$NexstepAppData\job-auto-desktop\workspace"
  Call NexstepHasWorkspaceMarker
  ${If} $R1 == "1"
    StrCpy $NexstepDetectedRoot "$NexstepAppData\job-auto-desktop\workspace"
  ${EndIf}
  nexstep_appdata_done:

  StrCmp $NexstepDetectedRoot "" 0 nexstep_adjacent_done
  ; Fixed legacy portable folders adjacent to the selected install directory (FileExists marker only).
  StrCpy $R0 "$INSTDIR\..\Job-auto-Data"
  Call NexstepHasWorkspaceMarker
  ${If} $R1 != "1"
    Goto nexstep_try_nexstep_data
  ${EndIf}
    StrCpy $NexstepDetectedRoot "$INSTDIR\..\Job-auto-Data"
    Goto nexstep_adjacent_done
  nexstep_try_nexstep_data:
  StrCpy $R0 "$INSTDIR\..\Nexstep-Data"
  Call NexstepHasWorkspaceMarker
  ${If} $R1 == "1"
    StrCpy $NexstepDetectedRoot "$INSTDIR\..\Nexstep-Data"
  ${EndIf}
  nexstep_adjacent_done:

  Call NexstepCheckRegistry
  Call NexstepCheckFixedInstall
FunctionEnd

; Preferred fresh, independent workspace root, or a unique suffixed sibling if it
; already exists (so choosing "new" never silently reuses old data). Output in $R7.
Function NexstepGetDefaultWorkspace
  Call NexstepLoadUserEnv
  StrCpy $R7 "$NexstepAppData\Nexstep\workspace"
  StrCpy $R6 1
  nexstep_new_workspace_loop:
  ; Never reuse an existing data directory for the "new independent workspace" choice.
  IfFileExists "$R7\*.*" 0 nexstep_new_workspace_done
    StrCpy $R7 "$NexstepAppData\Nexstep\workspace-$R6"
    IntOp $R6 $R6 + 1
    Goto nexstep_new_workspace_loop
  nexstep_new_workspace_done:
FunctionEnd

; Validate an absolute path in $R0; output 1/0 in $R1.
Function NexstepCheckAbsolutePath
  StrCpy $R1 "0"
  StrLen $R2 $R0
  ${If} $R2 >= 3
    StrCpy $R3 $R0 1 1
    ${If} $R3 == ":"
      StrCpy $R4 $R0 1 2
      ${If} $R4 == "\"
      ${OrIf} $R4 == "/"
        StrCpy $R1 "1"
      ${EndIf}
    ${EndIf}
  ${EndIf}
  ${If} $R2 >= 2
    StrCpy $R3 $R0 2 0
    ${If} $R3 == "\\"
      StrCpy $R1 "1"
    ${EndIf}
  ${EndIf}
FunctionEnd

Function NexstepDataBrowse
  Call NexstepLoadUserEnv
  ${NSD_GetText} $NexstepManualEdit $R2
  ${If} $R2 == ""
    StrCpy $R2 "$PROFILE"
  ${EndIf}
  nsDialogs::SelectFolderDialog "选择旧便携数据目录（例如 Job-auto-Data 或 Nexstep-Data）" "$R2"
  Pop $R3
  ${If} $R3 != ""
  ${AndIf} $R3 != "error"
    ${NSD_SetText} $NexstepManualEdit "$R3"
  ${EndIf}
FunctionEnd

Function NexstepDataModeChanged
  SendMessage $NexstepRadioReuse ${BM_GETCHECK} 0 0 $R0
  ${If} $R0 == ${BST_CHECKED}
    StrCpy $NexstepDataMode "reuse"
  ${Else}
    SendMessage $NexstepRadioNew ${BM_GETCHECK} 0 0 $R0
    ${If} $R0 == ${BST_CHECKED}
      StrCpy $NexstepDataMode "new"
    ${Else}
      StrCpy $NexstepDataMode "manual"
    ${EndIf}
  ${EndIf}
  ${If} $NexstepDataMode == "manual"
    EnableWindow $NexstepManualEdit 1
    EnableWindow $NexstepManualBrowse 1
  ${Else}
    EnableWindow $NexstepManualEdit 0
    EnableWindow $NexstepManualBrowse 0
  ${EndIf}
FunctionEnd

Function NexstepDataPageCreate
  Call NexstepDetectExistingData

  ${If} $NexstepDataMode == ""
    ${If} $NexstepDetectedRoot != ""
      StrCpy $NexstepDataMode "reuse"
    ${Else}
      StrCpy $NexstepDataMode "new"
    ${EndIf}
  ${EndIf}
  ${If} $NexstepDataMode == "reuse"
  ${AndIf} $NexstepDetectedRoot == ""
    StrCpy $NexstepDataMode "new"
  ${EndIf}

  ${If} $NexstepDetectedRoot != ""
    StrCpy $NexstepCandidateText "固定位置检测到现有数据：$NexstepDetectedRoot"
  ${Else}
    StrCpy $NexstepCandidateText "固定位置未检测到可复用的现有数据"
  ${EndIf}
  ${If} $NexstepInstallFound == "1"
    StrCpy $NexstepCandidateText "$NexstepCandidateText（已检测到 Nexstep 旧安装记录）"
  ${Else}
    StrCpy $NexstepCandidateText "$NexstepCandidateText（未检测到 Nexstep 旧安装记录）"
  ${EndIf}

  !insertmacro MUI_HEADER_TEXT "选择数据工作区" "选择安装后使用的数据位置（默认复用现有数据）"
  nsDialogs::Create 1018
  Pop $NexstepPageDialog
  ${If} $NexstepPageDialog == error
    Abort
  ${EndIf}

  ${NSD_CreateLabel} 0 0 300u 42u "说明：仅检查固定标准位置和您选择的目录；不扫描磁盘、不读取文件内容；不复制、不移动、不删除任何数据。$\r$\n复用旧数据时仅在本安装目录写入非敏感路径指针 data-root.txt，首次启动只指向该目录；新建独立工作区时仅创建空目录与工作区标记。"
  Pop $NexstepInfoLabel

  ${NSD_CreateRadioButton} 0 46u 300u 12u "复用现有数据（默认）"
  Pop $NexstepRadioReuse
  ${NSD_CreateLabel} 12u 59u 288u 22u "$NexstepCandidateText"
  Pop $NexstepCandidateLabel

  ${NSD_CreateRadioButton} 0 84u 300u 12u "新建独立工作区（不复用旧数据）"
  Pop $NexstepRadioNew
  ${NSD_CreateRadioButton} 0 100u 300u 12u "手动选择旧便携数据目录"
  Pop $NexstepRadioManual
  ${NSD_CreateText} 12u 114u 236u 14u "$NexstepManualRoot"
  Pop $NexstepManualEdit
  ${NSD_CreateButton} 252u 114u 48u 14u "浏览..."
  Pop $NexstepManualBrowse
  ${NSD_OnClick} $NexstepManualBrowse NexstepDataBrowse

  ${If} $NexstepDetectedRoot == ""
    EnableWindow $NexstepRadioReuse 0
  ${EndIf}

  ${NSD_OnClick} $NexstepRadioReuse NexstepDataModeChanged
  ${NSD_OnClick} $NexstepRadioNew NexstepDataModeChanged
  ${NSD_OnClick} $NexstepRadioManual NexstepDataModeChanged

  ${If} $NexstepDataMode == "reuse"
    ${NSD_Check} $NexstepRadioReuse
  ${ElseIf} $NexstepDataMode == "manual"
    ${NSD_Check} $NexstepRadioManual
  ${Else}
    ${NSD_Check} $NexstepRadioNew
  ${EndIf}

  Call NexstepDataModeChanged
  nsDialogs::Show
FunctionEnd

Function NexstepDataPageLeave
  Call NexstepDataModeChanged
  ${If} $NexstepDataMode == "reuse"
    ${If} $NexstepDetectedRoot == ""
      MessageBox MB_OK|MB_ICONEXCLAMATION "未检测到可复用的现有数据，请选择新建独立工作区或手动选择旧便携数据目录。"
      Abort
    ${EndIf}
    StrCpy $NexstepDataRoot "$NexstepDetectedRoot"
    Return
  ${EndIf}

  ${If} $NexstepDataMode == "manual"
    ${NSD_GetText} $NexstepManualEdit $R0
    StrCpy $R2 $R0 1
    ${If} $R2 == '$\"'
      StrLen $R3 $R0
      IntOp $R3 $R3 - 2
      ${If} $R3 > 0
        StrCpy $R0 $R0 $R3 1
      ${EndIf}
    ${EndIf}
    StrCpy $NexstepManualRoot "$R0"
    Call NexstepCheckAbsolutePath
    ${If} $R1 != "1"
      MessageBox MB_OK|MB_ICONEXCLAMATION "请输入旧便携数据目录的绝对路径。"
      Abort
    ${EndIf}
    IfFileExists "$NexstepManualRoot\*.*" nexstep_manual_exists nexstep_manual_missing
  nexstep_manual_missing:
      MessageBox MB_OK|MB_ICONEXCLAMATION "所选目录不存在：$NexstepManualRoot"
      Abort
  nexstep_manual_exists:
      Call NexstepHasWorkspaceMarker
      ${If} $R1 != "1"
        MessageBox MB_OK|MB_ICONEXCLAMATION "所选目录没有 Nexstep 数据库、配置文件或工作区标记。请选择旧的 Job-auto-Data / Nexstep-Data 工作区本身，而不是普通文件夹。"
        Abort
      ${EndIf}
      StrCpy $NexstepDataRoot "$NexstepManualRoot"
      Return
  ${EndIf}

  Call NexstepGetDefaultWorkspace
  StrCpy $NexstepDataRoot "$R7"
  StrCpy $NexstepDataMode "new"
FunctionEnd

; Resolve a safe default for silent installs or any path that skipped the custom page.
Function NexstepResolveDataRootDefault
  ${If} $NexstepDataRoot != ""
    Return
  ${EndIf}
  Call NexstepDetectExistingData
  ${If} $NexstepDetectedRoot != ""
    StrCpy $NexstepDataRoot "$NexstepDetectedRoot"
    StrCpy $NexstepDataMode "reuse"
  ${Else}
    Call NexstepGetDefaultWorkspace
    StrCpy $NexstepDataRoot "$R7"
    StrCpy $NexstepDataMode "new"
  ${EndIf}
FunctionEnd

!macro customInit
  ; A prior all-users record must never trigger UAC during a silent upgrade.
  ; customInit runs after initMultiUser and before installer.nsi's elevation branch.
  StrCpy $hasPerMachineInstallation "0"
  StrCpy $hasPerUserInstallation "1"
  !insertmacro setInstallModePerUser
  StrCpy $NexstepDataRoot ""
  StrCpy $NexstepDataMode ""
  StrCpy $NexstepDetectedRoot ""
  StrCpy $NexstepManualRoot ""
  StrCpy $NexstepInstallFound "0"
!macroend

; Official hook: runs after its force-mode variables are reset on every page visit.
!macro customInstallMode
  StrCpy $isForceMachineInstall "0"
  StrCpy $isForceCurrentInstall "1"
!macroend

; Electron-builder calls this after the directory page and before the install files page.
!macro customPageAfterChangeDir
  Page custom NexstepDataPageCreate NexstepDataPageLeave
!macroend

!macro customInstall
  ; Write the non-sensitive workspace path hint only. Never copy/move/delete user data here.
  Call NexstepResolveDataRootDefault
  ${If} $NexstepDataRoot != ""
    ${If} $NexstepDataMode == "new"
      ; A brand-new workspace gets an empty directory + workspace marker so the
      ; install hint passes directory/marker validation without touching old data.
      CreateDirectory "$NexstepDataRoot"
      ${IfNot} ${FileExists} "$NexstepDataRoot\.nexstep-workspace"
        ClearErrors
        FileOpen $8 "$NexstepDataRoot\.nexstep-workspace" w
        ${IfNot} ${Errors}
          FileWrite $8 "nexstep-workspace"
          FileClose $8
        ${EndIf}
      ${EndIf}
    ${EndIf}
    ClearErrors
    FileOpen $9 "$INSTDIR\data-root.txt" w
    ${IfNot} ${Errors}
      FileWriteUTF16LE /BOM $9 "$NexstepDataRoot"
      FileClose $9
    ${EndIf}
  ${EndIf}

  ; Optional Edge Companion Extension setup (existing behavior).
  IfSilent skip_edge_ext
  MessageBox MB_YESNO|MB_ICONQUESTION "是否同时配置「Nexstep Edge 伴侣扩展」？（可选附属插件：支持在 Edge 当前招聘页一键采集岗位与网申表单回填）" IDYES install_edge_ext IDNO skip_edge_ext
  install_edge_ext:
    CreateDirectory "$INSTDIR\Nexstep-Edge-Extension"
    CopyFiles /SILENT "$INSTDIR\resources\extensions\job_auto_collector\*.*" "$INSTDIR\Nexstep-Edge-Extension"
    ExecShell "open" "$INSTDIR\Nexstep-Edge-Extension"
    ExecShell "open" "msedge.exe" "edge://extensions"
  skip_edge_ext:
!macroend
!endif ; !BUILD_UNINSTALLER
