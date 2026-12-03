"""Windows SoundGrab desktop launcher."""

import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler
from urllib.error import URLError
import webbrowser


ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:5000"
INSTALL_ID = hashlib.sha256(os.path.normcase(str(ROOT)).encode("utf-8")).hexdigest()
LOCAL_HTTP = build_opener(ProxyHandler({}))
GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"}


def server_status():
    try:
        with LOCAL_HTTP.open(f"{URL}/health", timeout=2) as response:
            status = json.load(response)
    except (URLError, OSError, ValueError):
        return None
    return status if isinstance(status, dict) and status.get("install") == INSTALL_ID else None


def port_in_use():
    with socket.socket() as connection:
        connection.settimeout(0.5)
        return connection.connect_ex(("127.0.0.1", 5000)) == 0


def git(*arguments, env=None):
    return subprocess.run(
        ["git", *arguments], cwd=ROOT, env=env, capture_output=True,
        text=True, timeout=12, check=True,
    ).stdout.strip()


def update_available():
    try:
        if git("branch", "--show-current") != "main" or git("status", "--porcelain", "-uno"):
            print("Güncelleme kontrolü için main dalında ve temiz bir çalışma kopyasında olmalısın.")
            return False
        git("fetch", "--quiet", "origin", "main", env=GIT_ENV)
        local = git("rev-parse", "HEAD")
        return local != git("rev-parse", "FETCH_HEAD") and git("merge-base", "HEAD", "FETCH_HEAD") == local
    except (OSError, subprocess.SubprocessError):
        print("Güncelleme kontrol edilemedi. Kurulu sürüm açılıyor.")
        return False


def stop_idle_server():
    status = server_status()
    if status is None or status.get("active") != 0:
        print("SoundGrab meşgul. İndirmeler bitince kısayolu tekrar aç.")
        return False

    pid = status.get("pid")
    if type(pid) is not int or pid <= 0:
        return False
    if server_status() != status:
        return False
    stop = r"""
$server = Get-CimInstance Win32_Process -Filter "ProcessId = $env:SOUNDGRAB_STOP_PID"
if (!$server -or $server.CommandLine -notmatch 'app\.py"?\s*$') { exit 1 }
$parent = Get-CimInstance Win32_Process -Filter "ProcessId = $($server.ParentProcessId)"
if ($server.ExecutablePath -ne $env:SOUNDGRAB_PYTHON -and $parent.ExecutablePath -ne $env:SOUNDGRAB_PYTHON) { exit 1 }
Stop-Process -Id $server.ProcessId -ErrorAction Stop
"""
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", stop],
        env={**os.environ, "SOUNDGRAB_STOP_PID": str(pid),
             "SOUNDGRAB_PYTHON": str(ROOT / ".venv" / "Scripts" / "python.exe")},
        timeout=8,
    )
    if result.returncode:
        print("Çalışan süreç doğrulanamadı. Mevcut SoundGrab oturumu açılıyor.")
        return False
    for _ in range(20):
        if not port_in_use():
            return True
        time.sleep(0.25)
    raise RuntimeError("SoundGrab sunucusu durdurulamadı.")


def run_batch(name):
    return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", name, "--no-pause"]


def start_server():
    # Keep startup messages available if Python, FFmpeg or pip cannot start.
    log = ROOT / ".soundgrab-start.log"
    with log.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(
            run_batch("BASLAT.bat"), cwd=ROOT, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    for _ in range(120):
        if server_status():
            return
        if process.poll() is not None:
            break
        time.sleep(0.5)
    raise RuntimeError(f"SoundGrab başlatılamadı. Başlatma kaydı: {log}")


def open_soundgrab():
    status = server_status()
    if status is None and port_in_use():
        raise RuntimeError("5000 numaralı bağlantı noktasında başka bir uygulama çalışıyor.")

    if update_available():
        if status and status.get("active"):
            print("Güncelleme hazır. İndirmeler bittikten sonra kısayolu tekrar aç.")
        else:
            question = "Güncelleme bulundu. Şimdi uygulansın mı?"
            if status:
                question += " Açık sekmelerdeki indirme sırasını önce bitir."
            answer = input(f"{question} [e/H] ").strip().lower()
            if answer in {"e", "evet"} and (status is None or stop_idle_server()):
                status = None
                if subprocess.run(run_batch("GUNCELLE.bat"), cwd=ROOT).returncode:
                    print("Güncelleme alınamadı. Kurulu sürüm açılıyor.")

    if status is None:
        start_server()
    if not webbrowser.open(f"{URL}/"):
        print(f"SoundGrab: {URL}/")
        input("Kapatmak için Enter’a bas.")


if __name__ == "__main__":
    try:
        open_soundgrab()
    except (EOFError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
