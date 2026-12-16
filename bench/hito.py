"""Hito "Primera cinta": mide un MP4 grabado desde la ventana y deja el informe.

Uso (desde la raíz del proyecto):
    .venv/bin/python bench/hito.py <archivo.mp4>
    .venv/bin/python bench/hito.py --latest     # el MP4 más reciente de la carpeta de salida

Solo lee el video con ffprobe y ffmpeg (volumedetect); no lo mueve ni lo cambia.
El informe va a bench/resultados/<fecha>_<linux|w11>_hito.md con el nombre del archivo,
nunca su ruta.
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bench.medidor import probe  # noqa: E402

RESULTS = ROOT / "bench" / "resultados"
SYSTEM = "w11" if sys.platform.startswith("win") else "linux"
# Diferencia que se acepta entre la imagen y el audio, y hueco máximo entre cuadros.
MAX_TRACK_DIFF_S = 1.0
MAX_GAP_S = 0.2
# Pico a partir del cual se sospecha saturación de la mezcla.
CLIP_DB = -0.1

log = logging.getLogger("hito")


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True)


def latest_mp4() -> Path:
    from config import load_output_folder
    from logic._01_logic_recording import resolve_output_folder
    from services._02_service_output import default_videos_dir

    folder = resolve_output_folder(load_output_folder(), default_videos_dir())
    mp4s = sorted(folder.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    if not mp4s:
        raise SystemExit(f"No hay MP4 en {folder}")
    return mp4s[-1]


def track_lines(path: Path) -> str:
    out = _run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=index,codec_type,duration,nb_frames", "-of", "compact", str(path)]
    )  # fmt: skip
    return out.stdout.strip()


def track_durations(lines: str) -> dict[str, float]:
    found: dict[str, float] = {}
    for line in lines.splitlines():
        kind = re.search(r"codec_type=(\w+)", line)
        secs = re.search(r"duration=([\d.]+)", line)
        if kind and secs:
            idx = re.search(r"index=(\d+)", line)
            found[f"{kind.group(1)}{idx.group(1) if idx else ''}"] = float(secs.group(1))
    return found


def max_video_gap(path: Path) -> tuple[float, float]:
    """Hueco más largo entre cuadros consecutivos y el instante en que ocurre."""
    out = _run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "packet=pts_time", "-of", "csv=p=0", str(path)]
    )  # fmt: skip
    times = sorted(float(t) for t in out.stdout.split() if t.replace(".", "", 1).isdigit())
    gaps = [(b - a, a) for a, b in zip(times, times[1:], strict=False)]
    return max(gaps) if gaps else (0.0, 0.0)


def audio_levels(path: Path, count: int) -> list[tuple[float, float]]:
    """(media, pico) en dB de cada pista de audio."""
    levels = []
    for n in range(count):
        err = _run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", f"0:a:{n}",
             "-af", "volumedetect", "-f", "null", "-"]
        ).stderr  # fmt: skip
        mean = re.search(r"mean_volume: (-?[\d.]+) dB", err)
        peak = re.search(r"max_volume: (-?[\d.]+) dB", err)
        levels.append(
            (
                float(mean.group(1)) if mean else float("nan"),
                float(peak.group(1)) if peak else float("nan"),
            )
        )
    return levels


def versions() -> list[str]:
    lines = [f"Python {platform.python_version()} ({Path(sys.executable).name})"]
    lines.append(_run(["ffprobe", "-version"]).stdout.splitlines()[0])
    gst = "/usr/bin/gst-launch-1.0"
    if shutil.which(gst):
        lines.append(_run([gst, "--version"]).stdout.splitlines()[1])
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", nargs="?", type=Path)
    parser.add_argument("--latest", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    path = latest_mp4() if args.latest else args.video
    if path is None or not path.is_file():
        parser.error("indica un MP4 existente o --latest")

    streams, duration, frames = probe(path)
    tracks = track_lines(path)
    durations = track_durations(tracks)
    gap, gap_at = max_video_gap(path)
    n_audio = sum(1 for k in durations if k.startswith("audio"))
    levels = audio_levels(path, n_audio)

    video_s = next((v for k, v in durations.items() if k.startswith("video")), 0.0)
    audio_s = [v for k, v in durations.items() if k.startswith("audio")]
    diff = max((abs(video_s - a) for a in audio_s), default=float("inf"))
    checks = [
        (f"imagen y audio dentro de {MAX_TRACK_DIFF_S} s", diff <= MAX_TRACK_DIFF_S),
        (f"ningún hueco de imagen mayor que {MAX_GAP_S} s", gap <= MAX_GAP_S),
        (f"ningún pico de audio en {CLIP_DB} dB o más", all(p < CLIP_DB for _, p in levels)),
    ]
    ok = all(c for _, c in checks)

    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    report = [
        f"# Hito Primera cinta, {SYSTEM} ({stamp})",
        "",
        f"Script: `bench/hito.py`. Archivo medido: `{path.name}` (grabado desde la ventana).",
        f"Resultado: {'cumple' if ok else 'no cumple'} los chequeos automáticos; "
        "la aprobación del video es del autor.",
        "",
        "## Versiones",
        *[f"- {v}" for v in versions()],
        "",
        "## ffprobe",
        "```",
        streams,
        "```",
        "",
        "## Duración por pista",
        "```",
        tracks,
        "```",
        f"Contenedor: {duration:.2f} s; imagen: {video_s:.2f} s, {frames} cuadros "
        f"({frames / video_s if video_s else 0:.2f} fps de media).",
        f"Hueco de imagen más largo: {gap * 1000:.0f} ms (en t = {gap_at:.2f} s).",
        "",
        "## Audio (volumedetect)",
        *[
            f"- Pista de audio {n}: media {m:.1f} dB, pico {p:.1f} dB"
            for n, (m, p) in enumerate(levels)
        ],
        "",
        "## Chequeos",
        *[f"- {'sí' if c else 'NO'}: {name}" for name, c in checks],
        "",
    ]
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{stamp[:10]}_{SYSTEM}_hito.md"
    out.write_text("\n".join(report), encoding="utf-8")
    log.info("\n".join(report[report.index("## Duración por pista") + 4 :]))
    log.info("Informe: %s", out.relative_to(ROOT))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
