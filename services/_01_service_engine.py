"""Contrato común de los motores de captura y su registro por sistema.

Cada sistema tiene un motor propio (Linux: portal + GStreamer; Windows: dxcam +
pyaudiowpatch) que cumple ``CaptureEngine``. Solo los motores conocen PipeWire, WASAPI,
GStreamer y ffmpeg; el resto de la app habla con este contrato.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Protocol


class EngineError(RuntimeError):
    """Fallo del motor con un mensaje apto para mostrar al usuario."""


class CaptureEngine(Protocol):
    """Graba pantalla, audio del sistema y micrófono a un MP4.

    ``start`` bloquea hasta que la captura corre de verdad (en Linux incluye el diálogo
    del portal) y lanza ``EngineError`` si no puede. ``stop`` cierra las fuentes, escribe
    el MP4 en la ruta dada a ``start`` y la devuelve. Si el proceso muere a mitad, los
    intermedios aguantan y ``recover`` los pasa al MP4. Ambos se llaman desde un worker,
    nunca desde el hilo de la interfaz.
    """

    def start(self, output: Path) -> None: ...

    def stop(self) -> Path: ...

    def is_recording(self) -> bool: ...

    def recover(self, output: Path) -> Path:
        """Pasa a ``output`` (MP4) los intermedios que dejó un corte; ``EngineError`` si no hay."""
        ...


# Registro: prefijo de sys.platform -> fábrica del motor. Cada motor agrega su entrada.
ENGINES: dict[str, Callable[[], CaptureEngine]] = {}


def create_engine(platform: str = sys.platform) -> CaptureEngine:
    """Motor del sistema actual; ``EngineError`` si no hay uno registrado."""
    for prefix, factory in ENGINES.items():
        if platform.startswith(prefix):
            return factory()
    raise EngineError(f"INOBS todavía no tiene motor de captura para '{platform}'.")
