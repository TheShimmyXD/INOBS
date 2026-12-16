"""Crea el acceso de INOBS en el menú Inicio de Windows, con su ícono. Sin administrador.

Uso (lo llama install.bat; se puede repetir, reemplaza el acceso):
    .venv\\Scripts\\python shortcut.py

El ícono se dibuja desde el logo (ui/blocks/logo.py) en todos sus tamaños y queda en
resources/inobs.ico. El acceso abre ``pythonw.exe main.py`` del entorno virtual, sin consola,
y lleva el AppUserModelID que main.py le da al proceso: así la barra de tareas muestra la
ventana como INOBS y no como Python.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication, QPixmap  # noqa: E402

from logging_config import setup_logging  # noqa: E402
from paths import APP_ICON_ICO, ROOT  # noqa: E402
from services._07_service_windows_shell import create_start_menu_shortcut, ico_bytes  # noqa: E402
from ui.blocks.logo import ICON_SIZES, logo_pixmap  # noqa: E402

DESCRIPTION = "Grabadora de pantalla mínima"

log = logging.getLogger("inobs.shortcut")


def png_bytes(pixmap: QPixmap) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(buffer.data())


def write_icon(path: Path = APP_ICON_ICO) -> Path:
    _app = QGuiApplication.instance() or QGuiApplication([])
    images = [(size, png_bytes(logo_pixmap(size, pixel_ratio=1.0))) for size in ICON_SIZES]
    path.write_bytes(ico_bytes(images))
    return path


def main() -> int:
    setup_logging()
    if sys.platform != "win32":
        log.error("El acceso del menú Inicio solo se crea en Windows.")
        return 1
    icon = write_icon()
    target = Path(sys.executable).with_name("pythonw.exe")
    if not target.exists():
        log.error("No se encontró %s; corre este script con el Python del .venv.", target)
        return 1
    link = create_start_menu_shortcut("INOBS", target, "main.py", ROOT, icon, DESCRIPTION)
    log.info("Acceso creado: %s", link)
    return 0


if __name__ == "__main__":
    sys.exit(main())
