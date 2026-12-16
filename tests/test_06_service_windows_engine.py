"""Motor de Windows sin dxcam ni WASAPI: partes puras, bomba de cuadros y ffmpeg sintético."""

from __future__ import annotations

import io
import math
import re
import shutil
import subprocess
import sys
import time
from array import array
from pathlib import Path

import pytest

from services._01_service_engine import ENGINES
from services._06_service_windows_engine import (
    FPS,
    NO_WINDOW,
    RawTrack,
    VideoPump,
    WindowsEngine,
    build_encode_command,
    build_finish_command,
    finish_to_mp4,
    frames_due,
    leftover_tracks,
    pcm_path,
)

needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="sin ffmpeg en el PATH"
)


class _Frame:
    def __init__(self, value: int) -> None:
        self.value = value

    def tobytes(self) -> bytes:
        return bytes([self.value])


class _FakeCamera:
    """Entrega un cuadro nuevo cada 1/FPS s, como dxcam con video_mode."""

    def __init__(self) -> None:
        self.count = 0

    def get_latest_frame(self) -> _Frame:
        time.sleep(1 / FPS)
        self.count += 1
        return _Frame(self.count % 256)


def test_engine_registered_for_windows() -> None:
    assert ENGINES["win32"] is WindowsEngine


def test_frames_due() -> None:
    assert frames_due(-0.1) == 0
    assert frames_due(0.0) == 1
    assert frames_due(1.0) == FPS + 1
    assert frames_due(0.999) == FPS


def test_pcm_names_carry_rate_and_channels(tmp_path: Path) -> None:
    output = tmp_path / "INOBS [1].mp4"  # corchetes: el nombre no se usa como glob
    system = pcm_path(output, "sistema", 48000, 2)
    mic = pcm_path(output, "mic", 44100, 1)
    assert (system.name, mic.name) == ("INOBS [1]_sistema_48000x2.pcm", "INOBS [1]_mic_44100x1.pcm")
    for path in (system, mic, tmp_path / "otra_mic_44100x1.pcm"):
        path.write_bytes(b"")
    found = {(t.path.name, t.rate, t.channels) for t in leftover_tracks(output)}
    assert found == {(system.name, 48000, 2), (mic.name, 44100, 1)}


def test_pump_length_follows_the_clock() -> None:
    sink = io.BytesIO()
    t0 = time.monotonic()
    pump = VideoPump(_FakeCamera(), sink, _Frame(0), t0)
    pump.start()
    time.sleep(0.5)
    end = time.monotonic()
    pump.stop(end)
    pump.join(timeout=5)
    assert pump.error is None
    assert pump.written == int((end - t0) * FPS)
    assert len(sink.getvalue()) == pump.written


class _BrokenSink:
    def write(self, _data: bytes) -> None:
        raise BrokenPipeError(32, "Broken pipe")


class _LiveProcess:
    def poll(self) -> None:
        return None


def test_is_recording_is_false_when_the_image_stops() -> None:
    # ffmpeg vivo pero la bomba muerta (su stdin se rompió): ya no se graba imagen.
    engine = WindowsEngine()
    engine._proc = _LiveProcess()  # type: ignore[assignment]
    engine._pump = VideoPump(_FakeCamera(), _BrokenSink(), _Frame(0), time.monotonic())
    engine._pump.start()
    engine._pump.join(timeout=5)
    assert isinstance(engine._pump.error, OSError)
    assert not engine.is_recording()


@pytest.mark.skipif(sys.platform != "win32", reason="CREATE_NO_WINDOW es de Windows")
def test_ffmpeg_runs_without_a_console_window(tmp_path: Path, monkeypatch) -> None:
    # Desde pythonw, un ffmpeg con consola propia se cierra con ella y congela la imagen.
    assert NO_WINDOW == subprocess.CREATE_NO_WINDOW
    seen: dict = {}

    def fake_run(cmd, **kwargs):
        seen.update(kwargs)
        Path(cmd[-1]).write_bytes(b"mp4")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    mkv = tmp_path / "a.mkv"
    mkv.write_bytes(b"mkv")
    finish_to_mp4("ffmpeg", mkv, [], tmp_path / "a.mp4")
    assert seen["creationflags"] == NO_WINDOW


def test_commands(tmp_path: Path) -> None:
    enc = build_encode_command("ffmpeg", 1920, 896, tmp_path / "a.mkv")
    assert enc[enc.index("-s") + 1] == "1920x896" and enc[enc.index("-i") + 1] == "-"
    assert "-n" in enc and "-y" not in enc
    tracks = [RawTrack(tmp_path / "s.pcm", 48000, 2), RawTrack(tmp_path / "m.pcm", 44100, 1)]
    fin = build_finish_command("ffmpeg", tmp_path / "a.mkv", tracks, tmp_path / "a.mp4")
    graph = fin[fin.index("-filter_complex") + 1]
    assert "amix=inputs=2" in graph and "[2:a]aresample=48000" in graph
    assert graph.endswith("alimiter=limit=0.891:level=0:latency=1[aout]")
    assert fin.count("s16le") == 2 and "44100" in fin
    one = build_finish_command("ffmpeg", tmp_path / "a.mkv", tracks[:1], tmp_path / "a.mp4")
    assert "anull" in one[one.index("-filter_complex") + 1]
    none = build_finish_command("ffmpeg", tmp_path / "a.mkv", [], tmp_path / "a.mp4")
    assert "-filter_complex" not in none and "-c:a" not in none


def _probe(path: Path) -> list[str]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    return out.split()


@needs_ffmpeg
def test_encode_and_finish_make_mp4(tmp_path: Path) -> None:
    mkv = tmp_path / "con espacio.mkv"
    raw = bytes(64 * 48 * 3) * 30  # 1 s de RGB crudo 64x48 a 30 fps
    enc = build_encode_command("ffmpeg", 64, 48, mkv)
    subprocess.run(enc, input=raw, check=True, capture_output=True)
    tracks = []
    for name, rate, channels in (("s.pcm", 48000, 2), ("m.pcm", 44100, 1)):
        path = tmp_path / name
        path.write_bytes(bytes(2 * channels * rate))  # 1 s de silencio
        tracks.append(RawTrack(path, rate, channels))
    mp4 = tmp_path / "a.mp4"
    subprocess.run(build_finish_command("ffmpeg", mkv, tracks, mp4), check=True)
    assert _probe(mp4) == ["h264,video", "aac,audio"]


@needs_ffmpeg
def test_finish_limits_a_loud_mix(tmp_path: Path) -> None:
    # Dos senos a escala completa: sumados sin limitador pasarían de 0 dBFS.
    mkv = tmp_path / "a.mkv"
    subprocess.run(
        build_encode_command("ffmpeg", 64, 48, mkv), input=bytes(64 * 48 * 3) * 60, check=True
    )
    wave = array("h", (int(32767 * math.sin(2 * math.pi * 440 * n / 48000)) for n in range(96000)))
    tracks = []
    for name in ("s.pcm", "m.pcm"):
        path = tmp_path / name
        path.write_bytes(array("h", (v for v in wave for _ in range(2))).tobytes())
        tracks.append(RawTrack(path, 48000, 2))
    mp4 = tmp_path / "a.mp4"
    subprocess.run(build_finish_command("ffmpeg", mkv, tracks, mp4), check=True)
    stats = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "info", "-i", str(mp4), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stderr  # fmt: skip
    peak = float(re.search(r"max_volume: (-?[\d.]+) dB", stats).group(1))
    duration = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration",
         "-of", "csv=p=0", str(mp4)],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    assert peak < -0.1
    assert abs(float(duration) - 2.0) < 0.1


@needs_ffmpeg
def test_recover_after_a_cut(tmp_path: Path) -> None:
    # Lo que deja un corte: MKV sin cierre (truncado) y PCM con un byte suelto al final.
    output = tmp_path / "INOBS corte.mp4"
    mkv = output.with_suffix(".mkv")
    raw = bytes(64 * 48 * 3) * 90  # 3 s de RGB crudo
    subprocess.run(build_encode_command("ffmpeg", 64, 48, mkv), input=raw, check=True)
    mkv.write_bytes(mkv.read_bytes()[: mkv.stat().st_size * 2 // 3])
    pcm_path(output, "sistema", 48000, 2).write_bytes(bytes(4 * 48000 * 2) + b"\x01")
    pcm_path(output, "mic", 44100, 1).write_bytes(bytes(2 * 44100 * 2))
    mp4 = WindowsEngine().recover(output)
    assert _probe(mp4) == ["h264,video", "aac,audio"]
    assert not mkv.exists() and leftover_tracks(output) == []
