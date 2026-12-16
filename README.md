<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
    <img src="docs/logo-light.png" alt="Logo de INOBS" width="128">
  </picture>
</p>

# INOBS

*Is Not OBS:* una grabadora de pantalla mínima. Pulsas **Grabar**, pulsas **Parar** y
queda un MP4 con la pantalla, el audio del sistema y tu micrófono, que se abre en
cualquier reproductor. Funciona en Linux con Wayland (GNOME) y en Windows 11.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/captura-dark.png">
  <img src="docs/captura-light.png" alt="Ventana de INOBS grabando: estado, contador, botones Grabar y Parar y la carpeta de salida" width="380">
</picture>

Nada más: sin escenas, sin fuentes, sin ajustes de codificación. La ventana tiene:

- **Grabar / Parar** y un contador `MM:SS`.
- **Carpeta de salida:** por defecto la de Videos del usuario; «Elegir carpeta...» la
  cambia y se recuerda entre sesiones. «Abrir carpeta» la abre.
- **Archivos con fecha:** `INOBS_AAAA-MM-DD_HH-MM-SS.mp4`; nunca se pisa uno existente.
- **Aguanta un corte:** mientras graba escribe un MKV intermedio; si la app o el equipo se
  caen, al abrirla de nuevo ofrece recuperar esa grabación como MP4.

## Cómo graba

| | Linux (Wayland) | Windows 11 |
|---|---|---|
| Pantalla | Portal de escritorio (ScreenCast) + PipeWire, con GStreamer | DXGI (`dxcam`) |
| Audio del sistema y micrófono | PipeWire (`pulsesrc`), una pista por fuente | WASAPI (`pyaudiowpatch`), loopback y micrófono |
| Video | H.264 (`nvh264enc` si hay GPU NVIDIA, si no `x264enc`), 30 fps | H.264 (`libx264` de ffmpeg), 30 fps |
| Al parar | ffmpeg une las pistas en un MP4 (AAC) | ffmpeg mezcla el audio con un limitador a -1 dBFS en un MP4 (AAC) |

En Linux, la primera vez GNOME pregunta qué pantalla compartir; el permiso queda guardado
y las siguientes grabaciones empiezan sin diálogo.

Medido con grabaciones de 30 s desde la ventana (informes en `bench/resultados/`):

- **Linux:** 32,8 s a 30,00 fps, hueco máximo entre cuadros de 34 ms, pico de audio -3,6 dB.
- **Windows 11** (en una máquina virtual, sin GPU): 37,5 s a 30,00 fps, hueco máximo de
  34 ms, pico de audio -0,5 dB.

## Requisitos

- Python 3.12 o superior.
- **Linux:** GNOME en Wayland con PipeWire y `xdg-desktop-portal`; GStreamer
  (`gstreamer1.0-tools`, `gstreamer1.0-pipewire`, `gstreamer1.0-plugins-good` y
  `gstreamer1.0-plugins-ugly`), PyGObject (`python3-gi`), `pactl` y `ffmpeg`.
- **Windows 11:** `ffmpeg.exe` en el `PATH` (una versión portátil sirve).

## Instalación

### Linux

```bash
./install.sh
```

Crea `.venv` con acceso a los paquetes del sistema (PyGObject viene de la distribución),
instala `requirements.txt` y avisa si falta GStreamer, `ffmpeg` o `pactl`. A mano:

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
```

### Windows 11

Doble clic en `install.bat`, sin permisos de administrador. Crea `.venv`, instala las
dependencias y deja el acceso **INOBS** en el menú Inicio, con su ícono y sin consola. A
mano, en PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python shortcut.py
```

`shortcut.py` dibuja `resources/inobs.ico` desde el logo y crea el acceso con el
AppUserModelID de INOBS; la ventana lleva el mismo, así la barra de tareas la muestra como
INOBS aunque el Python sea el de la Tienda (que si no la agrupa con Python).

## Uso

```bash
.venv/bin/python main.py        # Linux
.venv\Scripts\python main.py    # Windows
```

## Desarrollo

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
ruff format . && ruff check .
.venv/bin/python -m pytest -q
.venv/bin/python bench/captura_ventana.py --docs   # regenera el logo y las capturas de docs/
```

Las pruebas no abren la pantalla ni el micrófono: usan motores falsos y audio sintético.
Lo que sí graba de verdad está en `bench/`, con sus resultados fechados en
`bench/resultados/`.

## Glosario de dominio

Términos de negocio y su nombre en el código (el código va en inglés).

| Español (negocio) | Inglés (código) |
|---|---|
| Motor de captura (uno por sistema) | `CaptureEngine` |
| Grabación cortada que se recupera | `recover` |
| Carpeta de salida | `output_folder` |
| Permiso guardado del portal | `screencast_restore_token` |

## Licencia

MIT. Ver [LICENSE](LICENSE).
