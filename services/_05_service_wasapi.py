"""Audio de Windows por WASAPI (pyaudiowpatch): loopback del sistema y micrófono.

Cada fuente escribe PCM s16le crudo en su archivo: un archivo crudo aguanta un corte y
ffmpeg lo lee con ``-f s16le``. WASAPI loopback no entrega paquetes mientras no suena
nada, así que ``PaddedTrack`` rellena con ceros por reloj: el audio no se acorta ni se
desfasa respecto a la imagen. pyaudiowpatch solo se importa al abrir una fuente (no existe
en Linux, donde corren las pruebas de la parte pura).
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from services._01_service_engine import EngineError

SAMPLE_BYTES = 2  # s16le
# Hueco mínimo que se rellena: menos que esto es el vaivén normal de los paquetes.
GAP_TOLERANCE_S = 0.05
FRAMES_PER_BUFFER = 1024

log = logging.getLogger(__name__)


class PaddedTrack:
    """Escribe PCM a un archivo alineado con un reloj que arranca en ``t0``.

    Cada paquete se coloca donde dice el reloj (``now`` menos su duración); si quedó un
    hueco mayor que la tolerancia desde lo ya escrito, antes se escriben ceros.
    """

    def __init__(self, sink: BinaryIO, rate: int, channels: int, t0: float) -> None:
        self.rate = rate
        self.channels = channels
        self._sink = sink
        self._t0 = t0
        self._frame_bytes = SAMPLE_BYTES * channels
        self._tolerance = int(GAP_TOLERANCE_S * rate)
        self._lock = threading.Lock()
        self.written = 0  # cuadros de audio escritos (muestras por canal)
        self.padded = 0  # de ellos, ceros de relleno

    def feed(self, data: bytes, now: float) -> None:
        frames = len(data) // self._frame_bytes
        with self._lock:
            self._pad_to(int((now - self._t0) * self.rate) - frames)
            self._sink.write(data[: frames * self._frame_bytes])
            self.written += frames

    def finish(self, now: float) -> None:
        """Rellena hasta ``now`` (el final del audio si al parar no sonaba nada)."""
        with self._lock:
            self._pad_to(int((now - self._t0) * self.rate))

    def _pad_to(self, target: int) -> None:
        gap = target - self.written
        if gap > self._tolerance:
            self._sink.write(bytes(gap * self._frame_bytes))
            self.written += gap
            self.padded += gap


@dataclass
class DeviceInfo:
    index: int
    name: str
    rate: int
    channels: int


class AudioInput:
    """Una fuente WASAPI abierta que escribe en un ``PaddedTrack`` desde su callback."""

    def __init__(self, pa: object, device: DeviceInfo, path: Path, t0: float) -> None:
        import pyaudiowpatch as pyaudio

        self.device = device
        self.path = path
        self._file = path.open("xb")  # nunca pisa un archivo que ya exista
        self.track = PaddedTrack(self._file, device.rate, device.channels, t0)

        def callback(data, _count, _info, _status):
            self.track.feed(data, time.monotonic())
            return (None, pyaudio.paContinue)

        try:
            self._stream = pa.open(  # type: ignore[attr-defined]
                format=pyaudio.paInt16, channels=device.channels, rate=device.rate,
                input=True, input_device_index=device.index,
                frames_per_buffer=FRAMES_PER_BUFFER, stream_callback=callback,
            )  # fmt: skip
        except Exception:
            self._file.close()
            raise

    def close(self, now: float) -> None:
        self._stream.stop_stream()
        self._stream.close()
        self.track.finish(now)
        self._file.close()


def _info(raw: dict) -> DeviceInfo:
    return DeviceInfo(
        index=int(raw["index"]),
        name=str(raw["name"]),
        rate=int(raw["defaultSampleRate"]),
        channels=max(1, min(2, int(raw["maxInputChannels"]))),
    )


def open_pyaudio() -> object:
    import pyaudiowpatch as pyaudio

    return pyaudio.PyAudio()


def system_device(pa: object) -> DeviceInfo:
    """Loopback de la salida por defecto (se lee al pulsar Grabar: cambia con los cascos)."""
    try:
        return _info(pa.get_default_wasapi_loopback())  # type: ignore[attr-defined]
    except Exception as exc:
        raise EngineError(f"No se encontró el audio del sistema (WASAPI loopback): {exc}") from exc


def mic_device(pa: object) -> DeviceInfo | None:
    """Entrada por defecto de WASAPI, o None si no hay micrófono."""
    import pyaudiowpatch as pyaudio

    try:
        api = pa.get_host_api_info_by_type(pyaudio.paWASAPI)  # type: ignore[attr-defined]
        index = int(api["defaultInputDevice"])
        if index < 0:
            return None
        return _info(pa.get_device_info_by_index(index))  # type: ignore[attr-defined]
    except Exception as exc:  # sin micrófono se graba igual, solo con el sistema
        log.warning("No se pudo leer el micrófono: %s", exc)
        return None
