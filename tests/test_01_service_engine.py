from __future__ import annotations

from pathlib import Path

import pytest

import services._01_service_engine as engine_mod
from services._01_service_engine import EngineError, create_engine
from services._02_service_output import default_videos_dir, parse_xdg_videos


class _FakeEngine:
    def __init__(self) -> None:
        self._output: Path | None = None

    def start(self, output: Path) -> None:
        self._output = output

    def stop(self) -> Path:
        assert self._output is not None
        return self._output

    def is_recording(self) -> bool:
        return self._output is not None


def test_create_engine_by_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine_mod, "ENGINES", {"linux": _FakeEngine})
    assert isinstance(create_engine("linux"), _FakeEngine)
    with pytest.raises(EngineError, match="win32"):
        create_engine("win32")


def test_default_videos_dir_is_absolute() -> None:
    folder = default_videos_dir()
    assert folder.is_absolute()


def test_parse_xdg_videos() -> None:
    home = Path("/home/u")
    text = '# comentario\nXDG_DESKTOP_DIR="$HOME/Escritorio"\nXDG_VIDEOS_DIR="$HOME/Vídeos"\n'
    assert parse_xdg_videos(text, home) == home / "Vídeos"
    assert parse_xdg_videos('XDG_VIDEOS_DIR="$HOME/"\n', home) is None
    assert parse_xdg_videos('XDG_MUSIC_DIR="$HOME/Música"\n', home) is None
