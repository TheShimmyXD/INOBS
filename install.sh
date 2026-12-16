#!/usr/bin/env bash
# Instala INOBS en Linux: entorno virtual (que ve PyGObject del sistema) y dependencias.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    echo "INOBS necesita Python 3.12 o superior ($PYTHON no sirve)." >&2
    echo "Puedes indicar otro con: PYTHON=python3.12 ./install.sh" >&2
    exit 1
fi

# PyGObject (gi) viene de la distribucion: el entorno virtual tiene que verlo.
if ! "$PYTHON" -m venv --system-site-packages .venv 2>/dev/null; then
    # Sin ensurepip (falta pythonX.Y-venv): pip sale de la rueda que trae el sistema.
    rm -rf .venv
    wheel=$(ls /usr/share/python-wheels/pip-*.whl 2>/dev/null | head -n 1 || true)
    if [ -z "$wheel" ] || ! "$PYTHON" -m venv --system-site-packages --without-pip .venv; then
        echo "No se pudo crear el entorno virtual." >&2
        echo "En Debian/Ubuntu instala el paquete python3-venv y vuelve a intentarlo." >&2
        exit 1
    fi
    .venv/bin/python "$wheel/pip" install --quiet --no-index "$wheel"
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

# Lo que no instala pip: se avisa, no se instala (sin sudo).
missing=()
.venv/bin/python -c 'import gi' 2>/dev/null || missing+=("python3-gi")
command -v gst-launch-1.0 >/dev/null || missing+=("gstreamer1.0-tools")
command -v ffmpeg >/dev/null || missing+=("ffmpeg")
command -v pactl >/dev/null || missing+=("pulseaudio-utils")
if ((${#missing[@]})); then
    echo
    echo "Faltan paquetes del sistema. En Debian/Ubuntu:" >&2
    echo "  sudo apt install ${missing[*]} gstreamer1.0-pipewire gstreamer1.0-plugins-good gstreamer1.0-plugins-ugly" >&2
fi

echo
echo "Listo. Abre INOBS con:"
echo "  .venv/bin/python main.py"
