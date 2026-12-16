"""Terreno Linux: portal ScreenCast + GStreamer del sistema, 10 s de prueba.

Pide la pantalla al portal (GNOME abre su diálogo), graba imagen + audio del sistema +
micrófono con /usr/bin/gst-launch-1.0 en bench/muestras/ y escribe el informe medido con
ffprobe en bench/resultados/<fecha>_linux_terreno.md.

Uso (con el autor delante, abre el micrófono):
    .venv/bin/python bench/terreno_linux.py [--seconds 10] [--encoder nvh264enc|x264enc]

Solo lee la configuración de audio (pactl get-default-*, list); nunca la cambia.
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "bench" / "muestras"
RESULTS = ROOT / "bench" / "resultados"
GST_LAUNCH = "/usr/bin/gst-launch-1.0"

PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SCREENCAST_IFACE = "org.freedesktop.portal.ScreenCast"
SOURCE_MONITOR = 1
SOURCE_WINDOW = 2
CURSOR_EMBEDDED = 2
CURSOR_HIDDEN = 1

ENCODERS = {
    "nvh264enc": "videoconvert ! video/x-raw,format=NV12 ! nvh264enc ! h264parse",
    "x264enc": "videoconvert ! x264enc tune=zerolatency speed-preset=veryfast ! h264parse",
}

log = logging.getLogger("terreno_linux")


@dataclass
class AudioDevices:
    system: str
    mic: str


@dataclass
class Load:
    cpu_percent: str
    gpu_encoder: str
    gpu_total: str


# -- Audio (solo lectura) ----------------------------------------


def _pactl(*args: str) -> str:
    return subprocess.run(["pactl", *args], capture_output=True, text=True, check=True).stdout


def pick_mic(default_source: str, sources: list[str]) -> str:
    """Devuelve el micrófono: la fuente por defecto si no es un monitor, si no la primera real."""
    if default_source and not default_source.endswith(".monitor"):
        return default_source
    for name in sources:
        if not name.endswith(".monitor"):
            return name
    raise RuntimeError("No hay ninguna fuente de audio que no sea un monitor (sin micrófono).")


def read_audio_devices() -> AudioDevices:
    sink = _pactl("get-default-sink").strip()
    default_source = _pactl("get-default-source").strip()
    sources = [line.split("\t")[1] for line in _pactl("list", "short", "sources").splitlines()]
    return AudioDevices(system=f"{sink}.monitor", mic=pick_mic(default_source, sources))


# -- Portal ScreenCast ------------------------------------------


def open_screencast() -> tuple[int, int, object]:
    """Abre el portal y devuelve (fd de PipeWire, node_id, conexión que mantiene la sesión)."""
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    sender = bus.get_unique_name()[1:].replace(".", "_")
    counter = [0]

    def request(method: str, signature: str, args: tuple, options: dict) -> dict:
        counter[0] += 1
        handle = f"inobs{os.getpid()}_{counter[0]}"
        options = {**options, "handle_token": GLib.Variant("s", handle)}
        path = f"{PORTAL_PATH}/request/{sender}/{handle}"
        loop = GLib.MainLoop()
        answer: dict = {}

        def on_response(_conn, _sender, _path, _iface, _signal, params, _data) -> None:
            code, results = params.unpack()
            answer.update(code=code, results=results)
            loop.quit()

        sub = bus.signal_subscribe(
            PORTAL_BUS, "org.freedesktop.portal.Request", "Response", path, None,
            Gio.DBusSignalFlags.NONE, on_response, None,
        )  # fmt: skip
        try:
            bus.call_sync(
                PORTAL_BUS, PORTAL_PATH, SCREENCAST_IFACE, method,
                GLib.Variant(signature, (*args, options)), None, Gio.DBusCallFlags.NONE, -1, None,
            )  # fmt: skip
            GLib.timeout_add_seconds(180, loop.quit)
            loop.run()
        finally:
            bus.signal_unsubscribe(sub)
        if answer.get("code") != 0:
            raise RuntimeError(
                f"El portal respondió {answer.get('code', 'sin respuesta')} a {method}."
            )
        return answer["results"]

    cursor_modes = bus.call_sync(
        PORTAL_BUS, PORTAL_PATH, "org.freedesktop.DBus.Properties", "Get",
        GLib.Variant("(ss)", (SCREENCAST_IFACE, "AvailableCursorModes")),
        None, Gio.DBusCallFlags.NONE, -1, None,
    ).unpack()[0]  # fmt: skip
    cursor = CURSOR_EMBEDDED if cursor_modes & CURSOR_EMBEDDED else CURSOR_HIDDEN

    created = request(
        "CreateSession", "(a{sv})", (),
        {"session_handle_token": GLib.Variant("s", f"inobs{os.getpid()}")},
    )  # fmt: skip
    session = created["session_handle"]
    request(
        "SelectSources", "(oa{sv})", (session,),
        {
            "types": GLib.Variant("u", SOURCE_MONITOR | SOURCE_WINDOW),
            "multiple": GLib.Variant("b", False),
            "cursor_mode": GLib.Variant("u", cursor),
        },
    )  # fmt: skip
    log.info("Elige en el diálogo de GNOME qué grabar.")
    started = request("Start", "(osa{sv})", (session, ""), {})
    node_id = int(started["streams"][0][0])
    result, fd_list = bus.call_with_unix_fd_list_sync(
        PORTAL_BUS, PORTAL_PATH, SCREENCAST_IFACE, "OpenPipeWireRemote",
        GLib.Variant("(oa{sv})", (session, {})), None, Gio.DBusCallFlags.NONE, -1, None, None,
    )  # fmt: skip
    fd = fd_list.get(result.unpack()[0])
    log.info("Portal listo: node_id=%s, fd=%s, cursor_mode=%s.", node_id, fd, cursor)
    return fd, node_id, bus


# -- Grabación y medida -------------------------------------------


def build_pipeline(
    fd: int, node_id: int, audio: AudioDevices, encoder: str, out: Path
) -> list[str]:
    """Arma la tubería de gst-launch: imagen + sistema + micrófono en un MKV."""
    text = (
        f"pipewiresrc fd={fd} path={node_id} do-timestamp=true ! queue ! {ENCODERS[encoder]} "
        "! queue ! mux. "
        f"pulsesrc device={audio.system} do-timestamp=true ! queue ! audioconvert "
        "! audioresample ! opusenc ! queue ! mux. "
        f"pulsesrc device={audio.mic} do-timestamp=true ! queue ! audioconvert "
        "! audioresample ! opusenc ! queue ! mux. "
        f"matroskamux name=mux ! filesink location={out}"
    )
    return [GST_LAUNCH, "-e", *text.split()]


def sample_load(pid: int) -> Load:
    top = subprocess.run(
        ["top", "-b", "-n", "2", "-d", "1", "-p", str(pid)], capture_output=True, text=True
    ).stdout
    rows = [line.split() for line in top.splitlines() if line.strip().startswith(str(pid))]
    cpu = rows[-1][8] if rows else "sin dato"
    smi = subprocess.run(
        ["nvidia-smi", "--query-gpu=utilization.encoder,utilization.gpu", "--format=csv,noheader"],
        capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    enc, _, gpu = smi.partition(",")
    return Load(cpu_percent=cpu, gpu_encoder=enc.strip() or "sin dato", gpu_total=gpu.strip())


def record(cmd: list[str], fd: int, seconds: int, stderr_path: Path) -> tuple[int, Load]:
    with stderr_path.open("w") as err:
        proc = subprocess.Popen(cmd, pass_fds=(fd,), stdout=err, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + seconds  # hora límite: la medida de carga no la mueve
        time.sleep(seconds / 2)
        load = sample_load(proc.pid)
        time.sleep(max(0.0, deadline - time.monotonic()))
        proc.send_signal(signal.SIGINT)  # con -e, SIGINT manda EOS y el MKV cierra bien
        try:
            code = proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = proc.wait()
    return code, load


def probe(path: Path) -> tuple[str, str]:
    streams = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=index,codec_type,codec_name,avg_frame_rate,start_time,width,height",
         "-of", "compact", str(path)],
        capture_output=True, text=True,
    )  # fmt: skip
    frames = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )  # fmt: skip
    return (streams.stdout + streams.stderr).strip(), frames.stdout.strip()


def versions() -> str:
    def first(cmd: list[str]) -> str:
        res = subprocess.run(cmd, capture_output=True, text=True)
        return (res.stdout or res.stderr).splitlines()[0]

    return "\n".join(
        f"- {line}"
        for line in (
            first([GST_LAUNCH, "--version"]) + " (" + GST_LAUNCH + ")",
            first(["ffprobe", "-version"]),
            first(["python3", "--version"]) + " (/usr/bin, .venv)",
            first(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"]),
        )
    )


def write_report(**kv: object) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{dt.date.today().isoformat()}_linux_terreno.md"
    load: Load = kv["load"]  # type: ignore[assignment]
    text = f"""# Terreno Linux: portal + GStreamer ({kv["stamp"]})

Script: `bench/terreno_linux.py --seconds {kv["seconds"]} --encoder {kv["encoder"]}`.

## Versiones
{versions()}

## Orden (fd y node_id del portal de esta corrida)
```
{" ".join(kv["cmd"])}
```
Audio: sistema `{kv["audio"].system}`, micrófono `{kv["audio"].mic}` (leídos con pactl, sin cambiar nada).
Salida de gst-launch: código {kv["code"]}; registro en `{kv["stderr"]}`.

## ffprobe
```
{kv["probe"]}
```
Cuadros de video contados: {kv["frames"]} en {kv["seconds"]} s pedidos.

## Carga a mitad de la grabación
- CPU de gst-launch (top, 2.a muestra; 100 % = un hilo de {os.cpu_count()}): {load.cpu_percent} %
- GPU NVENC: {load.gpu_encoder} · GPU total: {load.gpu_total}
"""
    # Varias corridas el mismo día (p. ej. otro codificador) se acumulan en el mismo informe.
    with out.open("a", encoding="utf-8") as fh:
        fh.write(text if not out.stat().st_size else "\n---\n\n" + text)
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--encoder", choices=sorted(ENCODERS), default="nvh264enc")
    args = parser.parse_args()

    SAMPLES.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out = SAMPLES / f"terreno_linux_{args.encoder}_{stamp}.mkv"
    stderr_path = SAMPLES / f"terreno_linux_{args.encoder}_{stamp}.log"
    audio = read_audio_devices()
    log.info("Audio: sistema=%s, micrófono=%s", audio.system, audio.mic)

    fd, node_id, _bus = open_screencast()
    cmd = build_pipeline(fd, node_id, audio, args.encoder, out)
    log.info("Grabando %s s en %s", args.seconds, out.relative_to(ROOT))
    code, load = record(cmd, fd, args.seconds, stderr_path)
    streams, frames = probe(out)
    report = write_report(
        stamp=stamp, seconds=args.seconds, encoder=args.encoder, cmd=cmd, audio=audio,
        code=code, stderr=stderr_path.relative_to(ROOT), probe=streams, frames=frames, load=load,
    )  # fmt: skip
    log.info("Informe: %s", report.relative_to(ROOT))
    return 0 if code == 0 and out.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
