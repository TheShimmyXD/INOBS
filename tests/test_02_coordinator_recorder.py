"""Coordinador de la grabadora con un motor falso: hilos reales, sin portal ni micrófono."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from config import AppConfig  # noqa: E402
from modules.mod_02_recorder._02_coordinator import RecorderCoordinator  # noqa: E402
from services._01_service_engine import EngineError  # noqa: E402


class FakeEngine:
    def __init__(self, fail_start: str = "") -> None:
        self.calls: list[tuple[str, Path | None]] = []
        self._fail_start = fail_start
        self._output: Path | None = None
        self.alive = True  # False simula una captura que muere a mitad

    def start(self, output: Path) -> None:
        self.calls.append(("start", output))
        if self._fail_start:
            raise EngineError(self._fail_start)
        self._output = output

    def stop(self) -> Path:
        self.calls.append(("stop", None))
        assert self._output is not None
        return self._output

    def is_recording(self) -> bool:
        return self._output is not None and self.alive

    def recover(self, output: Path) -> Path:
        self.calls.append(("recover", output))
        return output


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def make(tmp_path: Path, engine=None, factory=None) -> RecorderCoordinator:
    videos = tmp_path / "Videos"
    videos.mkdir(exist_ok=True)
    return RecorderCoordinator(
        AppConfig(),
        engine_factory=factory or (lambda: engine),
        videos_dir=videos,
        settings_path=tmp_path / "local_settings.json",
    )


def wait_state(coord: RecorderCoordinator, state: str) -> None:
    for _ in range(200):
        if coord.logic.state.value == state and coord._thread is None:
            return
        QTest.qWait(10)
    raise AssertionError(f"estado {coord.logic.state.value}, se esperaba {state}")


def test_record_and_stop_save_the_mp4(app, tmp_path):
    engine = FakeEngine()
    coord = make(tmp_path, engine)
    elapsed: list[str] = []
    coord.elapsed_changed.connect(elapsed.append)
    coord.record()
    wait_state(coord, "RECORDING")
    assert elapsed and elapsed[0] == "00:00"
    output = engine.calls[0][1]
    assert output is not None and output.parent == tmp_path / "Videos"
    coord.stop()
    wait_state(coord, "IDLE")
    assert coord.snapshot()["last_saved"] == output
    assert [c[0] for c in engine.calls] == ["start", "stop"]
    coord.close()


def test_engine_error_goes_to_error_with_message(app, tmp_path):
    coord = make(tmp_path, FakeEngine(fail_start="Cancelaste el diálogo"))
    coord.record()
    wait_state(coord, "ERROR")
    assert coord.snapshot()["message"] == "Cancelaste el diálogo"


def test_missing_engine_for_platform_is_an_error(app, tmp_path):
    def no_engine():
        raise EngineError("sin motor")

    coord = make(tmp_path, factory=no_engine)
    coord.record()
    assert coord.logic.state.value == "ERROR"
    assert coord.snapshot()["message"] == "sin motor"


def test_chosen_folder_is_remembered_and_falls_back_to_videos(app, tmp_path):
    chosen = tmp_path / "Grabaciones"
    chosen.mkdir()
    coord = make(tmp_path, FakeEngine())
    coord.set_folder(str(chosen))
    assert make(tmp_path, FakeEngine()).folder == chosen
    chosen.rmdir()
    assert make(tmp_path, FakeEngine()).folder == tmp_path / "Videos"


def test_check_recoveries_and_recover(app, tmp_path):
    engine = FakeEngine()
    coord = make(tmp_path, engine)
    mkv = tmp_path / "Videos" / "INOBS_2026-12-15_10-00-00.mkv"
    mkv.write_bytes(b"x")
    found: list[list[Path]] = []
    coord.recoveries_found.connect(found.append)
    coord.check_recoveries()
    assert found == [[mkv.with_suffix(".mp4")]]
    coord.recover(found[0])
    wait_state(coord, "IDLE")
    assert engine.calls == [("recover", mkv.with_suffix(".mp4"))]
    assert coord.snapshot()["last_saved"] == mkv.with_suffix(".mp4")


def test_capture_that_dies_is_stopped_and_saved(app, tmp_path):
    # Lo que pasaba al cerrar la consola de ffmpeg: la imagen moría y la app seguía grabando.
    engine = FakeEngine()
    coord = make(tmp_path, engine)
    coord.record()
    wait_state(coord, "RECORDING")
    output = engine.calls[0][1]
    engine.alive = False
    wait_state(coord, "IDLE")
    snap = coord.snapshot()
    assert [c[0] for c in engine.calls] == ["start", "stop"]
    assert snap["last_saved"] == output
    assert "se cortó sola" in snap["message"]
    coord.close()
