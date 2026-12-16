from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.blocks.message import confirm, message_box

# Texto de estado por valor de RecordingState (la UI no importa la lógica).
STATUS_TEXT = {
    "IDLE": "Listo para grabar",
    "STARTING": "Abriendo la captura...",
    "RECORDING": "Grabando",
    "STOPPING": "Guardando el video...",
    "RECOVERING": "Recuperando la grabación cortada...",
    "ERROR": "No se pudo grabar",
}
STATUS_COLOR = {"RECORDING": "#c62828", "ERROR": "#c62828"}
RECORD_STYLE = (
    "QPushButton { background: #c62828; color: white; font-weight: 700; border-radius: 6px; }"
    "QPushButton:disabled { background: #e0a0a0; }"
)


class RecorderWidget(QWidget):
    """
    Pantalla única de INOBS: Grabar / Parar, contador, carpeta de salida y último archivo.

    Solo habla con el coordinador inyectado; no conoce motores ni archivos.
    """

    def __init__(self, coordinator, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._coordinator = coordinator
        self._build_ui()
        coordinator.state_changed.connect(self._render)
        coordinator.elapsed_changed.connect(self._elapsed.setText)
        coordinator.recoveries_found.connect(self._offer_recovery)
        self._render(coordinator.snapshot())
        # Al abrir: si un corte dejó una grabación sin MP4, se ofrece recuperarla.
        QTimer.singleShot(0, coordinator.check_recoveries)

    # -- Construcción ------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        self._status = QLabel()
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._elapsed = QLabel("00:00")
        self._elapsed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._elapsed.setStyleSheet("font-size: 34px; font-weight: 600; font-family: monospace;")
        self._message = QLabel()
        self._message.setWordWrap(True)
        self._message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message.setStyleSheet("color: #c62828;")

        self._record = QPushButton("Grabar")
        self._record.setStyleSheet(RECORD_STYLE)
        self._stop = QPushButton("Parar")
        for button in (self._record, self._stop):
            button.setMinimumHeight(44)
        self._record.clicked.connect(self._coordinator.record)
        self._stop.clicked.connect(self._coordinator.stop)
        buttons = QHBoxLayout()
        buttons.addWidget(self._record)
        buttons.addWidget(self._stop)

        self._saved = QLabel()
        self._saved.setWordWrap(True)
        self._saved.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._folder = QLabel()
        self._folder.setWordWrap(True)
        self._folder.setStyleSheet("color: palette(placeholder-text);")
        self._choose = QPushButton("Elegir carpeta...")
        self._open = QPushButton("Abrir carpeta")
        self._choose.clicked.connect(self._choose_folder)
        self._open.clicked.connect(self._open_folder)
        folder_buttons = QHBoxLayout()
        folder_buttons.addWidget(self._choose)
        folder_buttons.addWidget(self._open)

        root.addWidget(self._status)
        root.addWidget(self._elapsed)
        root.addWidget(self._message)
        root.addLayout(buttons)
        root.addWidget(self._saved)
        root.addStretch(1)
        root.addWidget(self._folder)
        root.addLayout(folder_buttons)

    # -- Render ------------------------------------------------

    def _render(self, snap: dict) -> None:
        state = snap["state"]
        color = STATUS_COLOR.get(state, "palette(window-text)")
        self._status.setText(STATUS_TEXT.get(state, state))
        self._status.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {color};")
        self._message.setText(snap["message"])
        self._message.setVisible(bool(snap["message"]))
        if state in ("IDLE", "ERROR", "STARTING"):
            self._elapsed.setText("00:00")

        idle = state in ("IDLE", "ERROR")
        self._record.setEnabled(idle)
        self._stop.setEnabled(state == "RECORDING")
        self._choose.setEnabled(idle)

        saved: Path | None = snap["last_saved"]
        self._saved.setText(f"Guardado: {saved.name}" if saved else "")
        self._saved.setToolTip(str(saved) if saved else "")
        self._saved.setVisible(saved is not None)
        self._folder.setText(f"Carpeta: {snap['folder']}")

    # -- Acciones ----------------------------------------------

    def _choose_folder(self) -> None:
        start = str(self._coordinator.folder)
        folder = QFileDialog.getExistingDirectory(self, "Carpeta de las grabaciones", start)
        if folder:
            self._coordinator.set_folder(folder)

    def _open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._coordinator.folder)))

    def _offer_recovery(self, outputs: list[Path]) -> None:
        names = "\n".join(path.with_suffix(".mkv").name for path in outputs)
        question = (
            f"Quedaron grabaciones cortadas (INOBS se cerró mientras grababa):\n\n{names}\n\n"
            "¿Recuperarlas como MP4?"
        )
        if confirm(self, "Grabación cortada", question):
            self._coordinator.recover(outputs)

    # -- Cierre ------------------------------------------------

    def confirm_close(self) -> bool:
        """La ventana principal pregunta antes de cerrar: no se cierra a mitad de grabar."""
        if not self._coordinator.is_busy():
            return True
        message_box(self, "INOBS", "Para la grabación con «Parar» antes de cerrar.", "warning")
        return False

    def closeEvent(self, event) -> None:  # noqa: N802 (nombre impuesto por Qt)
        self._coordinator.close()
        super().closeEvent(event)
