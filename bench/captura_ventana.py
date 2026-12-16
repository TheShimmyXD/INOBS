"""Captura offscreen de la ventana en sus estados principales.

Uso: .venv/bin/python bench/captura_ventana.py [--docs]
Escribe bench/muestras/ventana_<estado>_<tema>.png (con --docs, en claro y oscuro). No abre el motor:
los estados se fijan en la máquina de estados y la carpeta de salida apunta a
bench/muestras/ (no a Videos). Con --docs escribe además, para el README,
docs/captura-<light|dark>.png (grabando) y docs/logo-<light|dark>.png (256 px); para
eso usa la plataforma de la sesión (Wayland o X11), la única que pinta la paleta real
de GNOME y su tema oscuro, con la ventana fuera de la pantalla.
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from config import AppConfig  # noqa: E402
from ui._00_ui_main import MainWindow  # noqa: E402
from ui.blocks.logo import logo_pixmap  # noqa: E402

SAMPLES = ROOT / "bench" / "muestras"
DOCS = ROOT / "docs"
log = logging.getLogger("captura_ventana")
NOW_NAME = "INOBS_2026-12-16_10-30-00.mp4"
DOCS_STATE = "grabando"
# En el README no va la ruta real del equipo, sino la de un usuario cualquiera.
DOCS_FOLDER = "/home/usuario/Vídeos"
THEME_WAIT_S = 3.0
THEMES = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}
LOGO_SIZE = 256


def capture_states(app: QApplication, theme: str, docs: bool) -> None:
    """Recorre los estados en una ventana nueva y guarda una captura de cada uno."""
    window = MainWindow(config=AppConfig())
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    page = window._pages["recorder"]
    coord = page._coordinator
    coord._chosen = str(SAMPLES)  # antes del primer ciclo: la búsqueda de cortes mira aquí
    window.show()
    app.processEvents()

    def shot(name: str) -> None:
        coord.state_changed.emit(coord.snapshot())
        if docs:
            page._folder.setText(f"Carpeta: {DOCS_FOLDER}")
        app.processEvents()
        image = window.grab()
        path = SAMPLES / f"ventana_{name}_{theme}.png"
        image.save(str(path))
        log.info("Captura: %s", path.relative_to(ROOT))
        if docs and name == DOCS_STATE:
            target = DOCS / f"captura-{theme}.png"
            image.save(str(target))
            log.info("Para el README: %s", target.relative_to(ROOT))

    shot("reposo")
    logic = coord.logic
    logic.start(SAMPLES, dt.datetime(2026, 12, 16, 10, 30))
    logic.engine_started()
    coord.state_changed.emit(coord.snapshot())
    page._elapsed.setText("01:23")
    shot("grabando")
    logic.stop()
    logic.saved(SAMPLES / NOW_NAME)
    shot("guardado")
    logic.start(SAMPLES, dt.datetime(2026, 12, 16, 10, 31))
    logic.failed("Cancelaste el diálogo de compartir pantalla.")
    shot("error")
    window.close()


def wait_for_scheme(app: QApplication, dark: bool) -> bool:
    """Espera a que la paleta cambie: el tema de GNOME llega por el portal, sin aviso."""
    deadline = time.monotonic() + THEME_WAIT_S
    while time.monotonic() < deadline:
        app.processEvents()
        if (app.palette().color(QPalette.ColorRole.Window).lightness() < 128) == dark:
            return True
        time.sleep(0.05)
    log.error("La paleta no cambió a %s: no se captura.", "oscuro" if dark else "claro")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--docs", action="store_true", help="también las imágenes del README")
    parser.add_argument("--theme", choices=THEMES, help="un solo tema (uso interno de --docs)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    SAMPLES.mkdir(parents=True, exist_ok=True)
    if args.docs and args.theme is None:
        # Un proceso por tema: Qt no repinta bien si el tema cambia dentro del mismo.
        DOCS.mkdir(exist_ok=True)
        for theme in THEMES:
            done = subprocess.run([sys.executable, __file__, "--docs", "--theme", theme])
            if done.returncode != 0:
                return done.returncode
        return 0
    theme = args.theme or "light"
    if not args.docs:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication(sys.argv)
    if args.docs:
        app.styleHints().setColorScheme(THEMES[theme])
        if not wait_for_scheme(app, dark=theme == "dark"):
            return 1
    capture_states(app, theme, args.docs)
    if args.docs:
        target = DOCS / f"logo-{theme}.png"
        logo_pixmap(LOGO_SIZE, dark=theme == "dark", pixel_ratio=1.0).save(str(target))
        log.info("Logo: %s", target.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
