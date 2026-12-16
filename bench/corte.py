"""Prueba de corte: se mata la grabación a mitad y lo que queda se recupera a MP4.

Un proceso hijo graba con el motor de la app; a los ``--seconds`` el padre lo mata sin
aviso junto con su captura (Linux: SIGKILL al hijo y a gst-launch; Windows: ``taskkill /F
/T``, que también mata a ffmpeg). Después se miden con ffprobe los intermedios que
quedaron y el MP4 que sale de ``recover``. Informe en
``bench/resultados/<fecha>_<linux|w11>_corte.md``.

Uso: Linux ``.venv/bin/python bench/corte.py`` (diálogo del portal y micrófono: con el
autor delante); en Windows ``python bench/corte.py``.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import logging
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bench.medidor import SAMPLES, probe  # noqa: E402

RESULTS = ROOT / "bench" / "resultados"
WINDOWS = sys.platform.startswith("win")
SYSTEM = "w11" if WINDOWS else "linux"
READY = "INOBS-GRABANDO"
FPS = 30
# Imagen que se acepta perder en un corte (lo que el muxer aún no escribió).
MAX_LOSS_S = 1.5

log = logging.getLogger("corte")


def make_engine():
    if WINDOWS:
        from services._06_service_windows_engine import WindowsEngine

        return WindowsEngine()
    from services._04_service_linux_engine import LinuxEngine

    return LinuxEngine()


def child(output: Path) -> int:
    """Graba hasta que lo maten; avisa por stdout cuando la captura corre."""
    engine = make_engine()
    engine.start(output)
    # Aviso al padre por la tubería (no es un mensaje de registro).
    sys.stdout.write(f"{READY} {os.getpid()} {engine.capture_pid}\n")
    sys.stdout.flush()
    started = time.monotonic()
    while True:
        time.sleep(1)
        stats = getattr(engine, "stats", {})  # el motor Linux no lleva contadores
        sys.stdout.write(f"t={time.monotonic() - started:.1f} s {stats}\n")
        sys.stdout.flush()


def kill_tree(child_pid: int, capture_pid: int) -> str:
    if WINDOWS:
        done = subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(child_pid)], capture_output=True, text=True
        )
        return f"taskkill /F /T: código {done.returncode}"
    for pid in (capture_pid, child_pid):
        with contextlib.suppress(ProcessLookupError):  # ya había muerto
            os.kill(pid, signal.SIGKILL)
    return "SIGKILL a gst-launch y al proceso hijo"


def leftovers(output: Path) -> list[Path]:
    return sorted(
        p for p in output.parent.iterdir() if p.stem.startswith(output.stem) and p != output
    )


def describe(paths: list[Path]) -> str:
    blocks = []
    for path in paths:
        if path.suffix == ".pcm":
            blocks.append(f"{path.name}: {path.stat().st_size} bytes (PCM crudo)")
            continue
        streams, duration, frames = probe(path)
        blocks.append(f"{path.name}: {duration:.2f} s, {frames} cuadros\n{streams}")
    return "\n".join(blocks) or "(nada)"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        return child(args.child)

    SAMPLES.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output = SAMPLES / f"corte_{SYSTEM}_{stamp}.mp4"
    proc = subprocess.Popen(
        [sys.executable, __file__, "--child", str(output)], stdout=subprocess.PIPE, text=True
    )
    line = ""
    for line in proc.stdout or []:  # el hijo registra por stdout antes de avisar
        if line.startswith(READY):
            break
        log.info("hijo: %s", line.rstrip())
    if not line.startswith(READY):
        proc.kill()
        log.error("El hijo no arrancó la grabación: %r", line)
        return 1
    _, child_pid, capture_pid = line.split()
    log.info("Grabando; se corta en %s s.", args.seconds)
    time.sleep(args.seconds)
    how = kill_tree(int(child_pid), int(capture_pid))
    proc.wait(timeout=30)
    tail = (proc.stdout.read() if proc.stdout else "").strip().splitlines()
    last = tail[-1] if tail else "(sin contadores)"
    log.info("Último contador del hijo: %s", last)
    time.sleep(1)
    left = describe(leftovers(output))
    try:
        mp4 = make_engine().recover(output)
        streams, duration, frames = probe(mp4)
        recovered = f"{mp4.name}: {duration:.2f} s, {frames} cuadros\n{streams}"
        video_s = frames / FPS
        recovered += f"\nImagen: {video_s:.2f} s ({frames} cuadros a {FPS} fps)."
        ok = "codec_type=video" in streams and "codec_type=audio" in streams
        ok = ok and abs(duration - args.seconds) <= 2 and video_s >= args.seconds - MAX_LOSS_S
    except Exception as exc:  # el fallo de la recuperación es el resultado de la prueba
        recovered, ok = f"FALLA: {exc}", False
    RESULTS.mkdir(parents=True, exist_ok=True)
    report = RESULTS / f"{dt.date.today().isoformat()}_{SYSTEM}_corte.md"
    text = f"""# Prueba de corte, {SYSTEM} ({stamp})

Script: `bench/corte.py --seconds {args.seconds}`. Corte: {how}, a los {args.seconds} s.
Último contador del hijo antes del corte: `{last}`.
Resultado: {"cumple" if ok else "NO cumple"} (MP4 recuperado con imagen y audio, duración
{args.seconds} ± 2 s y al menos {args.seconds - MAX_LOSS_S} s de imagen).

## Lo que quedó tras el corte
```
{left}
```

## MP4 recuperado con recover()
```
{recovered}
```
"""
    with report.open("a", encoding="utf-8") as fh:
        fh.write(text if not report.stat().st_size else "\n---\n\n" + text)
    log.info(
        "%s. Informe: %s", "Cumple" if ok else "NO cumple", report.relative_to(ROOT).as_posix()
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
