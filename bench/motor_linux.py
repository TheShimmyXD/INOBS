"""Motor Linux de punta a punta: 30 s de imagen + sistema + micrófono a MP4, con desfase A/V.

Reproduce con ffplay, en una ventana, un patrón con un destello blanco y un pitido a la vez
cada segundo; graba con el motor de la app (portal: el autor elige el monitor donde está la
ventana) y mide el MP4 con ffprobe: duración, fps, pistas y desfase entre cada destello y
su pitido. Informe en bench/resultados/<fecha>_linux_motor.md.

Uso (con el autor delante: abre el diálogo del portal y el micrófono; silencio durante la
grabación, la voz taparía los silencios entre pitidos):
    .venv/bin/python bench/motor_linux.py [--seconds 30]
"""

from __future__ import annotations

import argparse
import datetime as dt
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
from bench.terreno_linux import sample_load, versions  # noqa: E402
from services._04_service_linux_engine import LinuxEngine  # noqa: E402

RESULTS = ROOT / "bench" / "resultados"

log = logging.getLogger("motor_linux")


def write_report(**kv: object) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{dt.date.today().isoformat()}_linux_motor.md"
    off: list[float] = kv["offsets"]  # type: ignore[assignment]
    seconds: int = kv["seconds"]  # type: ignore[assignment]
    duration: float = kv["duration"]  # type: ignore[assignment]
    load = kv["load"]
    lines = verdict_lines(seconds, duration, kv["frames"], str(kv["probe"]), off)  # type: ignore[arg-type]
    text = f"""# Motor Linux: portal + GStreamer + ffmpeg a MP4 ({kv["stamp"]})

Script: `bench/motor_linux.py --seconds {seconds}`. Motor: `services/_04_service_linux_engine.py`.
Patrón en pantalla y altavoz: ffplay, destello blanco y pitido de 1 kHz de {PULSE_S} s cada segundo.

## Versiones
{versions()}

## Resultado
{lines}

## ffprobe
```
{kv["probe"]}
```
Cuadros de video contados: {kv["frames"]} en {duration:.2f} s.
Destellos detectados: {kv["n_flash"]} · pitidos detectados: {kv["n_beep"]}.
Desfases (ms): {", ".join(f"{o * 1000:+.0f}" for o in off) or "ninguno"}.

## Carga a mitad de la grabación
- CPU de gst-launch (top; 100 % = un hilo de {kv["nproc"]}): {load.cpu_percent} %
- GPU NVENC: {load.gpu_encoder} · GPU total: {load.gpu_total}

Nota: el desfase incluye la sincronía del propio ffplay (salida de audio frente a pantalla),
que es lo que vería y oiría quien graba.
Resolución del medidor: medido sobre el propio patrón, 0 a 19 ms (silencedetect detecta por
bloques de audio de unos 21 ms).
"""
    with out.open("a", encoding="utf-8") as fh:
        fh.write(text if not out.stat().st_size else "\n---\n\n" + text)
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=30)
    args = parser.parse_args()

    SAMPLES.mkdir(parents=True, exist_ok=True)
    make_pattern()
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output = SAMPLES / f"motor_linux_{stamp}.mp4"
    player = subprocess.Popen(
        ["ffplay", "-loglevel", "error", "-loop", "0", "-window_title", "INOBS patron",
         str(PATTERN)],
    )  # fmt: skip
    engine = LinuxEngine()
    try:
        time.sleep(2)
        log.info("En el diálogo de GNOME elige el monitor donde está la ventana del patrón.")
        engine.start(output)
        log.info("Grabando %s s en %s (silencio, por favor).", args.seconds, output.name)
        deadline = time.monotonic() + args.seconds
        time.sleep(args.seconds / 2)
        load = sample_load(engine.capture_pid or 0)
        time.sleep(max(0.0, deadline - time.monotonic()))
        mp4 = engine.stop()
    finally:
        player.terminate()
        player.wait(timeout=10)
    streams, duration, frames = probe(mp4)
    flashes, beeps = flash_onsets(mp4), beep_onsets(mp4)
    report = write_report(
        stamp=stamp, seconds=args.seconds, probe=streams, duration=duration, frames=frames,
        offsets=pair_offsets(flashes, beeps), n_flash=len(flashes), n_beep=len(beeps),
        load=load, nproc=os.cpu_count(),
    )  # fmt: skip
    log.info("Informe: %s", report.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
