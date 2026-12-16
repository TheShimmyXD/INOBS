"""Hito en la VM: abre la ventana grabando en bench/muestras y mide el MP4 al cerrarla.

Uso, dentro de Windows y desde la raíz del proyecto:
    python bench/ventana_w11.py

Apunta la carpeta de salida a ``bench/muestras`` (en local_settings.json,
que la subida del repositorio regenera), así nada se escribe en Videos de Windows. Al
cerrar la ventana corre ``bench/hito.py`` sobre el MP4 nuevo de esta corrida, que deja el
informe en ``bench/resultados``. Si no hubo grabación nueva, sale con 1.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import save_output_folder  # noqa: E402

SAMPLES = ROOT / "bench" / "muestras"

log = logging.getLogger("ventana_w11")


def new_mp4s(since: float) -> list[Path]:
    """MP4 de bench/muestras modificados desde ``since``, el más reciente al final."""
    found = [p for p in SAMPLES.glob("*.mp4") if p.stat().st_mtime >= since]
    return sorted(found, key=lambda p: p.stat().st_mtime)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    SAMPLES.mkdir(parents=True, exist_ok=True)
    if not save_output_folder(str(SAMPLES)):
        return 1
    started = time.time()
    log.info("Ventana abierta: graba, para y ciérrala para medir.")
    subprocess.run([sys.executable, str(ROOT / "main.py")], cwd=ROOT, check=False)

    recorded = new_mp4s(started)
    if not recorded:
        log.error("No hay MP4 nuevo en bench/muestras.")
        return 1
    log.info("Grabaciones de esta corrida: %s", ", ".join(p.name for p in recorded))
    hito = [sys.executable, str(ROOT / "bench" / "hito.py"), str(recorded[-1])]
    return subprocess.run(hito, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
