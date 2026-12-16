"""Medidor común de los bancos de motor: patrón destello + pitido, ffprobe y desfase A/V.

Lo usan ``motor_linux.py`` y ``motor_w11.py``: los dos sistemas miden con el mismo código.
ffmpeg, ffprobe y ffplay se toman del PATH (en la VM, ``inobs_w11\\bin`` va delante).
"""

from __future__ import annotations

import re
import statistics
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "bench" / "muestras"
RESULTS = ROOT / "bench" / "resultados"
PATTERN = SAMPLES / "patron_destello_pitido.mkv"
# Un destello y un pitido de 0,1 s por segundo, desde t = 0.
PULSE_S = 0.1
PATTERN_S = 120
# Umbral de silencio entre pitidos y duración mínima del silencio.
SILENCE_DB = -35
SILENCE_MIN_S = 0.3


def _seconds(text: str) -> float:
    """Duración de ffprobe; 0 si no la sabe (``N/A`` en un MKV cortado)."""
    try:
        return float(text)
    except ValueError:
        return 0.0


def make_pattern() -> None:
    if PATTERN.exists():
        return
    video = (
        f"color=c=black:s=960x540:r=30:d={PATTERN_S},"
        f"drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='lt(mod(t,1),{PULSE_S})'"
    )
    audio = (
        f"sine=f=1000:sample_rate=48000:d={PATTERN_S},volume=0.5,"
        f"volume=0:enable='gte(mod(t,1),{PULSE_S})'"
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-n", "-f", "lavfi", "-i", video, "-f", "lavfi", "-i", audio,
         "-c:v", "libx264", "-g", "30", "-c:a", "pcm_s16le", str(PATTERN)],
        check=True,
    )  # fmt: skip


def probe(path: Path) -> tuple[str, float, int]:
    streams = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=index,codec_type,codec_name,avg_frame_rate,start_time,"
         "width,height,channels", "-of", "compact", str(path)],
        capture_output=True, text=True,
    )  # fmt: skip
    duration = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
         str(path)],
        capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    frames = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    return (streams.stdout + streams.stderr).strip(), _seconds(duration), int(frames or 0)


def flash_onsets(path: Path) -> list[float]:
    """Instantes en que el brillo medio del cuadro cruza hacia arriba el punto medio."""
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf",
         "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stdout  # fmt: skip
    times = [float(t) for t in re.findall(r"pts_time:([\d.]+)", out)]
    yavg = [float(v) for v in re.findall(r"YAVG=([\d.]+)", out)]
    if not yavg:
        return []
    mid = (min(yavg) + max(yavg)) / 2
    return [times[i] for i in range(1, len(yavg)) if yavg[i - 1] < mid <= yavg[i]]


def beep_onsets(path: Path) -> list[float]:
    """Fin de cada silencio en la banda de 1 kHz: el arranque de cada pitido."""
    err = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(path), "-vn", "-af",
         f"bandpass=f=1000:width_type=h:w=200,silencedetect=noise={SILENCE_DB}dB:d={SILENCE_MIN_S}", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stderr  # fmt: skip
    return [float(t) for t in re.findall(r"silence_end: ([\d.]+)", err)]


def pair_offsets(flashes: list[float], beeps: list[float]) -> list[float]:
    """Pitido menos destello (s) para cada destello con un pitido a menos de medio pulso."""
    offsets = []
    for flash in flashes:
        near = min(beeps, key=lambda b: abs(b - flash), default=None)
        if near is not None and abs(near - flash) < 0.5:
            offsets.append(near - flash)
    return offsets


def verdict_lines(
    seconds: int, duration: float, frames: int, probe_text: str, offsets: list[float]
) -> str:
    """Criterios del Terminado: duración, fps, audio y desfase, una línea por criterio."""
    fps = frames / duration if duration else 0.0
    if offsets:
        med = statistics.median(offsets) * 1000
        worst = max(offsets, key=abs) * 1000
        sync = (
            f"{len(offsets)} pares; mediana {med:+.0f} ms, peor {worst:+.0f} ms (+ = audio tarde)"
        )
        sync_ok = abs(med) < 100
    else:
        sync, sync_ok = "no se pudo medir (sin pares destello-pitido)", False
    checks = [
        (f"duración {duration:.2f} s (pedido {seconds} ± 0,5)", abs(duration - seconds) <= 0.5),
        (f"fps {fps:.2f} (≥ 29)", fps >= 29),
        ("audio presente", "codec_type=audio" in probe_text),
        (f"desfase: {sync} (< 100 ms)", sync_ok),
    ]
    return "\n".join(f"- {'cumple' if ok else 'NO cumple'}: {text}" for text, ok in checks)
