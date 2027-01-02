"""Native Windows folder and file pickers for the local console."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .i18n import N_, Message

PICKER_TITLE = "选择 VRChat 缓存文件夹（可选 Cache-WindowsPlayer、其上级目录或缓存文件夹）"

# 选择窗口由后台的控制台打开，Windows 会把它放在浏览器后面。让它属于一个置顶的窗口，它才出现在最前面。
# 这个窗口要先显示、再置顶才算数，所以显示一个看不见的。
_PS_FOLDER_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.AutoUpgradeEnabled = $true
$dialog.UseDescriptionForTitle = $true
$dialog.Description = $env:KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE
$dialog.ShowNewFolderButton = $false
$initial = $env:KANSHASAI_SUBTITLE_RENDERER_PICK_INITIAL
if ($initial -and (Test-Path -LiteralPath $initial -PathType Container)) {
    $dialog.InitialDirectory = $initial
}
$owner = New-Object System.Windows.Forms.Form
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.StartPosition = 'CenterScreen'
$owner.Show()
$owner.TopMost = $true
if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
    [Console]::Out.Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($dialog.SelectedPath)))
}
"""

_PS_FALLBACK_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.AutoUpgradeEnabled = $true
$dialog.Title = $env:KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE
$dialog.ValidateNames = $false
$dialog.CheckFileExists = $false
$dialog.CheckPathExists = $true
$dialog.Multiselect = $false
$dialog.RestoreDirectory = $true
$dialog.FileName = '选择此文件夹'
$dialog.Filter = '所有文件|*.*'
$initial = $env:KANSHASAI_SUBTITLE_RENDERER_PICK_INITIAL
if ($initial -and (Test-Path -LiteralPath $initial -PathType Container)) {
    $dialog.InitialDirectory = $initial
}
$owner = New-Object System.Windows.Forms.Form
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.StartPosition = 'CenterScreen'
$owner.Show()
$owner.TopMost = $true
if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
    $selected = $dialog.FileName
    if ($selected -and -not (Test-Path -LiteralPath $selected -PathType Container)) {
        $selected = [System.IO.Path]::GetDirectoryName($selected)
    }
    if ($selected) {
        [Console]::Out.Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($selected)))
    }
}
"""

_PS_FILE_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.AutoUpgradeEnabled = $true
$dialog.Title = $env:KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE
$dialog.Multiselect = $true
$dialog.RestoreDirectory = $true
$dialog.Filter = $env:KANSHASAI_SUBTITLE_RENDERER_PICK_FILTER
$initial = $env:KANSHASAI_SUBTITLE_RENDERER_PICK_INITIAL
if ($initial -and (Test-Path -LiteralPath $initial -PathType Container)) {
    $dialog.InitialDirectory = $initial
}
$owner = New-Object System.Windows.Forms.Form
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.StartPosition = 'CenterScreen'
$owner.Show()
$owner.TopMost = $true
if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
    [Console]::Out.Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]::Join("`n", $dialog.FileNames))))
}
"""


def _find_pwsh() -> Optional[str]:
    candidates = [shutil.which("pwsh")]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            candidates.append(str(Path(base) / "PowerShell" / "7" / "pwsh.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def pick_folder(initial: Optional[str] = None, title: str = PICKER_TITLE) -> Optional[str]:
    """打开 Windows 的文件夹选择窗口，返回选中的文件夹；取消时返回 None。"""
    return _run_picker(_PS_FOLDER_SCRIPT, _PS_FALLBACK_SCRIPT, title, initial)


def pick_files(title: str, file_filter: str, initial: Optional[str] = None) -> list[str]:
    """打开 Windows 的文件选择窗口，可以选多个文件；取消时返回空列表。

    ``file_filter`` 的写法是 ``字幕文件|*.ass;*.srt``。
    """
    selected = _run_picker(_PS_FILE_SCRIPT, _PS_FILE_SCRIPT, title, initial, file_filter)
    # 脚本用换行隔开各个文件，Windows 的文件名里不会有换行。
    return [] if selected is None else selected.split("\n")


def open_folder(path: Path) -> None:
    """在 Windows 的资源管理器里打开文件夹。"""
    if sys.platform != "win32":
        raise RuntimeError("只能在 Windows 上打开文件夹。")
    os.startfile(path)


def _run_picker(
    script: str, fallback_script: str, title: str, initial: Optional[str], file_filter: str = ""
) -> Optional[str]:
    """``fallback_script`` 在没有安装 PowerShell 7 时使用。"""
    if os.name != "nt":
        raise RuntimeError(N_("选择窗口只支持 Windows。"))
    pwsh = _find_pwsh()
    if pwsh is None:
        script = fallback_script
    executable = pwsh or "powershell.exe"
    env = os.environ.copy()
    env["KANSHASAI_SUBTITLE_RENDERER_PICK_TITLE"] = title
    env["KANSHASAI_SUBTITLE_RENDERER_PICK_INITIAL"] = initial or ""
    env["KANSHASAI_SUBTITLE_RENDERER_PICK_FILTER"] = file_filter
    try:
        proc = subprocess.run(
            [executable, "-NoLogo", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            timeout=600,
            errors="replace",
            env=env,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(Message(N_("无法打开选择窗口：{0}"), str(exc))) from exc
    if proc.returncode != 0:
        lines = [line for line in (proc.stderr or proc.stdout or "").splitlines() if line.strip()]
        detail = lines[-1].strip() if lines else N_("未知错误")
        raise RuntimeError(Message(N_("无法打开选择窗口：{0}"), detail))
    encoded = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not encoded:
        return None
    try:
        selected = base64.b64decode(encoded[-1], validate=True).decode("utf-8").strip()
    except Exception as exc:
        raise RuntimeError(Message(N_("无法读取选择结果：{0}"), str(exc))) from exc
    return selected or None
