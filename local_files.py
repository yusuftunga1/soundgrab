"""Windows folder selection and safe publication of completed files."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


FOLDER_SETTING = Path(__file__).with_name(".soundgrab-output-dir")


def output_folder():
    try:
        value = Path(FOLDER_SETTING.read_text(encoding="utf-8-sig").strip())
    except (OSError, UnicodeError):
        return None
    return value if value.is_absolute() else None


def choose_output_folder():
    if os.name != "nt":
        raise OSError("Windows folder selection is unavailable")
    script = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = 'SoundGrab indirme klasorunu sec'
try {
    $owner.Show()
    if ($dialog.ShowDialog($owner) -eq 'OK') {
        [Console]::Write($dialog.SelectedPath)
    }
} finally {
    $dialog.Dispose()
    $owner.Dispose()
}
"""
    selection = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", script],
        stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=180,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout.decode("utf-8")
    if not selection:
        return None
    folder = Path(selection)
    if not folder.is_absolute() or not folder.is_dir():
        raise OSError("Selected output folder is unavailable")
    with tempfile.TemporaryFile(dir=folder):
        pass
    setting = None
    try:
        with tempfile.NamedTemporaryFile(dir=FOLDER_SETTING.parent, delete=False, mode="w", encoding="utf-8") as file:
            setting = Path(file.name)
            file.write(str(folder))
        setting.replace(FOLDER_SETTING)
    finally:
        if setting is not None:
            setting.unlink(missing_ok=True)
    return folder


def unique_file_name(filename, extension, used_names):
    stem = filename.rsplit(".", 1)[0]
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", stem).strip(" .")[:150] or "audio"
    device = stem.split(".", 1)[0].rstrip().upper()
    if re.fullmatch(r"CON(?:IN\$|OUT\$)?|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]", device):
        stem = "_" + stem
    name = f"{stem}.{extension}"
    suffix = 2
    while name.casefold() in used_names:
        name = f"{stem} ({suffix}).{extension}"
        suffix += 1
    used_names.add(name.casefold())
    return name


def save_output(source, filename, folder):
    extension = Path(filename).suffix.lstrip(".")
    source.seek(0)
    partial = None
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".soundgrab-", suffix=".part", delete=False) as writing:
            partial = Path(writing.name)
            shutil.copyfileobj(source, writing, length=1024 * 1024)
        used_names = set()
        while True:
            name = unique_file_name(filename, extension, used_names)
            try:
                destination = folder / name
                if os.name == "nt":
                    # Windows rename fails if the destination already exists.
                    partial.rename(destination)
                else:
                    os.link(partial, destination)
                return name
            except FileExistsError:
                continue
    finally:
        if partial is not None:
            partial.unlink(missing_ok=True)
