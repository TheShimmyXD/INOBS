"""Relleno por reloj del audio WASAPI, sin pyaudiowpatch (paquetes sintéticos)."""

from __future__ import annotations

import io

from services._05_service_wasapi import PaddedTrack

RATE = 48000
CHANNELS = 2
FRAME = 2 * CHANNELS


def _packet(frames: int) -> bytes:
    return b"\x01\x00" * CHANNELS * frames


def test_contiguous_packets_get_no_padding() -> None:
    sink = io.BytesIO()
    track = PaddedTrack(sink, RATE, CHANNELS, t0=0.0)
    for k in range(1, 11):  # 10 paquetes de 1024 cuadros, cada uno llega al terminar
        track.feed(_packet(1024), now=k * 1024 / RATE + 0.01)
    assert track.padded == 0
    assert len(sink.getvalue()) == 10 * 1024 * FRAME


def test_silence_gap_is_filled_with_zeros() -> None:
    # WASAPI loopback calla 2 s (nada sonaba) y vuelve: el paquete cae en su sitio.
    sink = io.BytesIO()
    track = PaddedTrack(sink, RATE, CHANNELS, t0=0.0)
    track.feed(_packet(480), now=0.01)
    track.feed(_packet(480), now=2.01)
    assert track.written == int(2.01 * RATE)
    assert track.padded == int(2.01 * RATE) - 960
    data = sink.getvalue()
    assert data[480 * FRAME : 600 * FRAME] == bytes(120 * FRAME)


def test_finish_pads_to_the_end_when_nothing_played() -> None:
    sink = io.BytesIO()
    track = PaddedTrack(sink, RATE, CHANNELS, t0=10.0)
    track.finish(now=13.0)
    assert track.written == 3 * RATE and len(sink.getvalue()) == 3 * RATE * FRAME


def test_small_jitter_is_not_padded() -> None:
    sink = io.BytesIO()
    track = PaddedTrack(sink, RATE, CHANNELS, t0=0.0)
    track.feed(_packet(1024), now=1024 / RATE + 0.04)  # 40 ms tarde: dentro de la tolerancia
    assert track.padded == 0
