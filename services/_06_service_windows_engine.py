"""Motor de captura de Windows: dxcam + WASAPI (pyaudiowpatch) + ffmpeg.

La imagen del monitor principal sale de dxcam a 30 cuadros por segundo y va cruda por
stdin a ffmpeg, que la codifica con libx264 en un MKV intermedio (aguanta un corte). Los
cuadros se escriben por reloj: si dxcam se atrasa se repite el último, así la duración del
video es la del reloj. El audio del sistema y el micrófono van a archivos PCM crudos con
el mismo origen de reloj (``_05_service_wasapi``). Al parar, ffmpeg mezcla los audios en
una pista AAC y pasa todo al MP4 final; tras un corte, ``recover`` hace lo mismo con
lo que quedó (frecuencia y canales de cada PCM van en su nombre). dxcam y pyaudiowpatch solo se importan al grabar.
"""

from __future__ import annotations

import contextlib
import logging
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from services._01_service_engine import ENGINES, EngineError
from services._05_service_wasapi import AudioInput, mic_device, open_pyaudio, system_device

FPS = 30
AUDIO_RATE = 48000
# Techo de la mezcla: -1 dBFS (0.891). level=0 no sube el volumen; latency=1 no lo desfasa.
LIMITER = "alimiter=limit=0.891:level=0:latency=1"
START_TIMEOUT_S = 10
STOP_TIMEOUT_S = 20
FINISH_TIMEOUT_S = 600
# ffmpeg es un programa de consola: lanzado desde pythonw (sin consola) Windows le abre una
# ventana propia, y si el usuario la cierra mata a ffmpeg y la imagen se congela. Sin ventana.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

log = logging.getLogger(__name__)


@dataclass
class RawTrack:
    """Un archivo PCM s16le crudo y cómo leerlo."""

    path: Path
    rate: int
    channels: int


# -- Partes puras --------------------------------------------------------------------


def frames_due(elapsed: float, fps: int = FPS) -> int:
    """Cuadros que debe tener el video tras ``elapsed`` segundos (el 0 se muestra en t = 0)."""
    return int(elapsed * fps) + 1 if elapsed >= 0 else 0


def pcm_path(output: Path, role: str, rate: int, channels: int) -> Path:
    """PCM crudo junto al MP4; frecuencia y canales van en el nombre para recuperarlo."""
    return output.with_name(f"{output.stem}_{role}_{rate}x{channels}.pcm")


def leftover_tracks(output: Path) -> list[RawTrack]:
    """PCM que dejó una grabación de ``output`` (también tras un corte), leídos del nombre."""
    if not output.parent.is_dir():
        return []
    pattern = re.compile(rf"{re.escape(output.stem)}_(sistema|mic)_(\d+)x(\d+)\.pcm")
    tracks = []
    for path in sorted(output.parent.iterdir()):
        found = pattern.fullmatch(path.name)
        if found:
            tracks.append(RawTrack(path, int(found[2]), int(found[3])))
    return tracks


def build_encode_command(ffmpeg: str, width: int, height: int, mkv: Path) -> list[str]:
    """ffmpeg que lee RGB crudo por stdin a FPS y lo codifica en H.264 dentro de un MKV."""
    return [
        ffmpeg, "-hide_banner", "-nostats", "-v", "error", "-n",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
        "-framerate", str(FPS), "-i", "-",
        "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2",  # yuv420p pide lados pares
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-g", str(FPS),
        "-pix_fmt", "yuv420p",
        # Matroska guarda en memoria el cluster abierto (~5 s) y solo lo cierra en un cuadro
        # clave pasado el límite: con GOP de 1 s y límite de 0,5 s cierra cada segundo, así
        # un corte pierde ~1 s de imagen como mucho (con límite de 1 s salían clusters de 2 s).
        "-cluster_time_limit", "500", str(mkv),
    ]  # fmt: skip


def build_finish_command(ffmpeg: str, mkv: Path, tracks: list[RawTrack], mp4: Path) -> list[str]:
    """ffmpeg: copia la imagen, mezcla los PCM con limitador en una pista AAC, MP4 sin pisar."""
    head = [ffmpeg, "-nostdin", "-n", "-v", "error", "-i", str(mkv)]
    tail = ["-c:v", "copy", "-movflags", "+faststart", str(mp4)]
    if not tracks:  # sin audio que recuperar: solo la imagen
        return [*head, "-map", "0:v:0", *tail]
    inputs: list[str] = []
    graph = ""
    for i, track in enumerate(tracks):
        inputs += ["-f", "s16le", "-ar", str(track.rate), "-ac", str(track.channels)]
        inputs += ["-i", str(track.path)]
        graph += f"[{i + 1}:a]aresample={AUDIO_RATE},aformat=channel_layouts=stereo[a{i}];"
    labels = "".join(f"[a{i}]" for i in range(len(tracks)))
    mix = f"amix=inputs={len(tracks)}:duration=longest:normalize=0" if len(tracks) > 1 else "anull"
    graph += f"{labels}{mix},{LIMITER}[aout]"
    return [
        *head, *inputs, "-filter_complex", graph, "-map", "0:v:0", "-map", "[aout]",
        "-c:a", "aac", "-b:a", "192k", *tail,
    ]  # fmt: skip


def finish_to_mp4(ffmpeg: str, mkv: Path, tracks: list[RawTrack], output: Path) -> Path:
    """Pasa los intermedios al MP4 y los borra solo si el MP4 salió."""
    if not mkv.exists():
        raise EngineError(f"No se escribió la imagen de la grabación ({mkv}).")
    cmd = build_finish_command(ffmpeg, mkv, tracks, output)
    done = subprocess.run(
        cmd, capture_output=True, text=True, timeout=FINISH_TIMEOUT_S, creationflags=NO_WINDOW
    )
    if done.returncode != 0 or not output.exists():
        raise EngineError(
            f"No se pudo pasar a MP4; la grabación queda en {mkv}. "
            f"ffmpeg: {done.stderr.strip()[-300:]}"
        )
    for path in (mkv, *(t.path for t in tracks)):
        path.unlink(missing_ok=True)
    return output


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found is None:
        raise EngineError("No se encontró ffmpeg en el PATH.")
    return found


# -- Mundo exterior ------------------------------------------------------------------


class VideoPump(threading.Thread):
    """Escribe en ffmpeg los cuadros que pide el reloj, repitiendo el último si hace falta."""

    def __init__(self, camera: object, sink, first: object, t0: float) -> None:
        super().__init__(name="inobs-video", daemon=True)
        self._camera = camera
        self._sink = sink
        self._data = first.tobytes()  # type: ignore[attr-defined]
        self._t0 = t0
        self._end: float | None = None
        self.written = 0
        self.captured = 1  # cuadros nuevos de dxcam (el resto son repeticiones)
        self.error: BaseException | None = None

    def stop(self, end: float) -> None:
        self._end = end

    def run(self) -> None:
        try:
            while self._end is None:
                self._write_to(frames_due(time.monotonic() - self._t0))
                frame = self._camera.get_latest_frame()  # type: ignore[attr-defined]
                if frame is not None:
                    self._data = frame.tobytes()
                    self.captured += 1
            self._write_to(int((self._end - self._t0) * FPS))
        except (OSError, ValueError) as exc:  # ffmpeg cerró su stdin
            self.error = exc

    def _write_to(self, due: int) -> None:
        while self.written < due:
            self._sink.write(self._data)
            self.written += 1


def _open_camera() -> tuple[object, object]:
    """Cámara de dxcam del monitor principal y su primer cuadro."""
    import dxcam

    # El procesador "numpy" evita depender de OpenCV (cv2).
    camera = dxcam.create(output_color="RGB", processor_backend="numpy")
    if camera is None:
        raise EngineError("dxcam no pudo abrir el monitor principal.")
    camera.start(target_fps=FPS, video_mode=True)
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline:
        # El primer get_latest_frame puede devolver None (medido en la VM).
        frame = camera.get_latest_frame()
        if frame is not None:
            return camera, frame
        time.sleep(0.05)
    camera.stop()
    raise EngineError(f"dxcam no entregó ningún cuadro en {START_TIMEOUT_S} s.")


class WindowsEngine:
    """Cumple ``CaptureEngine`` en Windows."""

    def __init__(self) -> None:
        self._ffmpeg = ""
        self._proc: subprocess.Popen[bytes] | None = None
        self._camera: object | None = None
        self._pa: object | None = None
        self._pump: VideoPump | None = None
        self._inputs: list[AudioInput] = []
        self._output: Path | None = None
        self._mkv: Path | None = None
        self._log: Path | None = None

    def is_recording(self) -> bool:
        """ffmpeg sigue vivo y la imagen le sigue llegando (False si se cortó a mitad)."""
        if self._proc is None or self._proc.poll() is not None:
            return False
        return self._pump is None or self._pump.is_alive()

    @property
    def capture_pid(self) -> int | None:
        """PID del ffmpeg que codifica la imagen (el banco mide su carga)."""
        return self._proc.pid if self._proc is not None else None

    @property
    def sources(self) -> list[str]:
        """Nombres de las fuentes de audio abiertas (para el banco)."""
        return [inp.device.name for inp in self._inputs]

    @property
    def stats(self) -> dict[str, int]:
        """Cuadros escritos y nuevos, y ceros de relleno por pista (para el banco)."""
        out = {}
        if self._pump is not None:
            out = {"written": self._pump.written, "captured": self._pump.captured}
        for inp in self._inputs:
            out[f"padded_{inp.path.stem.split('_')[-2]}"] = inp.track.padded
        return out

    def start(self, output: Path) -> None:
        if self._proc is not None:
            raise EngineError("Ya hay una grabación en curso.")
        mkv = output.with_suffix(".mkv")
        for path in (output, mkv, *(t.path for t in leftover_tracks(output))):
            if path.exists():
                raise EngineError(f"Ya existe {path}; no se pisa.")
        self._ffmpeg = find_ffmpeg()
        self._output, self._mkv = output, mkv
        self._log = Path(tempfile.gettempdir()) / f"{output.stem}_ffmpeg.log"
        try:
            self._pa = open_pyaudio()
            system = system_device(self._pa)
            mic = mic_device(self._pa)
            if mic is None:
                log.warning("No hay micrófono: se graba solo el audio del sistema.")
            self._camera, first = _open_camera()
            height, width = first.shape[:2]  # type: ignore[attr-defined]
            cmd = build_encode_command(self._ffmpeg, width, height, mkv)
            with self._log.open("wb") as err:
                self._proc = subprocess.Popen(
                    cmd, stdin=subprocess.PIPE, stderr=err, creationflags=NO_WINDOW
                )
            t0 = time.monotonic()
            for role, device in (("sistema", system), ("mic", mic)):
                if device is not None:
                    path = pcm_path(output, role, device.rate, device.channels)
                    self._inputs.append(AudioInput(self._pa, device, path, t0))
            self._pump = VideoPump(self._camera, self._proc.stdin, first, t0)
            self._pump.start()
        except EngineError:
            self._abort()
            raise
        except Exception as exc:
            self._abort()
            raise EngineError(f"No se pudo arrancar la captura: {exc}") from exc
        log.info(
            "Grabando %sx%s: sistema=%s, micrófono=%s",
            width, height, system.name, mic.name if mic else None,
        )  # fmt: skip

    def stop(self) -> Path:
        if self._proc is None or self._pump is None or self._output is None:
            raise EngineError("No hay ninguna grabación en curso.")
        end = time.monotonic()
        self._pump.stop(end)
        self._pump.join(timeout=STOP_TIMEOUT_S)
        if self._pump.error is not None:
            log.warning("La imagen se cortó antes de parar: %s", self._pump.error)
        tracks = self._close_sources(end)
        with contextlib.suppress(OSError):
            self._proc.stdin.close()  # type: ignore[union-attr]
        try:
            code = self._proc.wait(timeout=STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            log.warning("ffmpeg no cerró en %s s; se corta.", STOP_TIMEOUT_S)
            self._proc.kill()
            code = self._proc.wait()
        self._proc = None
        if code != 0:
            log.warning("ffmpeg terminó con código %s (registro en %s).", code, self._log)
            self._log = None  # se conserva para revisar el fallo
        return self._finish(tracks)

    def _close_sources(self, end: float) -> list[RawTrack]:
        tracks = []
        for inp in self._inputs:
            try:
                inp.close(end)
            except Exception as exc:  # una fuente que falla al cerrar no pierde la imagen
                log.warning("Error al cerrar %s: %s", inp.device.name, exc)
            tracks.append(RawTrack(inp.path, inp.device.rate, inp.device.channels))
        self._inputs = []
        if self._pa is not None:
            self._pa.terminate()  # type: ignore[attr-defined]
            self._pa = None
        if self._camera is not None:
            self._camera.stop()  # type: ignore[attr-defined]
            self._camera = None
        return tracks

    def _finish(self, tracks: list[RawTrack]) -> Path:
        assert self._output is not None and self._mkv is not None
        mp4 = finish_to_mp4(self._ffmpeg, self._mkv, tracks, self._output)
        if self._log is not None:
            self._log.unlink(missing_ok=True)
        return mp4

    def recover(self, output: Path) -> Path:
        """Pasa a MP4 lo que dejó un corte: el MKV de la imagen y los PCM del audio."""
        if output.exists():
            raise EngineError(f"Ya existe {output}; no se pisa.")
        mkv = output.with_suffix(".mkv")
        if not mkv.exists():
            raise EngineError(f"No hay nada que recuperar: falta {mkv}.")
        return finish_to_mp4(find_ffmpeg(), mkv, leftover_tracks(output), output)

    def _abort(self) -> None:
        if self._pump is not None:
            self._pump.stop(time.monotonic())
        if self._proc is not None and self._proc.poll() is None:
            self._proc.kill()
            self._proc.wait()
        self._proc = None
        with contextlib.suppress(Exception):
            self._close_sources(time.monotonic())
        self._pump = None


ENGINES["win32"] = WindowsEngine
