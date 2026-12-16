"""Motor Windows de punta a punta en la VM: imagen + sistema + micrófono a MP4, con desfase A/V.

Corre dentro de Windows con el ``.venv`` de ``%USERPROFILE%\\inobs_w11`` (Python 3.12):
``python bench/motor_w11.py [--seconds 30]``. Reproduce con ffplay el
patrón de destello y pitido en una ventana del monitor principal, graba con el motor de
la app y lo mide con el mismo medidor que Linux (``bench/medidor.py``). Informe en
``bench/resultados/<fecha>_w11_motor.md``. Cifras de VM (sin GPU, SPICE): sirven para
saber si funciona, no para el rendimiento.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.metadata as md
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bench.medidor import (  # noqa: E402
    PATTERN,
    PULSE_S,
    SAMPLES,
    beep_onsets,
    flash_onsets,
    make_pattern,
    pair_offsets,
    probe,
    verdict_lines,
)
from services._06_service_windows_engine import WindowsEngine  # noqa: E402

RESULTS = ROOT / "bench" / "resultados"
PACKAGES = ["dxcam", "pyaudiowpatch", "numpy"]

log = logging.getLogger("motor_w11")


def versions() -> str:
    ffmpeg = subprocess.run(["ffmpeg", "-hide_banner", "-version"], capture_output=True, text=True)
    pkgs = ", ".join(f"{p} {md.version(p)}" for p in PACKAGES)
    return "\n".join(
        [
            f"- Python {sys.version.split()[0]}",
            f"- {ffmpeg.stdout.splitlines()[0]}",
            f"- Paquetes: {pkgs}",
        ]
    )


def process_cpu_seconds(pid: int) -> float | None:
    """Segundos de CPU de un proceso según PowerShell (la coma decimal se acepta)."""
    done = subprocess.run(
        ["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {pid}).CPU"],
        capture_output=True, text=True,
    )  # fmt: skip
    try:
        return float(done.stdout.strip().replace(",", "."))
    except ValueError:
        return None


def own_cpu_seconds() -> float:
    times = os.times()
    return times.user + times.system


def load_text(ffmpeg_cpu: float | None, own_cpu: float, wall: float) -> str:
    threads = os.cpu_count() or 1

    def pct(seconds: float | None) -> str:
        if seconds is None:
            return "no se pudo leer"
        per_thread = 100 * seconds / wall
        return f"{per_thread / threads:.1f} % del procesador ({per_thread:.1f} %/hilo)"

    return (
        f"- ffmpeg (libx264): {pct(ffmpeg_cpu)}\n"
        f"- Python (dxcam + WASAPI + bomba de cuadros): {pct(own_cpu)}\n"
        f"- Hilos lógicos: {threads}"
    )


def write_report(**kv: object) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{dt.date.today().isoformat()}_w11_motor.md"
    seconds: int = kv["seconds"]  # type: ignore[assignment]
    duration: float = kv["duration"]  # type: ignore[assignment]
    off: list[float] = kv["offsets"]  # type: ignore[assignment]
    lines = verdict_lines(seconds, duration, kv["frames"], str(kv["probe"]), off)  # type: ignore[arg-type]
    text = f"""# Motor Windows (VM): dxcam + WASAPI + ffmpeg a MP4 ({kv["stamp"]})

Script: `bench/motor_w11.py --seconds {seconds}` (en la VM).
Motor: `services/_06_service_windows_engine.py`. Cifras de VM (sin GPU, SPICE): valen para
saber si funciona, no para el rendimiento.
Patrón en pantalla y altavoz: ffplay, destello blanco y pitido de 1 kHz de {PULSE_S} s cada segundo.

## Versiones
{versions()}

## Resultado (VM)
{lines}

## ffprobe
```
{kv["probe"]}
```
Cuadros de video contados: {kv["frames"]} en {duration:.2f} s.
Fuentes: {kv["sources"]}.
Bomba de cuadros y relleno: {kv["stats"]}.
Destellos detectados: {kv["n_flash"]} · pitidos detectados: {kv["n_beep"]}.
Desfases (ms): {", ".join(f"{o * 1000:+.0f}" for o in off) or "ninguno"}.

## Carga a mitad de la grabación (VM)
{kv["load"]}

Nota: el desfase incluye la sincronía del propio ffplay (salida de audio frente a pantalla).
Resolución del medidor: 0 a 19 ms (silencedetect detecta por bloques de unos 21 ms).
"""
    with out.open("a", encoding="utf-8") as fh:
        fh.write(text if not out.stat().st_size else "\n---\n\n" + text)
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=30)
    args = parser.parse_args()

    SAMPLES.mkdir(parents=True, exist_ok=True)
    make_pattern()
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output = SAMPLES / f"motor_w11_{stamp}.mp4"
    player = subprocess.Popen(
        ["ffplay", "-loglevel", "error", "-loop", "0", "-left", "0", "-top", "0",
         "-window_title", "INOBS patron", str(PATTERN)],
    )  # fmt: skip
    engine = WindowsEngine()
    try:
        time.sleep(3)
        engine.start(output)
        sources = engine.sources
        log.info("Grabando %s s en %s.", args.seconds, output.name)
        own_before, started = own_cpu_seconds(), time.monotonic()
        deadline = started + args.seconds
        # La carga se toma a mitad: PowerShell tarda ~2 s y no debe alargar la grabación.
        time.sleep(args.seconds / 2)
        ffmpeg_cpu = process_cpu_seconds(engine.capture_pid or 0)
        wall = time.monotonic() - started
        load = load_text(ffmpeg_cpu, own_cpu_seconds() - own_before, wall)
        time.sleep(max(0.0, deadline - time.monotonic()))
        stats = engine.stats
        mp4 = engine.stop()
    finally:
        player.terminate()
        player.wait(timeout=10)
    streams, duration, frames = probe(mp4)
    flashes, beeps = flash_onsets(mp4), beep_onsets(mp4)
    report = write_report(
        stamp=stamp, seconds=args.seconds, probe=streams, duration=duration, frames=frames,
        offsets=pair_offsets(flashes, beeps), n_flash=len(flashes), n_beep=len(beeps),
        load=load, stats=stats, sources=sources,
    )  # fmt: skip
    log.info("Informe: %s", report.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
