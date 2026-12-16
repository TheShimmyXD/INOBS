"""Estado de la grabación, nombre del archivo y carpeta de salida. Sin PySide6."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from enum import StrEnum
from pathlib import Path

FILE_PREFIX = "INOBS_"
FILE_SUFFIX = ".mp4"
STAMP_FORMAT = "%Y-%m-%d_%H-%M-%S"


class RecordingState(StrEnum):
    IDLE = "IDLE"  # lista para grabar
    STARTING = "STARTING"  # el motor está arrancando (diálogo del portal en Linux)
    RECORDING = "RECORDING"  # grabando
    STOPPING = "STOPPING"  # el motor cierra y escribe el MP4
    RECOVERING = "RECOVERING"  # pasa a MP4 lo que dejó una grabación cortada
    ERROR = "ERROR"  # falló el arranque, la grabación o el guardado


def output_name(now: dt.datetime) -> str:
    """INOBS_AAAA-MM-DD_HH-MM-SS.mp4 con la hora local de ``now``."""
    return f"{FILE_PREFIX}{now.strftime(STAMP_FORMAT)}{FILE_SUFFIX}"


def unique_output_path(
    folder: Path, now: dt.datetime, exists: Callable[[Path], bool] = Path.exists
) -> Path:
    """Ruta en ``folder`` que no pisa ningún archivo: agrega _2, _3... si ya existe."""
    base = folder / output_name(now)
    if not exists(base):
        return base
    stem = base.stem
    counter = 2
    while exists(candidate := folder / f"{stem}_{counter}{FILE_SUFFIX}"):
        counter += 1
    return candidate


def resolve_output_folder(chosen: str | None, default: Path) -> Path:
    """La carpeta elegida por el usuario si la hay; si no, la predeterminada (Videos)."""
    text = (chosen or "").strip()
    return Path(text).expanduser() if text else default


def format_elapsed(seconds: float) -> str:
    """Tiempo grabado para el contador: MM:SS, y H:MM:SS desde la primera hora."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def pending_recoveries(files: Iterable[Path]) -> list[Path]:
    """
    MP4 que se pueden recuperar: un ``INOBS_*.mkv`` sin su ``.mp4`` al lado.

    Los dos motores dejan los intermedios como ``<salida>.mkv`` y solo los borran si el
    MP4 salió; si el MKV sigue solo, la grabación se cortó. Devuelve las rutas de
    salida que ``recover`` debe escribir, en orden.
    """
    present = set(files)
    return sorted(
        path.with_suffix(FILE_SUFFIX)
        for path in present
        if path.suffix == ".mkv"
        and path.name.startswith(FILE_PREFIX)
        and path.with_suffix(FILE_SUFFIX) not in present
    )


class RecordingLogic:
    """
    MÁQUINA DE ESTADOS - GRABACIÓN

    IDLE / ERROR
        -> start(folder, now)          -> STARTING   (fija la ruta de salida)
    STARTING
        -> engine_started()            -> RECORDING
    RECORDING
        -> stop()                      -> STOPPING
        -> engine_lost(message)        -> STOPPING   (la captura se cortó sola: se guarda
                                                      lo grabado y el aviso queda visible)
    STOPPING
        -> saved(path)                 -> IDLE       (recuerda el último archivo)
    IDLE / ERROR
        -> recover()                   -> RECOVERING
    RECOVERING
        -> saved(path)                 -> IDLE       (el MP4 recuperado)
    STARTING / RECORDING / STOPPING / RECOVERING
        -> failed(message)             -> ERROR

    REGLAS
    - Sin PySide6 ni sistema de archivos: ``exists`` se inyecta para las pruebas.
    - Una transición inválida no cambia el estado y devuelve ok=False.
    """

    def __init__(self, exists: Callable[[Path], bool] = Path.exists) -> None:
        self.state = RecordingState.IDLE
        self.output_path: Path | None = None
        self.last_saved: Path | None = None
        self.error_message = ""
        self._exists = exists

    # -- API pública -------------------------------------------

    def start(self, folder: Path, now: dt.datetime) -> dict:
        if self.state not in (RecordingState.IDLE, RecordingState.ERROR):
            return self._reject("start")
        self.output_path = unique_output_path(folder, now, self._exists)
        self.error_message = ""
        return self._move(RecordingState.STARTING)

    def engine_started(self) -> dict:
        if self.state is not RecordingState.STARTING:
            return self._reject("engine_started")
        return self._move(RecordingState.RECORDING)

    def stop(self) -> dict:
        if self.state is not RecordingState.RECORDING:
            return self._reject("stop")
        return self._move(RecordingState.STOPPING)

    def engine_lost(self, message: str) -> dict:
        """La captura murió mientras grababa: se para y se guarda lo que haya, con aviso."""
        if self.state is not RecordingState.RECORDING:
            return self._reject("engine_lost")
        self.error_message = message
        return self._move(RecordingState.STOPPING)

    def recover(self) -> dict:
        if self.state not in (RecordingState.IDLE, RecordingState.ERROR):
            return self._reject("recover")
        self.error_message = ""
        return self._move(RecordingState.RECOVERING)

    def saved(self, path: Path) -> dict:
        if self.state not in (RecordingState.STOPPING, RecordingState.RECOVERING):
            return self._reject("saved")
        self.last_saved = path
        self.output_path = None
        return self._move(RecordingState.IDLE)

    def failed(self, message: str) -> dict:
        if not self.is_busy():
            return self._reject("failed")
        self.error_message = message
        return self._move(RecordingState.ERROR)

    def is_busy(self) -> bool:
        """Hay una operación del motor en curso: no se graba, no se cambia la carpeta."""
        return self.state not in (RecordingState.IDLE, RecordingState.ERROR)

    # -- Internos ----------------------------------------------

    def _move(self, state: RecordingState) -> dict:
        self.state = state
        return {"ok": True, "state": state.value, "output_path": self.output_path}

    def _reject(self, action: str) -> dict:
        return {
            "ok": False,
            "state": self.state.value,
            "output_path": self.output_path,
            "message": f"'{action}' no se permite en {self.state.value}",
        }
