"""Escritorio de Windows: ícono, variables del acceso y AppUserModelID, sin tocar el menú Inicio."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

from services._07_service_windows_shell import (
    APP_ID,
    SHORTCUT_SCRIPT,
    ico_bytes,
    set_app_id,
    set_window_app_id,
    shortcut_env,
)

PNG = b"\x89PNG\r\n\x1a\n"


def test_ico_has_one_png_entry_per_size() -> None:
    images = [(16, PNG + b"a"), (48, PNG + b"bb"), (256, PNG + b"ccc")]
    data = ico_bytes(images)
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind, count) == (0, 1, 3)
    for i, (size, png) in enumerate(images):
        side, _h, _c, _r, planes, bits, length, offset = struct.unpack_from(
            "<BBBBHHII", data, 6 + 16 * i
        )
        assert side == (0 if size == 256 else size)  # 256 se escribe como 0
        assert (planes, bits) == (1, 32)
        assert data[offset : offset + length] == png


def test_ico_rejects_sizes_out_of_range() -> None:
    with pytest.raises(ValueError):
        ico_bytes([(512, PNG)])


def test_shortcut_env_carries_everything_the_script_reads(tmp_path: Path) -> None:
    env = shortcut_env(
        "INOBS", tmp_path / "pythonw.exe", "main.py", tmp_path, tmp_path / "i.ico", "d"
    )
    assert env["INOBS_LINK_APPID"] == APP_ID
    for name in env:
        assert f"$env:{name}" in SHORTCUT_SCRIPT


def test_set_app_id_is_a_no_op_off_windows(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert set_app_id() is False


def test_set_window_app_id_is_a_no_op_off_windows(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert set_window_app_id(1234) is False


@pytest.mark.skipif(sys.platform != "win32", reason="propiedad de ventana de Windows")
def test_window_app_id_can_be_set_and_cleared() -> None:
    # Ventana nativa oculta: con QT_QPA_PLATFORM=offscreen, winId() no es un HWND real.
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]  # fmt: skip
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    hwnd = user32.CreateWindowExW(
        0, "STATIC", "inobs-test", 0, 0, 0, 10, 10, None, None, None, None
    )
    assert hwnd
    try:
        assert set_window_app_id(hwnd)
        assert set_window_app_id(hwnd, None)
    finally:
        user32.DestroyWindow(hwnd)
