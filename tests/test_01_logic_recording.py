from __future__ import annotations

import datetime as dt
from pathlib import Path

from logic._01_logic_recording import (
    RecordingLogic,
    RecordingState,
    format_elapsed,
    output_name,
    pending_recoveries,
    resolve_output_folder,
    unique_output_path,
)

NOW = dt.datetime(2026, 12, 15, 9, 5, 7)


def test_output_name_has_date_and_time() -> None:
    assert output_name(NOW) == "INOBS_2026-12-15_09-05-07.mp4"


def test_unique_path_never_overwrites(tmp_path: Path) -> None:
    first = unique_output_path(tmp_path, NOW)
    assert first.name == "INOBS_2026-12-15_09-05-07.mp4"
    first.write_bytes(b"x")
    second = unique_output_path(tmp_path, NOW)
    assert second.name == "INOBS_2026-12-15_09-05-07_2.mp4"
    second.write_bytes(b"x")
    assert unique_output_path(tmp_path, NOW).name == "INOBS_2026-12-15_09-05-07_3.mp4"


def test_resolve_folder_prefers_choice(tmp_path: Path) -> None:
    default = tmp_path / "Videos"
    assert resolve_output_folder(None, default) == default
    assert resolve_output_folder("   ", default) == default
    assert resolve_output_folder(str(tmp_path / "otra"), default) == tmp_path / "otra"


def test_full_cycle(tmp_path: Path) -> None:
    logic = RecordingLogic()
    res = logic.start(tmp_path, NOW)
    assert res["ok"] and logic.state is RecordingState.STARTING
    assert logic.output_path == tmp_path / "INOBS_2026-12-15_09-05-07.mp4"
    assert logic.engine_started()["ok"] and logic.state is RecordingState.RECORDING
    assert logic.stop()["ok"] and logic.state is RecordingState.STOPPING
    saved = tmp_path / "INOBS_2026-12-15_09-05-07.mp4"
    assert logic.saved(saved)["ok"] and logic.state is RecordingState.IDLE
    assert logic.last_saved == saved and logic.output_path is None


def test_invalid_transitions_keep_state(tmp_path: Path) -> None:
    logic = RecordingLogic()
    for action in (logic.stop, logic.engine_started, lambda: logic.failed("x")):
        res = action()
        assert not res["ok"] and logic.state is RecordingState.IDLE
    logic.start(tmp_path, NOW)
    res = logic.start(tmp_path, NOW)
    assert not res["ok"] and "start" in res["message"]
    assert logic.state is RecordingState.STARTING


def test_error_then_restart(tmp_path: Path) -> None:
    logic = RecordingLogic(exists=lambda _p: False)
    logic.start(tmp_path, NOW)
    logic.engine_started()
    assert logic.failed("se cerró el portal")["ok"]
    assert logic.state is RecordingState.ERROR and logic.error_message == "se cerró el portal"
    assert logic.start(tmp_path, NOW)["ok"] and logic.error_message == ""


def test_format_elapsed_minutes_and_hours():
    assert format_elapsed(0) == "00:00"
    assert format_elapsed(75.9) == "01:15"
    assert format_elapsed(3600 + 62) == "1:01:02"
    assert format_elapsed(-3) == "00:00"


def test_pending_recoveries_only_lone_inobs_mkv():
    folder = Path("/v")
    files = [
        folder / "INOBS_2026-12-15_10-00-00.mkv",  # cortada: sin MP4
        folder / "INOBS_2026-12-15_11-00-00.mkv",  # MP4 escrito: no se ofrece
        folder / "INOBS_2026-12-15_11-00-00.mp4",
        folder / "otro.mkv",  # no es de INOBS
        folder / "INOBS_2026-12-15_10-00-00_sistema_48000x2.pcm",
    ]
    assert pending_recoveries(files) == [folder / "INOBS_2026-12-15_10-00-00.mp4"]


def test_recover_cycle_blocks_recording():
    logic = RecordingLogic(exists=lambda _p: False)
    assert logic.recover()["state"] == "RECOVERING"
    assert logic.is_busy()
    assert not logic.start(Path("/v"), NOW)["ok"]
    out = Path("/v/INOBS_2026-12-15_10-00-00.mp4")
    assert logic.saved(out)["state"] == "IDLE"
    assert logic.last_saved == out
    assert logic.recover()["ok"] and logic.failed("sin MKV")["state"] == "ERROR"
    assert logic.recover()["ok"]  # desde ERROR se puede reintentar


def test_engine_lost_stops_and_keeps_the_notice(tmp_path: Path) -> None:
    logic = RecordingLogic(exists=lambda _p: False)
    assert not logic.engine_lost("x")["ok"] and logic.state is RecordingState.IDLE
    logic.start(tmp_path, NOW)
    logic.engine_started()
    assert logic.engine_lost("se cortó la imagen")["ok"]
    assert logic.state is RecordingState.STOPPING
    saved = tmp_path / "INOBS_2026-12-15_09-05-07.mp4"
    assert logic.saved(saved)["ok"] and logic.state is RecordingState.IDLE
    # El aviso sigue a la vista junto al archivo guardado hasta la próxima grabación.
    assert logic.error_message == "se cortó la imagen" and logic.last_saved == saved
    assert logic.start(tmp_path, NOW)["ok"] and logic.error_message == ""
