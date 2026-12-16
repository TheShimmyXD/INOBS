from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

from paths import APP_SETTINGS_JSON, LOCAL_SETTINGS_JSON

logger = logging.getLogger(__name__)


# -- Coerción tolerante de valores leídos del JSON -------------


def as_int(value: object, default: int) -> int:
    """Entero > 0 o el valor por defecto."""
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def as_float(value: object, default: float) -> float:
    """Flotante >= 0 o el valor por defecto."""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return number if number >= 0 else default


def as_str(value: object, default: str) -> str:
    """Cadena no vacía o el valor por defecto."""
    text = str(value).strip() if value is not None else ""
    return text or default


# -- Configuración del navegador -------------------------------


@dataclass(slots=True)
class BrowserConfig:
    """Tiempos de espera de Selenium, en segundos."""

    page_timeout: int = 30
    element_wait: int = 10

    @classmethod
    def from_dict(cls, data: object) -> BrowserConfig:
        base = cls()
        if not isinstance(data, dict):
            return base
        return cls(
            page_timeout=as_int(data.get("page_timeout"), base.page_timeout),
            element_wait=as_int(data.get("element_wait"), base.element_wait),
        )


# -- Configuración global --------------------------------------


@dataclass(slots=True)
class AppConfig:
    """
    Configuración inyectable de la aplicación (fuente única).

    Campos
    ------
    headless : abre el navegador en segundo plano.
    debug    : eleva el logger de los servicios a DEBUG (ver level_from_debug).
    browser  : tiempos de espera de Selenium.

    Las secciones faltantes en el JSON toman sus valores por defecto.
    """

    headless: bool = False
    debug: bool = False
    browser: BrowserConfig = field(default_factory=BrowserConfig)

    @classmethod
    def from_dict(cls, data: object) -> AppConfig:
        if not isinstance(data, dict):
            return cls()
        return cls(
            headless=bool(data.get("headless", False)),
            debug=bool(data.get("debug", False)),
            browser=BrowserConfig.from_dict(data.get("browser")),
        )

    def to_dict(self) -> dict:
        return asdict(self)


# -- Carga y guardado ------------------------------------------


def _read_json(path: Path) -> object:
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("No se pudo leer %s: %s", path.name, exc)
    return None


def load_app_config(path: Path | None = None) -> AppConfig:
    """Lee app_settings.json y devuelve un AppConfig (valores por defecto si falla)."""
    return AppConfig.from_dict(_read_json(path or APP_SETTINGS_JSON))


def save_app_config(config: AppConfig, path: Path | None = None) -> bool:
    """Guarda la configuración. Devuelve False si no se pudo escribir."""
    target = path or APP_SETTINGS_JSON
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(config.to_dict(), handle, ensure_ascii=False, indent=2)
        return True
    except OSError as exc:
        logger.error("No se pudo guardar %s: %s", target.name, exc)
        return False


def load_local_settings(path: Path | None = None) -> dict:
    """
    Lee local_settings.json: datos sensibles o propios de esta máquina
    (API keys, servidores). Nunca se versiona.
    """
    data = _read_json(path or LOCAL_SETTINGS_JSON)
    return data if isinstance(data, dict) else {}


# -- Carpeta de salida recordada --------------------------------

OUTPUT_FOLDER_KEY = "output_folder"


def load_output_folder(path: Path | None = None) -> str:
    """Última carpeta elegida con "Elegir carpeta..."; vacío si no hay."""
    return as_str(load_local_settings(path).get(OUTPUT_FOLDER_KEY), "")


def save_output_folder(folder: str, path: Path | None = None) -> bool:
    """Guarda la carpeta elegida en local_settings.json sin tocar las demás claves."""
    return _save_local_key(OUTPUT_FOLDER_KEY, folder, path)


# -- Permiso guardado del portal de pantalla (Linux) -----------

# Lo devuelve el portal ScreenCast con persist_mode=2; con él GNOME no vuelve a preguntar.
SCREENCAST_GRANT_KEY = "screencast_restore_token"


def load_screencast_grant(path: Path | None = None) -> str:
    """Permiso del portal guardado en la última grabación; vacío si no hay."""
    return as_str(load_local_settings(path).get(SCREENCAST_GRANT_KEY), "")


def save_screencast_grant(grant: str, path: Path | None = None) -> bool:
    """Guarda el permiso del portal sin tocar las demás claves."""
    return _save_local_key(SCREENCAST_GRANT_KEY, grant, path)


def _save_local_key(key: str, value: str, path: Path | None) -> bool:
    """Escribe una clave en local_settings.json conservando las demás."""
    target = path or LOCAL_SETTINGS_JSON
    data = load_local_settings(target)
    data[key] = value
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return True
    except OSError as exc:
        logger.error("No se pudo guardar %s: %s", target.name, exc)
        return False
