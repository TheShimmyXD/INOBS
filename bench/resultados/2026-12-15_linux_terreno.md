# Terreno Linux: portal + GStreamer (2026-12-15_22-33-18)

Script: `bench/terreno_linux.py --seconds 10 --encoder nvh264enc`.

## Versiones
- gst-launch-1.0 version 1.28.2 (/usr/bin/gst-launch-1.0)
- ffprobe version 8.0.1-3ubuntu2 Copyright (c) 2007-2025 the FFmpeg developers
- Python 3.13.5 (/usr/bin, .venv)
- NVIDIA GeForce GTX 1660 SUPER, 580.196.07

## Orden (fd y node_id del portal de esta corrida)
```
/usr/bin/gst-launch-1.0 -e pipewiresrc fd=8 path=65 do-timestamp=true ! queue ! videoconvert ! video/x-raw,format=NV12 ! nvh264enc ! h264parse ! queue ! mux. pulsesrc device=alsa_output.usb-Headset-00.analog-stereo.monitor do-timestamp=true ! queue ! audioconvert ! audioresample ! opusenc ! queue ! mux. pulsesrc device=alsa_input.usb-Headset-00.mono-fallback do-timestamp=true ! queue ! audioconvert ! audioresample ! opusenc ! queue ! mux. matroskamux name=mux ! filesink location=bench/muestras/terreno_linux_nvh264enc_2026-12-15_22-33-18.mkv
```
Audio: sistema `alsa_output.usb-Headset-00.analog-stereo.monitor`, micrófono `alsa_input.usb-Headset-00.mono-fallback` (leídos con pactl, sin cambiar nada).
Salida de gst-launch: código 0; registro en `bench/muestras/terreno_linux_nvh264enc_2026-12-15_22-33-18.log`.

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=60/1|start_time=0.038000
stream|index=1|codec_name=opus|codec_type=audio|avg_frame_rate=0/0|start_time=0.040000
stream|index=2|codec_name=opus|codec_type=audio|avg_frame_rate=0/0|start_time=0.030000
format|duration=8.870000
```
Cuadros de video contados: 278 en 10 s pedidos.

## Carga a mitad de la grabación
- CPU de gst-launch (top, 2.a muestra): 28,0 %
- GPU NVENC: 7 % · GPU total: 8 %

### Análisis de la corrida 22-33-18 (nvh264enc)
- Medido aparte: `ffmpeg -af volumedetect` por pista y `ffprobe -show_entries packet=pts_time` del video.
- Pistas con señal: a:0 sistema (cascos USB, monitor) media -14,2 dB, máx -1,1 dB; a:1 micrófono del casco (mono) media -29,9 dB, máx -14,1 dB.
- Video de ritmo variable: 278 cuadros entre 0,038 y 8,889 s = 31,3 fps de media; hueco máx 74 ms; 26 huecos > 50 ms. El contenedor declara 60/1 (es el nominal del stream, no lo grabado). El portal entrega cuadros cuando cambia la pantalla.
- Duración 8,87 s en vez de 10: fallo del script (descontaba 2 s fijos por la medida de carga); corregido con hora límite.
- Al leer el archivo, ffmpeg avisa 2 veces «Error parsing Opus packet header»: sin explicar todavía; se revisa en F1.
- Al conectar los cascos, PipeWire cambió solo la salida y la entrada por defecto: el motor debe leer los dispositivos al pulsar Grabar, no al arrancar. La fuente por defecto de la tarjeta interna era su monitor (no un micrófono): `pick_mic` lo evita.

---

# Terreno Linux: portal + GStreamer (2026-12-15_22-34-42)

Script: `bench/terreno_linux.py --seconds 10 --encoder x264enc`.

## Versiones
- gst-launch-1.0 version 1.28.2 (/usr/bin/gst-launch-1.0)
- ffprobe version 8.0.1-3ubuntu2 Copyright (c) 2007-2025 the FFmpeg developers
- Python 3.13.5 (/usr/bin, .venv)
- NVIDIA GeForce GTX 1660 SUPER, 580.196.07

## Orden (fd y node_id del portal de esta corrida)
```
/usr/bin/gst-launch-1.0 -e pipewiresrc fd=8 path=78 do-timestamp=true ! queue ! videoconvert ! x264enc tune=zerolatency speed-preset=veryfast ! h264parse ! queue ! mux. pulsesrc device=alsa_output.usb-Headset-00.analog-stereo.monitor do-timestamp=true ! queue ! audioconvert ! audioresample ! opusenc ! queue ! mux. pulsesrc device=alsa_input.usb-Headset-00.mono-fallback do-timestamp=true ! queue ! audioconvert ! audioresample ! opusenc ! queue ! mux. matroskamux name=mux ! filesink location=bench/muestras/terreno_linux_x264enc_2026-12-15_22-34-42.mkv
```
Audio: sistema `alsa_output.usb-Headset-00.analog-stereo.monitor`, micrófono `alsa_input.usb-Headset-00.mono-fallback` (leídos con pactl, sin cambiar nada).
Salida de gst-launch: código 0; registro en `bench/muestras/terreno_linux_x264enc_2026-12-15_22-34-42.log`.

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=60/1|start_time=0.000000
stream|index=1|codec_name=opus|codec_type=audio|avg_frame_rate=0/0|start_time=0.010000
stream|index=2|codec_name=opus|codec_type=audio|avg_frame_rate=0/0|start_time=-0.007000
format|duration=9.942411
```
Cuadros de video contados: 299 en 10 s pedidos.

## Carga a mitad de la grabación
- CPU de gst-launch (top, 2.a muestra): 90,0 %
- GPU NVENC: 0 % · GPU total: 39 %

### Análisis de la corrida 22-34-42 (x264enc) y conclusión
- Duración 9,94 s con la hora límite (el arranque de gst-launch se come ~60 ms).
- Pistas con señal: a:0 sistema media -14,9 dB, máx -0,7 dB; a:1 micrófono media -31,6 dB, máx -16,2 dB.
- Video: 299 cuadros entre 0,000 y 9,926 s = 30,0 fps de media; hueco máx 128 ms; 28 huecos > 50 ms. De nuevo ritmo variable con nominal 60/1.
- Carga: x264enc 90 % de CPU frente a 28 % con nvh264enc (NVENC 7 %). Ojo: `top` mide por hilo (100 % = un hilo) y la sobremesa tiene 12 (`nproc`), así que son ~7,5 % y ~2,3 % del procesador entero. La GPU total (39 %) incluye el video que se reproducía.
- **Conclusión:** portal ScreenCast + `pipewiresrc` + GStreamer de /usr/bin graba imagen, sistema y micrófono en un MKV que cierra bien con EOS. La captura de Linux queda decidida; NVENC confirmado en la sobremesa. Para el motor: el ritmo es variable (~30 fps de media, huecos de hasta 128 ms), así que una salida a 30 fps constantes necesita `videorate` o `-r 30` al pasar a MP4, y el desfase A/V todavía no está medido (falta el banco de destello y pitido).
