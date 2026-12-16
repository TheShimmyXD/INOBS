"""Carpeta de salida predeterminada: la de Videos del usuario en cada sistema."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path, PurePosixPath

# Carpeta conocida de Windows para Videos (FOLDERID_Videos).
FOLDERID_VIDEOS = "18989B1D-99B5-455B-841C-AB7C74E4DDFC"


def parse_xdg_videos(text: str, home: Path) -> Path | None:
    """Lee XDG_VIDEOS_DIR de un ``user-dirs.dirs``; None si no está o apunta a la casa."""
    match = re.search(r'^XDG_VIDEOS_DIR="([^"]*)"', text, re.MULTILINE)
    if not match:
        return None
    value = match.group(1).replace("$HOME", home.as_posix())
    # XDG solo existe en Linux: la ruta se valida como POSIX en cualquier sistema.
    return Path(value) if PurePosixPath(value).is_absolute() and Path(value) != home else None


def _linux_videos(home: Path) -> Path | None:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    dirs_file = config / "user-dirs.dirs"
    if not dirs_file.exists():
        return None
    return parse_xdg_videos(dirs_file.read_text(encoding="utf-8", errors="replace"), home)


def _windows_videos() -> Path | None:
    import ctypes
    import uuid
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    uid = uuid.UUID(FOLDERID_VIDEOS)
    data4 = (ctypes.c_ubyte * 8).from_buffer_copy(uid.bytes[8:])
    guid = GUID(uid.fields[0], uid.fields[1], uid.fields[2], data4)
    out = ctypes.c_wchar_p()
    result = ctypes.windll.shell32.SHGetKnownFolderPath(  # type: ignore[attr-defined]
        ctypes.byref(guid), 0, None, ctypes.byref(out)
    )
    try:
        return Path(out.value) if result == 0 and out.value else None
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)  # type: ignore[attr-defined]


def default_videos_dir() -> Path:
    """Videos del usuario (en Linux respeta XDG, p. ej. ~/Vídeos); si no, la casa."""
    home = Path.home()
    found = _windows_videos() if sys.platform == "win32" else _linux_videos(home)
    if found:
        return found
    fallback = home / "Videos"
    return fallback if fallback.is_dir() else home


def list_folder(folder: Path) -> list[Path]:
    """Archivos de ``folder`` (sin subcarpetas); vacío si no existe o no se puede leer."""
    try:
        return [p for p in folder.iterdir() if p.is_file()]
    except OSError:
        return []
