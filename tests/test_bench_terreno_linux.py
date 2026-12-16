"""Pruebas de las partes puras de bench/terreno_linux.py (sin portal ni micrófono)."""

from __future__ import annotations

from pathlib import Path

import pytest

from bench.terreno_linux import AudioDevices, build_pipeline, pick_mic

MONITOR = "alsa_output.pci-0000_0d_00.4.analog-stereo.monitor"
MIC = "alsa_input.pci-0000_0d_00.4.analog-stereo"


def test_pick_mic_skips_monitor_default() -> None:
    # Medido en la sobremesa (2026-12-15): la fuente por defecto es el monitor de la salida.
    assert pick_mic(MONITOR, [MONITOR, MIC]) == MIC


def test_pick_mic_keeps_real_default() -> None:
    assert pick_mic(MIC, [MONITOR, MIC]) == MIC


def test_pick_mic_without_microphone_fails() -> None:
    with pytest.raises(RuntimeError):
        pick_mic(MONITOR, [MONITOR])


def test_pipeline_uses_system_gstreamer_and_three_tracks(tmp_path: Path) -> None:
    cmd = build_pipeline(7, 42, AudioDevices(MONITOR, MIC), "nvh264enc", tmp_path / "a.mkv")
    text = " ".join(cmd)
    assert cmd[:2] == ["/usr/bin/gst-launch-1.0", "-e"]
    assert "pipewiresrc fd=7 path=42" in text
    assert text.count("! mux.") == 3
    assert f"device={MONITOR}" in text and f"device={MIC}" in text
