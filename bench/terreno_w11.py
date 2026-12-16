"""Terreno W11: candidatos de imagen y de loopback grabados 10 s y medidos con ffprobe.

Corre dentro de Windows con el ``.venv`` de ``%USERPROFILE%\\inobs_w11`` (Python 3.12):
``python bench/terreno_w11.py``. Imagen: ffmpeg ddagrab, ffmpeg gdigrab y
dxcam (cuadros a ffmpeg por stdin). Audio del sistema: pyaudiowpatch y soundcard (WASAPI
loopback) mientras suena un tono propio de 440 Hz con ``winsound``. Las muestras quedan en
``bench/muestras`` de la VM; el informe, en ``bench/resultados/<fecha>_w11_terreno.md``.
Cifras de VM: sirven para saber si funciona, no para el rendimiento (sin GPU, SPICE).
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.metadata as md
import logging
import math
import os
import struct
import subprocess
import sys
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "bench" / "muestras"
RESULTS = ROOT / "bench" / "resultados"
BIN = Path(os.environ.get("USERPROFILE", ".")) / "inobs_w11" / "bin"
FFMPEG = str(BIN / "ffmpeg.exe")
FFPROBE = str(BIN / "ffprobe.exe")
X264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
PACKAGES = ["pyaudiowpatch", "soundcard", "dxcam", "numpy"]
FPS = 30
TONE_HZ = 440

log = logging.getLogger("terreno_w11")


@dataclass
class Result:
    name: str
    ok: bool
    detail: str
    probe: str = ""


def _run(cmd: list[str], timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _tail(text: str, n: int = 3) -> str:
    lines = text.strip().splitlines()
    causes = [ln for ln in lines if any(k in ln for k in ("rror", "ailed", "ddagrab"))]
    return " | ".join((causes[:4] + ["..."] if causes else []) + lines[-n:])


def probe(path: Path) -> str:
    if not path.exists():
        return "(sin archivo)"
    fields = (
        "format=duration:stream=index,codec_type,codec_name,avg_frame_rate,"
        "width,height,sample_rate,channels"
    )
    streams = _run([FFPROBE, "-v", "error", "-show_entries", fields, "-of", "compact", str(path)])
    packets = _run(
        [FFPROBE, "-v", "error", "-count_packets", "-show_entries", "stream=nb_read_packets",
         "-of", "csv=p=0", str(path)]
    )  # fmt: skip
    text = (streams.stdout + streams.stderr).strip()
    return f"{text}\npaquetes por pista: {' '.join(packets.stdout.split())}"


def record_ffmpeg(name: str, args: list[str], seconds: int) -> Result:
    out = SAMPLES / f"w11_{name}.mp4"
    cmd = [FFMPEG, "-hide_banner", "-y", *args, "-t", str(seconds), *X264, str(out)]
    start = time.monotonic()
    done = _run(cmd, timeout=seconds + 30)
    wall = time.monotonic() - start
    ok = done.returncode == 0 and out.exists()
    detail = f"código {done.returncode}, {wall:.1f} s de reloj"
    if not ok:
        detail += f"; {_tail(done.stderr)}"
    return Result(name, ok, detail, probe(out))


def record_dxcam(seconds: int) -> Result:
    import dxcam

    out = SAMPLES / "w11_dxcam.mp4"
    # El procesador "numpy" evita depender de OpenCV (cv2), que no se instala.
    camera = dxcam.create(output_color="RGB", processor_backend="numpy")
    if camera is None:
        return Result("dxcam", False, "dxcam.create() devolvió None")
    camera.start(target_fps=FPS, video_mode=True)
    try:
        first = camera.get_latest_frame()
        if first is None:
            return Result("dxcam", False, "get_latest_frame() devolvió None")
        height, width = first.shape[:2]
        cmd = [
            FFMPEG, "-hide_banner", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{width}x{height}", "-r", str(FPS), "-i", "-", *X264, str(out),
        ]  # fmt: skip
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        frames, start = 0, time.monotonic()
        frame = first
        while time.monotonic() - start < seconds:
            proc.stdin.write(frame.tobytes())
            frames += 1
            frame = camera.get_latest_frame()
        wall = time.monotonic() - start
    finally:
        camera.stop()
    _, err = proc.communicate(timeout=30)
    ok = proc.returncode == 0 and out.exists()
    detail = f"{frames} cuadros en {wall:.1f} s ({frames / wall:.1f} por s), {width}x{height}"
    if not ok:
        detail += f"; {_tail(err.decode(errors='replace'))}"
    return Result("dxcam", ok, detail, probe(out))


def write_wav(path: Path, pcm16: bytes, rate: int, channels: int) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm16)


def level_dbfs(pcm16: bytes) -> str:
    if len(pcm16) < 2:
        return "sin muestras"
    samples = struct.unpack(f"<{len(pcm16) // 2}h", pcm16[: len(pcm16) // 2 * 2])
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    return f"{20 * math.log10(rms / 32768):.1f} dBFS" if rms else "silencio (-inf dBFS)"


def audio_detail(pcm16: bytes, rate: int, channels: int, seconds: int, extra: str) -> str:
    got = len(pcm16) / (2 * channels * rate)
    return (
        f"{extra}; {rate} Hz, {channels} canales; {got:.2f} s capturados de {seconds} s; "
        f"nivel RMS {level_dbfs(pcm16)}"
    )


def record_pyaudiowpatch(seconds: int, tag: str = "tono") -> Result:
    import pyaudiowpatch as pyaudio

    out = SAMPLES / f"w11_pyaudiowpatch_{tag}.wav"
    pa = pyaudio.PyAudio()
    try:
        dev = pa.get_default_wasapi_loopback()
        rate, channels = int(dev["defaultSampleRate"]), int(dev["maxInputChannels"])
        chunks: list[bytes] = []

        def callback(data, _count, _info, _status):
            chunks.append(data)
            return (None, pyaudio.paContinue)

        stream = pa.open(
            format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
            input_device_index=dev["index"], frames_per_buffer=1024, stream_callback=callback,
        )  # fmt: skip
        time.sleep(seconds)
        stream.stop_stream()
        stream.close()
    finally:
        pa.terminate()
    pcm = b"".join(chunks)
    write_wav(out, pcm, rate, channels)
    detail = audio_detail(pcm, rate, channels, seconds, f"dispositivo «{dev['name']}»")
    return Result("pyaudiowpatch", bool(pcm), detail, probe(out))


def record_soundcard(seconds: int, tag: str = "tono") -> Result:
    import numpy as np
    import soundcard as sc

    out = SAMPLES / f"w11_soundcard_{tag}.wav"
    rate = 48000
    speaker = sc.default_speaker()
    mic = sc.get_microphone(id=str(speaker.name), include_loopback=True)
    box: dict[str, object] = {}

    def worker() -> None:
        try:
            with mic.recorder(samplerate=rate) as rec:
                box["data"] = rec.record(numframes=rate * seconds)
        except Exception as exc:  # se informa tal cual en el resultado
            box["error"] = repr(exc)

    start = time.monotonic()
    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(timeout=seconds + 15)
    wall = time.monotonic() - start
    if thread.is_alive():
        return Result("soundcard", False, f"sin terminar tras {wall:.1f} s (bloqueado)")
    if "error" in box:
        return Result("soundcard", False, str(box["error"]))
    data = np.asarray(box["data"])
    channels = data.shape[1] if data.ndim == 2 else 1
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2").tobytes()
    write_wav(out, pcm, rate, channels)
    extra = f"altavoz «{speaker.name}», {wall:.1f} s de reloj"
    return Result("soundcard", True, audio_detail(pcm, rate, channels, seconds, extra), probe(out))


def start_tone(seconds: int) -> Path:
    import winsound

    path = SAMPLES / "w11_tono.wav"
    rate = 48000
    frames = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * TONE_HZ * i / rate)))
        for i in range(rate * seconds)
    )
    write_wav(path, frames, rate, 1)
    winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
    return path


def stop_tone() -> None:
    import winsound

    winsound.PlaySound(None, 0)


def guarded(name: str, func, *args) -> Result:
    log.info("Candidato: %s", name)
    try:
        return func(*args)
    except Exception as exc:  # un candidato que falla no detiene a los demás
        return Result(name, False, f"excepción: {exc!r}")


def environment() -> str:
    version = _run([FFMPEG, "-hide_banner", "-version"]).stdout.splitlines()[0]
    filters = _run([FFMPEG, "-hide_banner", "-filters"]).stdout
    devices = _run([FFMPEG, "-hide_banner", "-devices"]).stdout
    grab = [ln.strip() for ln in filters.splitlines() if "ddagrab" in ln or "gdigrab" in ln]
    devs = [ln.strip() for ln in devices.splitlines() if ln.strip()[:2] in ("D ", "DE", " D")]
    pkgs = ", ".join(f"{p} {md.version(p)}" for p in PACKAGES)
    return "\n".join(
        [
            f"- Python {sys.version.split()[0]} ({sys.executable})",
            f"- {version}",
            f"- Paquetes: {pkgs}",
            f"- Filtros de captura: {'; '.join(grab) or 'ninguno'}",
            f"- Dispositivos de entrada: {'; '.join(devs) or 'ninguno'}",
        ]
    )


def write_report(stamp: str, seconds: int, env: str, results: list[Result]) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{dt.date.today().isoformat()}_w11_terreno.md"
    blocks = [
        f"### {r.name}: {'funciona' if r.ok else 'FALLA'}\n{r.detail}\n```\n{r.probe}\n```"
        for r in results
    ]
    text = (
        f"# Terreno W11 en la VM ({stamp})\n\n"
        f"Script: `bench/terreno_w11.py --seconds {seconds}` (en la VM). "
        "Cifras de VM (sin GPU, SPICE): valen para saber si funciona, no para el rendimiento.\n\n"
        f"## Entorno\n{env}\n\n## Candidatos\n\n" + "\n\n".join(blocks) + "\n"
    )
    with out.open("a", encoding="utf-8") as fh:
        fh.write(text if not out.stat().st_size else "\n---\n\n" + text)
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=10)
    args = parser.parse_args()
    seconds = args.seconds

    SAMPLES.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    env = environment()
    results = [
        guarded("ddagrab", record_ffmpeg, "ddagrab",
                ["-filter_complex", f"ddagrab=0:framerate={FPS},hwdownload,format=bgra"], seconds),
        guarded("gdigrab", record_ffmpeg, "gdigrab",
                ["-f", "gdigrab", "-framerate", str(FPS), "-i", "desktop"], seconds),
        guarded("dxcam", record_dxcam, seconds),
    ]  # fmt: skip
    start_tone(seconds * 2 + 30)
    try:
        results.append(guarded("pyaudiowpatch", record_pyaudiowpatch, seconds))
        results.append(guarded("soundcard", record_soundcard, seconds))
    finally:
        stop_tone()
    # Sin nada sonando WASAPI loopback puede no entregar paquetes (windows.md, punto 5).
    time.sleep(1)
    for name, func in (("pyaudiowpatch", record_pyaudiowpatch), ("soundcard", record_soundcard)):
        res = guarded(name, func, seconds, "silencio")
        res.name += " en silencio"
        results.append(res)
    report = write_report(stamp, seconds, env, results)
    for r in results:
        log.info("%s: %s; %s", r.name, "funciona" if r.ok else "FALLA", r.detail)
    log.info("Informe: %s", report.relative_to(ROOT).as_posix())
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
