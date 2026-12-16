"""Portal ScreenCast de Wayland: pide la pantalla y entrega el descriptor de PipeWire.

GNOME abre su diálogo en ``Start`` y el usuario elige monitor o ventana. Con
``persist_mode=2`` el portal devuelve un permiso (``restore_token``): enviado en la siguiente
grabación, GNOME reusa la elección sin diálogo; si ya no vale, vuelve a preguntar. Las respuestas llegan por la señal ``Response`` de un
objeto ``Request``: la suscripción se hace antes de llamar o la respuesta se pierde.

Corre en un contexto de GLib propio del hilo que llama: en Linux el bucle de Qt también usa
GLib, y el motor se llama desde un worker.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from services._01_service_engine import EngineError

PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SCREENCAST_IFACE = "org.freedesktop.portal.ScreenCast"
SOURCE_MONITOR = 1
SOURCE_WINDOW = 2
CURSOR_HIDDEN = 1
CURSOR_EMBEDDED = 2
# El permiso dura hasta que el usuario lo retire (interfaz ScreenCast versión 4 o más).
PERSIST_UNTIL_REVOKED = 2
# Tiempo máximo para elegir en el diálogo de GNOME.
DIALOG_TIMEOUT_S = 180
# Código de Response cuando el usuario cancela el diálogo.
RESPONSE_CANCELLED = 1

log = logging.getLogger(__name__)


@dataclass
class ScreenCast:
    """Sesión abierta del portal: ``fd`` y ``node_id`` alimentan a ``pipewiresrc``."""

    fd: int
    node_id: int
    session: str
    _bus: object
    # Permiso nuevo que devolvió el portal (vacío si no dio ninguno).
    grant: str = ""

    def close(self) -> None:
        """Cierra la sesión del portal y el descriptor; se puede llamar dos veces."""
        from gi.repository import Gio

        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1
        if self.session:
            try:
                self._bus.call_sync(  # type: ignore[attr-defined]
                    PORTAL_BUS, self.session, "org.freedesktop.portal.Session", "Close",
                    None, None, Gio.DBusCallFlags.NONE, -1, None,
                )  # fmt: skip
            except Exception as exc:  # la sesión puede haberse cerrado ya del lado de GNOME
                log.debug("Cerrar la sesión del portal: %s", exc)
            self.session = ""


def open_screencast(grant: str = "") -> ScreenCast:
    """Abre el portal y devuelve la sesión; ``EngineError`` si falla.

    Con ``grant`` (un permiso guardado) GNOME no muestra el diálogo si aún vale.
    """
    from gi.repository import GLib

    context = GLib.MainContext.new()
    context.push_thread_default()
    try:
        return _open(context, grant)
    except GLib.Error as exc:
        raise EngineError(f"No se pudo hablar con el portal de pantalla: {exc.message}") from exc
    finally:
        context.pop_thread_default()


def _open(context: object, grant: str) -> ScreenCast:
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    sender = bus.get_unique_name()[1:].replace(".", "_")
    counter = [0]

    def request(method: str, signature: str, args: tuple, options: dict) -> dict:
        counter[0] += 1
        handle = f"inobs{os.getpid()}_{counter[0]}"
        options = {**options, "handle_token": GLib.Variant("s", handle)}
        path = f"{PORTAL_PATH}/request/{sender}/{handle}"
        loop = GLib.MainLoop.new(context, False)
        answer: dict = {}

        def on_response(_conn, _sender, _path, _iface, _signal, params, _data) -> None:
            code, results = params.unpack()
            answer.update(code=code, results=results)
            loop.quit()

        sub = bus.signal_subscribe(
            PORTAL_BUS, "org.freedesktop.portal.Request", "Response", path, None,
            Gio.DBusSignalFlags.NONE, on_response, None,
        )  # fmt: skip
        timeout = GLib.timeout_source_new_seconds(DIALOG_TIMEOUT_S)
        timeout.set_callback(lambda _data: loop.quit() or False)
        timeout.attach(context)
        try:
            bus.call_sync(
                PORTAL_BUS, PORTAL_PATH, SCREENCAST_IFACE, method,
                GLib.Variant(signature, (*args, options)), None, Gio.DBusCallFlags.NONE, -1, None,
            )  # fmt: skip
            loop.run()
        finally:
            timeout.destroy()
            bus.signal_unsubscribe(sub)
        code = answer.get("code")
        if code == RESPONSE_CANCELLED:
            raise EngineError("Se canceló la elección de pantalla.")
        if code != 0:
            raise EngineError(f"El portal de pantalla respondió {code} a {method}.")
        return answer["results"]

    cursor_modes = bus.call_sync(
        PORTAL_BUS, PORTAL_PATH, "org.freedesktop.DBus.Properties", "Get",
        GLib.Variant("(ss)", (SCREENCAST_IFACE, "AvailableCursorModes")),
        None, Gio.DBusCallFlags.NONE, -1, None,
    ).unpack()[0]  # fmt: skip
    cursor = CURSOR_EMBEDDED if cursor_modes & CURSOR_EMBEDDED else CURSOR_HIDDEN

    created = request(
        "CreateSession", "(a{sv})", (),
        {"session_handle_token": GLib.Variant("s", f"inobs{os.getpid()}")},
    )  # fmt: skip
    cast = ScreenCast(fd=-1, node_id=0, session=created["session_handle"], _bus=bus)
    sources = {
        "types": GLib.Variant("u", SOURCE_MONITOR | SOURCE_WINDOW),
        "multiple": GLib.Variant("b", False),
        "cursor_mode": GLib.Variant("u", cursor),
        "persist_mode": GLib.Variant("u", PERSIST_UNTIL_REVOKED),
    }
    if grant:
        sources["restore_token"] = GLib.Variant("s", grant)
    try:
        request("SelectSources", "(oa{sv})", (cast.session,), sources)
        log.info("Esperando la elección (diálogo de GNOME si no hay permiso guardado).")
        started = request("Start", "(osa{sv})", (cast.session, ""), {})
        cast.node_id = int(started["streams"][0][0])
        cast.grant = str(started.get("restore_token", ""))
        result, fd_list = bus.call_with_unix_fd_list_sync(
            PORTAL_BUS, PORTAL_PATH, SCREENCAST_IFACE, "OpenPipeWireRemote",
            GLib.Variant("(oa{sv})", (cast.session, {})), None, Gio.DBusCallFlags.NONE,
            -1, None, None,
        )  # fmt: skip
        cast.fd = fd_list.get(result.unpack()[0])
    except BaseException:
        cast.close()
        raise
    log.info(
        "Portal listo: node_id=%s, cursor_mode=%s, permiso guardado %s.",
        cast.node_id, cursor, "usado" if grant else "no",
    )  # fmt: skip
    return cast
