from __future__ import annotations

import datetime as dt
import logging
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from config import AppConfig, load_output_folder, save_output_folder
from core.worker_runner import RequestSequence, start_worker, stop_thread
from logic._01_logic_recording import (
    RecordingLogic,
    RecordingState,
    format_elapsed,
    pending_recoveries,
    resolve_output_folder,
)
from modules.mod_02_recorder.workers._02_worker_recorder import EngineWorker
from services._01_service_engine import CaptureEngine, EngineError, create_engine
from services._02_service_output import default_videos_dir, list_folder

log = logging.getLogger(__name__)

TICK_MS = 500
LOST_MESSAGE = "La captura se cortó sola a los {elapsed}: se guardó lo grabado hasta ese momento."


def _default_engine() -> CaptureEngine:
    # Importar los motores los registra en ENGINES; create_engine elige el del sistema.
    import services._04_service_linux_engine  # noqa: F401
    import services._06_service_windows_engine  # noqa: F401

    return create_engine()


class RecorderCoordinator(QObject):
    """
    Coordinador de la grabadora.

    Responsabilidades
    -----------------
    1. Crear el motor del sistema la primera vez que hace falta.
    2. Correr start, stop y recover del motor en un worker y llevar la máquina de estados.
    3. Contar el tiempo grabado, recordar la carpeta elegida y buscar
       grabaciones cortadas al abrir.
    4. Vigilar el motor en cada tic: si la captura muere mientras graba, parar y guardar
       lo que haya en vez de seguir con la imagen congelada.

    SEÑALES
    -------
    state_changed(dict)        -> snapshot(): estado, carpeta, archivos y mensaje
    elapsed_changed(str)       -> tiempo grabado, "MM:SS"
    recoveries_found(list)     -> MP4 que se pueden recuperar (rutas de salida)
    """

    state_changed = Signal(object)
    elapsed_changed = Signal(str)
    recoveries_found = Signal(object)

    def __init__(
        self,
        config: AppConfig,
        engine_factory: Callable[[], CaptureEngine] | None = None,
        videos_dir: Path | None = None,
        settings_path: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self.logic = RecordingLogic()
        self._engine_factory = engine_factory or _default_engine
        self._engine: CaptureEngine | None = None
        self._default_folder = videos_dir or default_videos_dir()
        self._settings_path = settings_path
        self._chosen = load_output_folder(settings_path)
        self._clock = clock
        self._started_at = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._on_tick)

        # Se guarda la referencia al worker: sin ella Python podría liberarlo
        # mientras el hilo todavía lo está ejecutando.
        self._thread: QThread | None = None
        self._worker: EngineWorker | None = None
        self._requests = RequestSequence()

    # -- Consultas ---------------------------------------------

    @property
    def folder(self) -> Path:
        """La carpeta elegida si sigue existiendo; si no, Videos."""
        chosen = resolve_output_folder(self._chosen, self._default_folder)
        return chosen if chosen.is_dir() else self._default_folder

    def is_busy(self) -> bool:
        return self.logic.is_busy()

    def snapshot(self) -> dict:
        return {
            "state": self.logic.state.value,
            "folder": self.folder,
            "output_path": self.logic.output_path,
            "last_saved": self.logic.last_saved,
            "message": self.logic.error_message,
        }

    # -- API pública -------------------------------------------

    def record(self) -> None:
        if not self.logic.start(self.folder, dt.datetime.now())["ok"]:
            return
        output = self.logic.output_path
        assert output is not None
        engine = self._get_engine()
        if engine is None:
            return
        self._launch("start", lambda: engine.start(output))

    def stop(self) -> None:
        if self._engine is None or not self.logic.stop()["ok"]:
            return
        self._timer.stop()
        engine = self._engine
        self._launch("stop", engine.stop)

    def set_folder(self, folder: str) -> None:
        """Carpeta elegida con "Elegir carpeta..."; se recuerda entre sesiones."""
        if self.is_busy() or not folder:
            return
        self._chosen = folder
        save_output_folder(folder, self._settings_path)
        self.state_changed.emit(self.snapshot())

    def check_recoveries(self) -> None:
        """Busca en la carpeta de salida grabaciones que un corte dejó sin MP4."""
        found = pending_recoveries(list_folder(self.folder))
        if found:
            self.recoveries_found.emit(found)

    def recover(self, outputs: list[Path]) -> None:
        if not outputs or not self.logic.recover()["ok"]:
            return
        engine = self._get_engine()
        if engine is None:
            return

        def recover_all() -> Path:
            for output in outputs:
                engine.recover(output)
            return outputs[-1]

        self._launch("recover", recover_all)

    def close(self) -> None:
        """Libera el hilo; la ventana no deja cerrar mientras graba."""
        self._timer.stop()
        stop_thread(self._thread)

    # -- Handlers ----------------------------------------------

    def _on_finished(self, payload: object) -> None:
        if not isinstance(payload, dict) or not self._requests.is_current(payload):
            return
        if not payload["ok"]:
            self._timer.stop()
            self.logic.failed(payload["message"])
        elif payload["op"] == "start":
            self.logic.engine_started()
            self._started_at = self._clock()
            self._emit_elapsed()
            self._timer.start()
        else:
            self.logic.saved(payload["path"])
        self.state_changed.emit(self.snapshot())

    def _on_tick(self) -> None:
        self._emit_elapsed()
        engine = self._engine
        if self.logic.state is not RecordingState.RECORDING or engine is None:
            return
        if engine.is_recording():
            return
        elapsed = format_elapsed(self._clock() - self._started_at)
        log.warning("La captura dejó de grabar a los %s; se para y se guarda.", elapsed)
        if not self.logic.engine_lost(LOST_MESSAGE.format(elapsed=elapsed))["ok"]:
            return
        self._timer.stop()
        self._launch("stop", engine.stop)

    def _emit_elapsed(self) -> None:
        if self.logic.state is RecordingState.RECORDING:
            self.elapsed_changed.emit(format_elapsed(self._clock() - self._started_at))

    # -- Helpers -----------------------------------------------

    def _get_engine(self) -> CaptureEngine | None:
        if self._engine is None:
            try:
                self._engine = self._engine_factory()
            except EngineError as exc:
                self.logic.failed(str(exc))
                self.state_changed.emit(self.snapshot())
                return None
        return self._engine

    def _launch(self, op: str, action: Callable[[], Path | None]) -> None:
        self.state_changed.emit(self.snapshot())
        worker = self._worker = EngineWorker(op, action, self._requests.next())
        self._thread = start_worker(
            self, worker, on_done=self._on_finished, on_cleared=self._clear_refs
        )

    def _clear_refs(self) -> None:
        self._thread = None
        self._worker = None
