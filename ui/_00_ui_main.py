from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import AppConfig, load_app_config
from logic._00_logic_main import MainLogic
from services._07_service_windows_shell import set_window_app_id
from ui.blocks.logo import app_icon

logger = logging.getLogger(__name__)

WINDOW_TITLE = "INOBS"
# Con un solo módulo la ventana es una ventanita sin menú lateral.
COMPACT_SIZE = (380, 330)


class MainWindow(QWidget):
    """
    Ventana principal: menú lateral de módulos y área de trabajo.

    Es la RAÍZ DE COMPOSICIÓN de la aplicación: crea una sola vez los objetos
    compartidos (configuración, gestores) y construye cada módulo inyectándole
    su coordinador. Ninguna UI de módulo crea gestores ni servicios.
    """

    def __init__(self, config: AppConfig, is_admin: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self._is_admin = is_admin
        self.logic = MainLogic(is_admin=is_admin)
        self._pages: dict[str, QWidget] = {}
        self._single = len(self.logic.get_navigation_items()) == 1

        self.setWindowTitle(WINDOW_TITLE)
        self._configure_geometry()
        self._build_ui()
        self._build_navigation()

        default_id = self.logic.get_default_module_id()
        if default_id:
            self._load_module(default_id)

    # -- Construcción de la interfaz ---------------------------

    def _configure_geometry(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(960, 600)
            return
        geo = screen.geometry()
        width, height = COMPACT_SIZE if self._single else (geo.width() // 2, geo.height() // 2)
        self.setMinimumSize(width, height)
        self.resize(width, height)
        self.move(geo.x() + (geo.width() - width) // 2, geo.y() + (geo.height() - height) // 2)

    def _build_ui(self) -> None:
        if self._single:
            root = QVBoxLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            self.workspace_stack = QStackedWidget()
            root.addWidget(self.workspace_stack)
            return
        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        self.sidebar = QFrame()
        self.sidebar.setFrameShape(QFrame.Shape.StyledPanel)
        self.sidebar_layout = QVBoxLayout(self.sidebar)
        self.sidebar_layout.setSpacing(8)
        title = QLabel("MÓDULOS")
        title.setStyleSheet("font-size: 14px; font-weight: 700;")
        self.sidebar_layout.addWidget(title)
        self.sidebar_layout.addStretch(1)

        self.workspace = QFrame()
        self.workspace.setFrameShape(QFrame.Shape.StyledPanel)
        workspace_layout = QVBoxLayout(self.workspace)
        self.workspace_title = QLabel("")
        self.workspace_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.workspace_title.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.workspace_hint = QLabel("")
        self.workspace_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.workspace_hint.setWordWrap(True)
        self.workspace_hint.setStyleSheet("font-size: 12px; color: #777;")
        self.workspace_stack = QStackedWidget()
        workspace_layout.addWidget(self.workspace_title)
        workspace_layout.addWidget(self.workspace_hint)
        workspace_layout.addWidget(self.workspace_stack)

        root.addWidget(self.sidebar, 1)
        root.addWidget(self.workspace, 3)

    def _build_navigation(self) -> None:
        if self._single:
            return
        for item in self.logic.get_navigation_items():
            button = QPushButton(item.label)
            button.setToolTip(item.description)
            button.setMinimumHeight(42)
            button.clicked.connect(lambda _=False, mid=item.module_id: self._load_module(mid))
            self.sidebar_layout.insertWidget(self.sidebar_layout.count() - 1, button)

    # -- Navegación --------------------------------------------

    def _load_module(self, module_id: str) -> None:
        payload = self.logic.open_module(module_id)
        if not payload["ok"]:
            logger.warning("Módulo desconocido: %s", module_id)
            return
        if not self._single:
            self.workspace_title.setText(payload["title"])
            self.workspace_hint.setText(payload["description"])

        page = self._pages.get(module_id)
        if page is None:
            page = self._create_module_widget(module_id)
            self._pages[module_id] = page
            self.workspace_stack.addWidget(page)
        self.workspace_stack.setCurrentWidget(page)

    def _create_module_widget(self, module_id: str) -> QWidget:
        # Los imports van dentro de cada rama: un módulo se carga solo al abrirlo.
        # new_module.py agrega ramas antes del marcador.

        if module_id == "recorder":
            from modules.mod_02_recorder._02_coordinator import (
                RecorderCoordinator,
            )
            from modules.mod_02_recorder.ui._02_ui_recorder import RecorderWidget

            coordinator = RecorderCoordinator(config=self._config)
            return RecorderWidget(coordinator=coordinator)

        # [python-programmer:module-factory]

        placeholder = QLabel(f"Módulo '{module_id}' - próximamente.")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return placeholder

    # -- Cierre ------------------------------------------------

    def closeEvent(self, event) -> None:  # noqa: N802 (nombre impuesto por Qt)
        # Una página puede negarse a cerrar (la grabadora, mientras graba).
        for page in self._pages.values():
            confirm_close = getattr(page, "confirm_close", None)
            if confirm_close is not None and not confirm_close():
                event.ignore()
                return
        # Cada página de módulo libera sus hilos y navegadores en su propio closeEvent.
        for page in self._pages.values():
            page.close()
        super().closeEvent(event)


# -- Punto de entrada ------------------------------------------


def run_app() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setWindowIcon(app_icon())
    window = MainWindow(config=load_app_config())
    # Con el Python de la Tienda la barra de tareas mostraría la ventana como Python.
    hwnd = int(window.winId())
    set_window_app_id(hwnd)
    window.show()
    code = app.exec()
    set_window_app_id(hwnd, None)
    sys.exit(code)
