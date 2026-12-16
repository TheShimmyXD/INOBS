from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from services._01_service_engine import EngineError

logger = logging.getLogger(__name__)


class EngineWorker(QObject):
    """
    Worker de la grabadora: corre una operación del motor (start, stop o recover) en un
    hilo secundario. ``start`` bloquea hasta que la captura corre (en Linux, con el
    diálogo del portal) y ``stop`` hasta que el MP4 queda escrito: nunca en el hilo de
    la interfaz.

    SEÑALES
    -------
    finished(dict)
        _request_id : int
        op          : str          "start", "stop" o "recover"
        ok          : bool
        path        : Path | None  el MP4 escrito (stop, recover)
        message     : str          motivo del fallo, apto para el usuario
    """

    finished = Signal(object)

    def __init__(self, op: str, action: Callable[[], Path | None], request_id: int) -> None:
        super().__init__()
        self._op = op
        self._action = action
        self._request_id = request_id

    @Slot()
    def run(self) -> None:
        path: Path | None = None
        try:
            path = self._action()
            ok, message = True, ""
        except EngineError as exc:
            ok, message = False, str(exc)
        except Exception:
            # Frontera del hilo: una excepción aquí mataría el worker sin avisar a la UI.
            logger.exception("Fallo inesperado del motor en '%s'", self._op)
            ok, message = False, "Error inesperado del motor. Revisa el log."
        self.finished.emit(
            {
                "_request_id": self._request_id,
                "op": self._op,
                "ok": ok,
                "path": path,
                "message": message,
            }
        )
