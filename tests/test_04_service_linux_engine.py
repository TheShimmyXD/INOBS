"""Motor de Linux sin portal ni micrófono: partes puras y ffmpeg/GStreamer con fuentes sintéticas."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from services._01_service_engine import ENGINES
from services._04_service_linux_engine import (
    GST_LAUNCH,
    AudioDevices,
    LinuxEngine,
    build_capture_command,
    build_finish_command,
    count_audio_tracks,
    finish_to_mp4,
    pick_mic,
)

MONITOR = "alsa_output.pci-0000_0d_00.4.analog-stereo.monitor"
MIC = "alsa_input.pci-0000_0d_00.4.analog-stereo"
needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="sin ffmpeg en el PATH"
)
needs_gst = pytest.mark.skipif(not Path(GST_LAUNCH).exists(), reason="sin GStreamer del sistema")


def test_engine_registered_for_linux() -> None:
    assert ENGINES["linux"] is LinuxEngine


def test_pick_mic() -> None:
    # Medido en la sobremesa (2026-12-15): la fuente por defecto es el monitor de la salida.
    assert pick_mic(MONITOR, [MONITOR, MIC]) == MIC
    assert pick_mic(MIC, [MONITOR, MIC]) == MIC
    assert pick_mic(MONITOR, [MONITOR]) is None


def test_capture_command_tracks(tmp_path: Path) -> None:
    mkv = tmp_path / "con espacio" / "a.mkv"
    cmd = build_capture_command(7, 42, AudioDevices(MONITOR, MIC), "nvh264enc", mkv)
    assert cmd[:2] == [GST_LAUNCH, "-e"]
    assert cmd[-1] == f"location={mkv}"
    text = " ".join(cmd)
    assert "pipewiresrc fd=7 path=42" in text
    assert "videorate ! video/x-raw,framerate=30/1" in text
    assert text.count("! mux.") == 3
    no_mic = build_capture_command(7, 42, AudioDevices(MONITOR, None), "x264enc", mkv)
    assert " ".join(no_mic).count("! mux.") == 2 and "x264enc" in no_mic


def test_finish_command_mixes_two_tracks(tmp_path: Path) -> None:
    cmd = build_finish_command(tmp_path / "a.mkv", tmp_path / "a.mp4", 2)
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "amix=inputs=2" in graph and graph.count("first_pts=0") == 2
    assert "-n" in cmd and "-y" not in cmd
    assert "anull" in build_finish_command(tmp_path / "a.mkv", tmp_path / "a.mp4", 1)[8]


def _probe(path: Path) -> str:
    return subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip


@needs_ffmpeg
def test_finish_makes_mp4_with_one_mixed_track(tmp_path: Path) -> None:
    mkv = tmp_path / "a.mkv"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:d=2",
         "-f", "lavfi", "-i", "sine=f=440:d=2", "-f", "lavfi", "-i", "sine=f=880:d=2",
         "-map", "0", "-map", "1", "-map", "2", "-c:v", "libx264", "-c:a", "flac", str(mkv)],
        check=True,
    )  # fmt: skip
    mp4 = tmp_path / "a.mp4"
    subprocess.run(build_finish_command(mkv, mp4, 2), check=True)
    assert _probe(mp4).split() == ["h264,video", "aac,audio"]
    # -n: una segunda pasada no pisa el MP4 (y sale con 0: el motor mira antes de grabar).
    before = mp4.read_bytes()
    subprocess.run(build_finish_command(mkv, mp4, 2), capture_output=True)
    assert mp4.read_bytes() == before


@needs_gst
def test_gst_accepts_location_with_spaces(tmp_path: Path) -> None:
    mkv = tmp_path / "con espacio" / "a.mkv"
    mkv.parent.mkdir()
    pipeline = "audiotestsrc num-buffers=20 ! audioconvert ! flacenc ! matroskamux ! filesink"
    subprocess.run([GST_LAUNCH, "-q", *pipeline.split(), f"location={mkv}"], check=True, timeout=30)
    assert mkv.stat().st_size > 0


@needs_ffmpeg
def test_recover_truncated_mkv(tmp_path: Path) -> None:
    # Lo que deja matar a gst-launch: MKV sin EOS (truncado), imagen y dos FLAC.
    output = tmp_path / "INOBS corte.mp4"
    mkv = output.with_suffix(".mkv")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:d=3",
         "-f", "lavfi", "-i", "sine=f=440:d=3", "-f", "lavfi", "-i", "sine=f=880:d=3",
         "-map", "0", "-map", "1", "-map", "2", "-c:v", "libx264", "-c:a", "flac", str(mkv)],
        check=True,
    )  # fmt: skip
    mkv.write_bytes(mkv.read_bytes()[: mkv.stat().st_size * 2 // 3])
    assert count_audio_tracks(mkv) == 2
    mp4 = LinuxEngine().recover(output)
    assert _probe(mp4).split() == ["h264,video", "aac,audio"]
    assert not mkv.exists()


@pytest.mark.parametrize(("keep_log", "exists"), [(True, True), (False, False)])
def test_finish_keeps_log_only_when_capture_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, keep_log: bool, exists: bool
) -> None:
    import services._04_service_linux_engine as engine_mod

    monkeypatch.setattr(engine_mod, "finish_to_mp4", lambda mkv, mp4, tracks, cut: mp4)
    engine = LinuxEngine()
    engine._output = tmp_path / "a.mp4"
    engine._mkv = tmp_path / "a.mkv"
    engine._log = tmp_path / "a_gst.log"
    engine._log.write_text("registro")
    assert engine._finish(keep_log=keep_log) == tmp_path / "a.mp4"
    assert engine._log.exists() is exists


def test_finish_command_trims_only_when_asked(tmp_path: Path) -> None:
    cmd = build_finish_command(tmp_path / "a.mkv", tmp_path / "a.mp4", 2, max_seconds=12.5)
    assert cmd[cmd.index("-t") + 1] == "12.500" and cmd[-1] == str(tmp_path / "a.mp4")
    assert "-t" not in build_finish_command(tmp_path / "a.mkv", tmp_path / "a.mp4", 2)


@needs_ffmpeg
def test_cut_recording_is_trimmed_to_stop(tmp_path: Path) -> None:
    # MKV sin cierre de 4 s (como tras matar a gst-launch); Parar se pulsó a los 2 s.
    mkv = tmp_path / "a.mkv"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:d=4",
         "-f", "lavfi", "-i", "sine=f=440:d=4", "-map", "0", "-map", "1",
         "-c:v", "libx264", "-c:a", "flac", str(mkv)],
        check=True,
    )  # fmt: skip
    mkv.write_bytes(mkv.read_bytes()[: mkv.stat().st_size * 9 // 10])
    mp4 = finish_to_mp4(mkv, tmp_path / "a.mp4", 1, max_seconds=2.0)
    durations = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=duration", "-of", "csv=p=0", str(mp4)],
        capture_output=True, text=True, check=True,
    ).stdout.split()  # fmt: skip
    assert len(durations) == 2 and all(abs(float(d) - 2.0) < 0.15 for d in durations)


class _StuckProc:
    """gst-launch que recibe el SIGINT pero no cierra hasta que lo matan."""

    def __init__(self) -> None:
        self.signals: list[int] = []
        self.killed = False

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)

    def wait(self, timeout: float | None = None) -> int:
        if not self.killed:
            raise subprocess.TimeoutExpired("gst-launch-1.0", timeout or 0)
        return -9

    def kill(self) -> None:
        self.killed = True


def test_stop_cuts_and_trims_when_eos_hangs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import services._04_service_linux_engine as engine_mod

    calls: list[object] = []
    monkeypatch.setattr(
        engine_mod, "finish_to_mp4", lambda mkv, mp4, tracks, cut: calls.append(cut) or mp4
    )
    engine = LinuxEngine()
    engine._proc = _StuckProc()  # type: ignore[assignment]
    engine._output, engine._mkv = tmp_path / "a.mp4", tmp_path / "a.mkv"
    engine._log = tmp_path / "a_gst.log"
    engine._log.write_text("registro")
    engine._started_at = engine_mod.time.monotonic() - 30.0
    assert engine.stop() == tmp_path / "a.mp4"
    assert len(calls) == 1 and 29.9 < calls[0] < 31.0  # type: ignore[operator]
    assert engine._log.exists()  # el corte conserva el registro de GStreamer
    assert engine._proc is None


def test_open_cast_saves_new_grant_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import services._04_service_linux_engine as engine_mod
    from services._03_service_portal import ScreenCast

    settings = tmp_path / "local_settings.json"
    sent: list[str] = []

    def fake_open(grant: str = "") -> ScreenCast:
        sent.append(grant)
        return ScreenCast(fd=-1, node_id=1, session="", _bus=None, grant="nuevo")

    monkeypatch.setattr(engine_mod, "open_screencast", fake_open)
    engine = LinuxEngine(settings_path=settings)
    engine._open_cast()
    engine._open_cast()
    assert sent == ["", "nuevo"]
    assert '"nuevo"' in settings.read_text(encoding="utf-8")
