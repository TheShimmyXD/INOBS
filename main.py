from __future__ import annotations

from logging_config import setup_logging


def main() -> None:
    setup_logging()
    # Antes de abrir ventanas: la barra de tareas agrupa a INOBS con su acceso, no con Python.
    from services._07_service_windows_shell import set_app_id

    set_app_id()
    # Import diferido: el logging queda configurado antes de cargar Qt y los módulos.
    from ui._00_ui_main import run_app

    run_app()


if __name__ == "__main__":
    main()
