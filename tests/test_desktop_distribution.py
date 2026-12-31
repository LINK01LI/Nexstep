"""Static distribution contracts for Windows and Linux desktop packages."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _desktop() -> Path:
    return _repo_root() / "desktop"


def _package() -> dict:
    return json.loads((_desktop() / "package.json").read_text(encoding="utf-8"))


def test_package_builds_single_nsis_installer_with_expected_artifact_name() -> None:
    pkg = _package()
    build = pkg["build"]
    targets = build["win"]["target"]
    if isinstance(targets, str):
        targets = [targets]
    assert [str(t).lower() for t in targets] == ["nsis"]
    assert build["artifactName"] == "Nexstep-Setup-${version}.${ext}"
    assert "portable" not in json.dumps(build, ensure_ascii=False).lower()
    assert "portable" not in pkg["scripts"]["build"].lower()
    assert build["win"]["icon"] == "assets/icon.ico"
    assert build["win"]["signAndEditExecutable"] is True
    ico = _desktop() / "assets" / "icon.ico"
    assert ico.is_file() and ico.read_bytes()[:4] == b"\x00\x00\x01\x00"
    assert "nsis" in pkg["scripts"]["build"]

    nsis = build["nsis"]
    assert nsis["oneClick"] is False
    assert nsis["perMachine"] is False
    assert nsis["allowToChangeInstallationDirectory"] is True
    assert nsis["include"] == "installer.nsh"
    assert nsis["uninstallDisplayName"] == "Nexstep"

    files = build["files"]
    for required in ("main.js", "preload.js", "paths.js", "update-config.js"):
        assert required in files
    assert "test" in pkg["scripts"]
    assert "node --test" in pkg["scripts"]["test"]
    assert pkg["name"] == "job-auto-desktop"  # preserves %APPDATA%/job-auto-desktop legacy compat


def test_nsis_installer_page_and_safe_data_pointer_contract() -> None:
    src = (_desktop() / "installer.nsh").read_text(encoding="utf-8")

    for macro in ("customPageAfterChangeDir", "customInstall", "customInit"):
        assert f"!macro {macro}" in src
    assert "Page custom NexstepDataPageCreate NexstepDataPageLeave" in src

    # Explicit privacy/data-safety declaration shown after the directory page.
    for declaration in ("仅检查固定标准位置", "不扫描磁盘", "不读取文件内容", "不复制", "不移动", "不删除"):
        assert declaration in src

    # Current user's roaming/local AppData is read from the environment (independent of install mode).
    assert "ReadEnvStr $NexstepAppData APPDATA" in src
    assert "ReadEnvStr $NexstepLocalAppData LOCALAPPDATA" in src
    assert "!insertmacro setInstallModePerUser" in src
    assert "!macro customInstallMode" in src
    assert 'StrCpy $hasPerMachineInstallation "0"' in src
    assert "!macro setInstallModePerAllUsers" not in src
    assert src.count("!ifndef BUILD_UNINSTALLER") == 1
    for candidate in (
        r"$NexstepAppData\Nexstep\workspace",
        r"$NexstepAppData\Job-auto\workspace",
        r"$NexstepAppData\job-auto-desktop\workspace",
        r"$INSTDIR\..\Job-auto-Data",
        r"$INSTDIR\..\Nexstep-Data",
    ):
        assert candidate in src
    assert "IfFileExists" in src

    # HKCU/HKLM exact uninstall DisplayName checks plus fixed default install locations.
    assert "EnumRegKey" in src
    assert "HKCU" in src and "HKLM" in src
    assert "DisplayName" in src
    assert '"Nexstep"' in src
    assert r"$NexstepLocalAppData\Programs\Nexstep\Nexstep.exe" in src
    assert r"$PROGRAMFILES64\Nexstep\Nexstep.exe" in src
    assert r"$PROGRAMFILES\Nexstep\Nexstep.exe" in src

    # Only a non-sensitive path pointer is written into the install directory.
    assert r'FileOpen $9 "$INSTDIR\data-root.txt" w' in src
    assert 'FileWriteUTF16LE /BOM $9 "$NexstepDataRoot"' in src
    assert ".nexstep-workspace" in src

    # No disk scanning and no reading of user files by the installer.
    assert not re.search(r"\b(?:FindFirst|FindNext|SearchPath)\b", src)
    assert "FileRead" not in src
    assert not re.search(r"FileOpen\s+\S+\s+\S+\s+r\b", src)

    # Never copy/move/delete any selected or detected data directory during install.
    for line in src.splitlines():
        if re.search(r"\b(?:CopyFiles|Rename|RMDir|Delete)\b", line):
            assert not re.search(
                r"(?:NexstepDataRoot|NexstepDetectedRoot|NexstepManualRoot|Job-auto-Data|Nexstep-Data|APPDATA|workspace)",
                line,
                re.IGNORECASE,
            ), line


def test_linux_package_and_scripts_contract() -> None:
    pkg = _package()
    build = pkg["build"]
    assert build["linux"]["target"] == ["AppImage", "deb"]
    assert build["linux"]["icon"] == "assets/icon.png"
    assert build["linux"]["artifactName"] == "Nexstep-${version}-${arch}.${ext}"
    assert build["linux"]["executableName"] == "nexstep"
    assert "build:linux" in pkg["scripts"]
    assert "libgtk-3-0" in build["deb"]["depends"]
    assert "libasound2t64" in build["deb"]["depends"]
    assert (_desktop() / "assets" / "icon.png").is_file()
    root = _repo_root()
    for name in ("install-ubuntu-deps.sh", "run-ubuntu.sh", "build-ubuntu.sh", "run-ubuntu-app.sh"):
        script = root / "scripts" / name
        assert script.is_file()
        text = script.read_text(encoding="utf-8")
        assert text.startswith("#!/usr/bin/env bash")
        assert "set -euo pipefail" in text
    assert ".venv/bin/python desktop/build_backend.py" in (root / "scripts" / "build-ubuntu.sh").read_text(encoding="utf-8")


def test_paths_module_contract_no_disk_autoscan_and_no_data_mutation() -> None:
    src = (_desktop() / "paths.js").read_text(encoding="utf-8")
    assert "JOB_AUTO_ROOT" in src
    assert "data-root.json" in src
    assert "data-root.txt" in src
    assert "PORTABLE_EXECUTABLE_DIR" in src
    assert "Job-auto-Data" in src and "Nexstep-Data" in src
    assert "hasWorkspaceMarker" in src
    assert "resolveWorkspaceRoot" in src
    assert "isHealthForWorkspace" in src
    # Upward src + .venv project-root probing in packaged builds is gone.
    assert "path.join(cursor, 'src')" not in src
    assert "'.venv'" not in src
    assert not re.search(r"for\s*\([^)]*<\s*4", src)
    # Never copy, move, or delete user data.
    for forbidden in ("copyFile", "cpSync", "renameSync", "rmSync", "unlinkSync", "rmdirSync"):
        assert forbidden not in src


def test_main_uses_paths_health_db_validation_and_update_config() -> None:
    src = (_desktop() / "main.js").read_text(encoding="utf-8")
    assert "require('./paths')" in src
    assert "require('./update-config')" in src
    assert "resolveWorkspaceRoot(" in src
    assert "isHealthForWorkspace(payload, resolveUserDataRoot())" in src
    assert "/health" in src
    assert "UPDATE_CHANNEL" in src
    assert "evaluateLatestRelease" in src
    # No arbitrary .exe fallback or automatic installer execution.
    assert "/setup.*\\.exe$/i" not in src
    assert "/\\.exe$/i" not in src
    assert "autoUpdater" not in src
    assert "quitAndInstall" not in src
    assert "shell.openExternal" in src
    # WSL keeps splash, but avoids native opacity animation on frameless windows.
    assert "const hasSplash = fs.existsSync(splashFile);" in src
    assert "if (IS_WSL)" in src
    assert "show: !hasSplash" in src
    assert src.count("show: !hasSplash") == 1


def test_update_config_single_stable_channel_strict_asset_and_url() -> None:
    src = (_desktop() / "update-config.js").read_text(encoding="utf-8")
    assert "const UPDATE_CHANNEL = 'stable'" in src
    assert "const GITHUB_OWNER = 'LINK01LI'" in src
    assert "const GITHUB_REPO = 'Nexstep'" in src
    assert "^Nexstep-Setup-(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.(0|[1-9]\\d*)\\.exe$" in src
    assert "LINUX_INSTALLER_ASSET_PATTERN" in src
    assert "AppImage|deb" in src
    assert "platform: process.platform" in (_desktop() / "main.js").read_text(encoding="utf-8")
    assert "allowPrerelease: false" in src
    assert "unsupported_channel" in src
    assert "api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/releases/latest" in src
    assert "github.com/${GITHUB_OWNER}/${GITHUB_REPO}/releases" in src
    assert "browser_download_url" in src
    assert "selectInstallerAsset" in src


def test_desktop_node_test_suite_passes() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    proc = subprocess.run(
        [node, "--test"],
        check=False,
        cwd=_desktop(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
