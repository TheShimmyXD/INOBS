"""Motor de captura de Linux (Wayland): portal ScreenCast + GStreamer + ffmpeg.

Graba imagen, audio del sistema y micrófono a un MKV intermedio que aguanta un corte y,
al parar, ffmpeg mezcla los dos audios en una pista y lo pasa al MP4 final. Usa siempre el
GStreamer de /usr/bin (el del PATH puede ser el de anaconda). La configuración de audio
solo se lee (pactl get-default-*, list); nunca se cambia.
"""

from __future__ import annotations

import contextlib
import logging
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from config import load_screencast_grant, save_screencast_grant
from services._01_service_engine import ENGINES, EngineError
from services._03_service_portal import ScreenCast, open_screencast

GST_LAUNCH = "/usr/bin/gst-launch-1.0"
GST_INSPECT = "/usr/bin/gst-inspect-1.0"
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
FPS = 30
VIDEO_KBPS = 8000
AUDIO_RATE = 48000
# Cada cuánto el portal reenvía el último cuadro si la pantalla no cambia (ms).
KEEPALIVE_MS = 100
ENCODERS = {
    "nvh264enc": f"nvh264enc bitrate={VIDEO_KBPS} gop-size={2 * FPS}",
    "x264enc": (
        f"x264enc bitrate={VIDEO_KBPS} key-int-max={2 * FPS} tune=zerolatency speed-preset=veryfast"
    ),
}
START_TIMEOUT_S = 10
# Una parada sana cierra en ~1 s; si el EOS no llega en este tiempo se corta y el MP4 se
# recorta al instante de Parar (a veces la imagen sigue entrando tras el EOS).
EOS_TIMEOUT_S = 5
FINISH_TIMEOUT_S = 600

log = logging.getLogger(__name__)


@dataclass
class AudioDevices:
    """Fuentes de PulseAudio/PipeWire: el monitor de la salida y el micrófono (o None)."""

    system: str
    mic: str | None


# -- Partes puras --------------------------------------------------------------------


def pick_mic(default_source: str, sources: list[str]) -> str | None:
    """Micrófono: la fuente por defecto si no es un monitor, si no la primera real o None."""
    if default_source and not default_source.endswith(".monitor"):
        return default_source
    return next((name for name in sources if not name.endswith(".monitor")), None)


def build_capture_command(
    fd: int, node_id: int, audio: AudioDevices, encoder: str, mkv: Path
) -> list[str]:
    """gst-launch con imagen a FPS fijos y una pista FLAC por fuente de audio, en un MKV.

    Va en piezas: gst-launch escapa los espacios de cada argumento (gst_parse_launchv),
    así que una ruta con espacios es un solo argumento y sin comillas.
    """
    video = (
        f"pipewiresrc fd={fd} path={node_id} do-timestamp=true keepalive-time={KEEPALIVE_MS} "
        f"! videorate ! video/x-raw,framerate={FPS}/1 ! queue ! videoconvert "
        f"! video/x-raw,format=NV12 ! {ENCODERS[encoder]} ! h264parse ! queue ! mux."
    )
    args = video.split()
    for device in (audio.system, audio.mic):
        if device:
            args += ["pulsesrc", f"device={device}", *(
                "do-timestamp=true ! queue ! audioconvert ! audioresample "
                f"! audio/x-raw,rate={AUDIO_RATE},channels=2 ! flacenc ! queue ! mux."
            ).split()]  # fmt: skip
    args += ["matroskamux", "name=mux", "!", "filesink", f"location={mkv}"]
    return [GST_LAUNCH, "-e", *args]


def build_finish_command(
    mkv: Path, mp4: Path, audio_tracks: int, max_seconds: float | None = None
) -> list[str]:
    """ffmpeg: copia la imagen, alinea y mezcla los audios en AAC, MP4 sin pisar nada.

    ``max_seconds`` recorta el MP4 a esa duración (lo que se grabó antes de pulsar Parar).
    """
    trim = ["-t", f"{max_seconds:.3f}"] if max_seconds is not None else []
    aligned = "".join(f"[0:a:{i}]aresample=async=1:first_pts=0[a{i}];" for i in range(audio_tracks))
    inputs = "".join(f"[a{i}]" for i in range(audio_tracks))
    mix = (
        f"{inputs}amix=inputs={audio_tracks}:duration=longest:normalize=0[aout]"
        if audio_tracks > 1
        else f"{inputs}anull[aout]"
    )
    return [
        FFMPEG, "-nostdin", "-n", "-v", "error", "-i", str(mkv),
        "-filter_complex", aligned + mix, "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", *trim, "-movflags", "+faststart",
        str(mp4),
    ]  # fmt: skip


# -- Mundo exterior ------------------------------------------------------------------


def _pactl(*args: str) -> str:
    return subprocess.run(["pactl", *args], capture_output=True, text=True, check=True).stdout


def read_audio_devices() -> AudioDevices:
    """Lee al pulsar Grabar el monitor de la salida y el micrófono (cambian con los cascos)."""
    try:
        sink = _pactl("get-default-sink").strip()
        default_source = _pactl("get-default-source").strip()
        sources = [line.split("\t")[1] for line in _pactl("list", "short", "sources").splitlines()]
    except (OSError, subprocess.CalledProcessError, IndexError) as exc:
        raise EngineError(f"No se pudo leer la configuración de audio: {exc}") from exc
    return AudioDevices(system=f"{sink}.monitor", mic=pick_mic(default_source, sources))


def count_audio_tracks(mkv: Path) -> int:
    """Pistas de audio de un MKV (también de uno cortado, sin cierre)."""
    done = subprocess.run(
        [FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
         "-of", "csv=p=0", str(mkv)],
        capture_output=True, text=True,
    )  # fmt: skip
    return len(done.stdout.split())


def finish_to_mp4(
    mkv: Path, mp4: Path, audio_tracks: int, max_seconds: float | None = None
) -> Path:
    """Pasa el MKV al MP4 (recortado a ``max_seconds`` si se da) y lo borra si el MP4 salió."""
    if not mkv.exists():
        raise EngineError(f"No se escribió la grabación ({mkv}).")
    cmd = build_finish_command(mkv, mp4, audio_tracks, max_seconds)
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=FINISH_TIMEOUT_S)
    if done.returncode != 0 or not mp4.exists():
        raise EngineError(
            f"No se pudo pasar a MP4; la grabación queda en {mkv}. "
            f"ffmpeg: {done.stderr.strip()[-300:]}"
        )
    mkv.unlink()
    return mp4


def choose_encoder() -> str:
    """NVENC si GStreamer lo registró (hay GPU NVIDIA), si no x264."""
    found = subprocess.run([GST_INSPECT, "--exists", "nvh264enc"], capture_output=True)
    return "nvh264enc" if found.returncode == 0 else "x264enc"


class LinuxEngine:
    """Cumple ``CaptureEngine`` en Linux con Wayland."""

    # Con -e, SIGINT manda EOS y el MKV cierra bien. El banco de parada lo cambia por una
    # señal que gst-launch ignora para provocar el corte y medir el recorte.
    stop_signal = signal.SIGINT

    def __init__(self, settings_path: Path | None = None) -> None:
        # Donde se guarda el permiso del portal (None: local_settings.json del proyecto).
        self._settings_path = settings_path
        self._proc: subprocess.Popen[bytes] | None = None
        self._cast: ScreenCast | None = None
        self._output: Path | None = None
        self._mkv: Path | None = None
        self._log: Path | None = None
        self._audio_tracks = 0
        # Instante (monotonic) en que arrancó el reloj de la tubería.
        self._started_at = 0.0

    def is_recording(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def capture_pid(self) -> int | None:
        """PID del gst-launch que graba (el banco mide su carga); None si no graba."""
        return self._proc.pid if self._proc is not None else None

    def start(self, output: Path) -> None:
        if self._proc is not None:
            raise EngineError("Ya hay una grabación en curso.")
        # ffmpeg -n no pisa, pero sale con 0 si el destino existe (ffmpeg 8): se mira antes.
        for path in (output, output.with_suffix(".mkv")):
            if path.exists():
                raise EngineError(f"Ya existe {path}; no se pisa.")
        audio = read_audio_devices()
        if audio.mic is None:
            log.warning("No hay micrófono: se graba solo el audio del sistema.")
        encoder = choose_encoder()
        self._cast = self._open_cast()
        self._output = output
        self._mkv = output.with_suffix(".mkv")
        self._log = Path(tempfile.gettempdir()) / f"{output.stem}_gst.log"
        self._audio_tracks = 2 if audio.mic else 1
        cmd = build_capture_command(self._cast.fd, self._cast.node_id, audio, encoder, self._mkv)
        log.info("Grabando con %s: sistema=%s, micrófono=%s", encoder, audio.system, audio.mic)
        with self._log.open("wb") as err:
            self._proc = subprocess.Popen(
                cmd, pass_fds=(self._cast.fd,), stdout=err, stderr=subprocess.STDOUT
            )
        try:
            self._wait_running()
        except EngineError:
            self._abort()
            raise

    def stop(self) -> Path:
        if self._proc is None or self._output is None or self._mkv is None:
            raise EngineError("No hay ninguna grabación en curso.")
        recorded_s = time.monotonic() - self._started_at
        self._proc.send_signal(self.stop_signal)
        max_seconds = None
        try:
            code = self._proc.wait(timeout=EOS_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            log.warning(
                "GStreamer no cerró en %s s; se corta y se recorta a %.1f s.",
                EOS_TIMEOUT_S, recorded_s,
            )  # fmt: skip
            self._proc.kill()
            code = self._proc.wait()
            max_seconds = recorded_s
        self._proc = None
        self._close_cast()
        if code != 0:
            log.warning("gst-launch terminó con código %s (registro en %s).", code, self._log)
        return self._finish(keep_log=code != 0, max_seconds=max_seconds)

    def _open_cast(self) -> ScreenCast:
        """Abre el portal con el permiso guardado y guarda el nuevo que devuelva."""
        grant = load_screencast_grant(self._settings_path)
        cast = open_screencast(grant)
        if cast.grant and cast.grant != grant:
            save_screencast_grant(cast.grant, self._settings_path)
        return cast

    def _wait_running(self) -> None:
        """Espera el reloj de la tubería: entonces la captura corre de verdad."""
        assert self._proc is not None and self._log is not None
        deadline = time.monotonic() + START_TIMEOUT_S
        while time.monotonic() < deadline:
            text = self._log.read_text(errors="replace")
            if "New clock" in text:
                self._started_at = time.monotonic()
                return
            if self._proc.poll() is not None:
                tail = " ".join(text.split()[-40:])
                raise EngineError(f"GStreamer no pudo arrancar la captura: {tail}")
            time.sleep(0.1)
        raise EngineError(f"La captura no arrancó en {START_TIMEOUT_S} s (registro {self._log}).")

    def _finish(self, keep_log: bool = False, max_seconds: float | None = None) -> Path:
        """Pasa el MKV a MP4; el registro de GStreamer se conserva si la captura falló."""
        assert self._output is not None and self._mkv is not None
        mp4 = finish_to_mp4(self._mkv, self._output, self._audio_tracks, max_seconds)
        if self._log is not None and not keep_log:
            self._log.unlink(missing_ok=True)
        return mp4

    def recover(self, output: Path) -> Path:
        """Pasa a MP4 el MKV que dejó un corte (sin EOS)."""
        if output.exists():
            raise EngineError(f"Ya existe {output}; no se pisa.")
        mkv = output.with_suffix(".mkv")
        if not mkv.exists():
            raise EngineError(f"No hay nada que recuperar: falta {mkv}.")
        return finish_to_mp4(mkv, output, count_audio_tracks(mkv))

    def _abort(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.kill()
            self._proc.wait()
        self._proc = None
        self._close_cast()

    def _close_cast(self) -> None:
        if self._cast is not None:
            with contextlib.suppress(OSError):
                self._cast.close()
            self._cast = None


ENGINES["linux"] = LinuxEngine
