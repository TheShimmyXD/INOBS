"""Parada del motor Linux con la pantalla quieta: ¿cierra el EOS a tiempo?

Graba con el motor de la app desde el hilo principal, sin patrón en pantalla (la imagen
sale casi toda del keepalive de pipewiresrc), y mide cuánto tarda stop() y cuánto dura
cada pista del MP4. Informe en bench/resultados/<fecha>_linux_parada.md.

Uso (con el autor delante: diálogo del portal; no mover nada en la pantalla elegida):
    .venv/bin/python bench/parada.py [--seconds 20] [--hilos]

--hilos llama a start() y a stop() cada uno en su propio hilo, que termina al acabar,
como hace el coordinador de la ventana con sus QThread.
--qt usa el coordinador real de la ventana (sin widget) con el bucle de eventos de Qt.
--forzar-corte imita el cuelgue de Parar: en vez de SIGINT manda SIGWINCH (gst-launch lo
ignora y la imagen sigue entrando), el motor corta tras FORCED_EOS_S y recorta el MP4.
Cada corrida se añade al final del informe del día.
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import signal
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import services._04_service_linux_engine as engine_mod  # noqa: E402
from bench.hito import track_durations, track_lines  # noqa: E402
from bench.medidor import SAMPLES  # noqa: E402
from services._04_service_linux_engine import LinuxEngine  # noqa: E402

RESULTS = ROOT / "bench" / "resultados"
# Una parada sana cierra en pocos segundos (F1: el banco del motor no llega a 1 s de espera).
MAX_STOP_S = 5.0
MAX_TRACK_DIFF_S = 1.0
# Espera del EOS con --forzar-corte: la imagen sigue entrando ese tiempo tras Parar.
FORCED_EOS_S = 3

log = logging.getLogger("parada")


def call(action: Callable[[], object], in_thread: bool) -> object:
    """Ejecuta ``action`` aquí o en un hilo propio que termina al acabar."""
    if not in_thread:
        return action()
    box: list[object] = []
    worker = threading.Thread(target=lambda: box.append(action()))
    worker.start()
    worker.join()
    return box[0]


def run_qt(seconds: int) -> tuple[Path, float]:
    """Graba con el coordinador de la ventana; devuelve el MP4 y lo que tardó en parar."""
    from PySide6.QtCore import QCoreApplication, QTimer

    from config import AppConfig
    from modules.mod_02_recorder._02_coordinator import RecorderCoordinator

    app = QCoreApplication.instance() or QCoreApplication([])
    coord = RecorderCoordinator(
        AppConfig(), videos_dir=SAMPLES, settings_path=SAMPLES / "parada_settings.json"
    )
    marks: dict[str, object] = {}

    def on_state(snap: dict) -> None:
        state = snap["state"]
        if state == "RECORDING" and "recording" not in marks:
            marks["recording"] = True
            log.info("Grabando %s s con la pantalla quieta (coordinador y Qt).", seconds)
            QTimer.singleShot(seconds * 1000, ask_stop)
        elif state in ("IDLE", "ERROR") and "asked" in marks:
            marks["done"] = time.monotonic()
            marks["path"] = snap["last_saved"]
            marks["message"] = snap["message"]
            app.quit()

    def ask_stop() -> None:
        marks["asked"] = time.monotonic()
        coord.stop()

    coord.state_changed.connect(on_state)
    QTimer.singleShot(0, coord.record)
    app.exec()
    coord.close()
    if not isinstance(marks.get("path"), Path):
        raise SystemExit(f"La grabación no terminó en un MP4: {marks.get('message')}")
    return marks["path"], marks["done"] - marks["asked"]  # type: ignore[return-value,operator]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=20)
    parser.add_argument("--hilos", action="store_true")
    parser.add_argument("--qt", action="store_true")
    parser.add_argument("--forzar-corte", action="store_true")
    args = parser.parse_args()
    if args.forzar_corte:
        engine_mod.EOS_TIMEOUT_S = FORCED_EOS_S
        LinuxEngine.stop_signal = signal.SIGWINCH

    SAMPLES.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output = SAMPLES / f"parada_linux_{stamp}.mp4"
    variant = "_qt" if args.qt else "_hilos" if args.hilos else ""
    forced = " --forzar-corte" if args.forzar_corte else ""
    where = {
        "_qt": "por el coordinador de la ventana, con el bucle de eventos de Qt",
        "_hilos": "en hilos propios",
        "": "desde el hilo principal",
    }[variant]
    log.info("Elige un monitor y no muevas nada en él durante la grabación.")
    if args.qt:
        mp4, stop_s = run_qt(args.seconds)
    else:
        engine = LinuxEngine()
        call(lambda: engine.start(output), args.hilos)
        log.info("Grabando %s s con la pantalla quieta.", args.seconds)
        time.sleep(args.seconds)
        asked = time.monotonic()
        mp4 = call(engine.stop, args.hilos)
        assert isinstance(mp4, Path)
        stop_s = time.monotonic() - asked  # incluye el paso a MP4

    tracks = track_lines(mp4)
    durations = track_durations(tracks)
    video_s = next((v for k, v in durations.items() if k.startswith("video")), 0.0)
    checks = [
        (f"stop() termina en menos de {MAX_STOP_S} s (con el paso a MP4)", stop_s < MAX_STOP_S),
        (
            f"imagen dentro de {MAX_TRACK_DIFF_S} s de lo pedido",
            abs(video_s - args.seconds) <= MAX_TRACK_DIFF_S,
        ),
    ]
    report = [
        f"## Parada con la pantalla quieta, linux ({stamp})",
        "",
        f"Script: `bench/parada.py --seconds {args.seconds}{variant.replace('_', ' --')}{forced}`. "
        f"Motor: `services/_04_service_linux_engine.py`, llamado {where}.",
        f"Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: "
        f"{engine_mod.EOS_TIMEOUT_S} s."
        + (
            " Corte forzado: SIGWINCH en vez de SIGINT; el MP4 debe salir recortado."
            if forced
            else ""
        ),
        "",
        f"stop() tardó {stop_s:.1f} s. Imagen: {video_s:.2f} s (pedido {args.seconds} s).",
        "",
        "```",
        tracks,
        "```",
        "",
        *[f"- {'sí' if c else 'NO'}: {name}" for name, c in checks],
        "",
    ]
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{stamp[:10]}_linux_parada{variant}.md"
    with out.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(report) + "\n")
    log.info("stop() %.1f s, imagen %.2f s. Informe: %s", stop_s, video_s, out.relative_to(ROOT))
    return 0 if all(c for _, c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
