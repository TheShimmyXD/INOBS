"""Prepara la carpeta aislada de Windows: ``%USERPROFILE%\\inobs_w11``.

Se ejecuta dentro de Windows con cualquier Python; no pide administrador.
Crea ``.venv`` con el Python 3.12 de la VM, instala los candidatos de captura y deja un
ffmpeg portátil (con ffprobe y ffplay) en ``bin``. Repetirlo no rompe nada: lo que ya está se salta.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PY312 = Path(r"C:\Program Files\Python312\python.exe")
PACKAGES = ["pyaudiowpatch", "soundcard", "dxcam", "numpy", "PySide6", "pytest"]
# ffplay reproduce el patrón del banco de desfase.
TOOLS = ("ffmpeg", "ffprobe", "ffplay")
FFMPEG_ZIP = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"

log = logging.getLogger("w11_preparar")


def base_dir() -> Path:
    return Path(os.environ["USERPROFILE"]) / "inobs_w11"


def run(cmd: list[str]) -> str:
    done = subprocess.run(cmd, capture_output=True, text=True)
    tail = (done.stdout + done.stderr).strip().splitlines()[-2:]
    return f"{'OK' if done.returncode == 0 else 'FALLA'} {' '.join(tail)}"


def ensure_venv(base: Path) -> Path:
    python = base / ".venv" / "Scripts" / "python.exe"
    if not python.exists():
        log.info("venv: %s", run([str(PY312), "-m", "venv", str(base / ".venv")]))
    log.info("version: %s", run([str(python), "--version"]))
    log.info("pip: %s", run([str(python), "-m", "pip", "install", "-q", *PACKAGES]))
    return python


def ensure_ffmpeg(base: Path) -> None:
    bindir = base / "bin"
    if all((bindir / f"{name}.exe").exists() for name in TOOLS):
        log.info("ffmpeg: ya estaba")
        return
    bindir.mkdir(parents=True, exist_ok=True)
    archive = base / "ffmpeg.zip"
    urllib.request.urlretrieve(FFMPEG_ZIP, archive)
    with zipfile.ZipFile(archive) as zf:
        for name in zf.namelist():
            if name.endswith(tuple(f"/bin/{tool}.exe" for tool in TOOLS)):
                with zf.open(name) as src, open(bindir / Path(name).name, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    archive.unlink()
    log.info("ffmpeg: %s", run([str(bindir / "ffmpeg.exe"), "-hide_banner", "-version"])[:90])


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    base = base_dir()
    base.mkdir(exist_ok=True)
    python = ensure_venv(base)
    ensure_ffmpeg(base)
    versions = f"import importlib.metadata as m; print({{p: m.version(p) for p in {PACKAGES!r}}})"
    log.info("paquetes: %s", run([str(python), "-c", versions]))


if __name__ == "__main__":
    main()
