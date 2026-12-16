# Hito Primera cinta, linux (2026-12-16_00-07-20)

Script: `bench/hito.py`. Archivo medido: `INOBS_2026-12-16_00-06-08.mp4` (grabado desde la ventana).
Resultado: cumple los chequeos automáticos; la aprobación del video es del autor.

## Versiones
- Python 3.14.4 (python)
- ffprobe version 8.0.1-3ubuntu2 Copyright (c) 2007-2025 the FFmpeg developers
- GStreamer 1.28.2

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=30/1|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=21.246000
```

## Duración por pista
```
stream|index=0|codec_type=video|duration=21.200000|nb_frames=636
stream|index=1|codec_type=audio|duration=21.246000|nb_frames=997
```
Contenedor: 21.25 s; imagen: 21.20 s, 636 cuadros (30.00 fps de media).
Hueco de imagen más largo: 34 ms (en t = 21.13 s).

## Audio (volumedetect)
- Pista de audio 0: media -21.8 dB, pico -3.8 dB

## Chequeos
- sí: imagen y audio dentro de 1.0 s
- sí: ningún hueco de imagen mayor que 0.2 s
- sí: ningún pico de audio en -0.1 dB o más
## Lo que pasó al parar (registro de la ventana)

- 00:06:10 portal listo y grabación con nvh264enc, audio del sistema (monitor de la salida analógica) y micrófono analógico.
- Parar hacia 00:06:43 (unos 33 s de grabación): GStreamer no cerró en 20 s tras el EOS y se cortó (código -9) a las 00:07:03.
- El MP4 se rehízo del MKV cortado y dura 21,2 s: faltan unos 12 s, todas las pistas a la vez.
- El registro de GStreamer se borró al terminar, así que la causa no quedó medida. Desde esta corrida el motor lo conserva si gst-launch falla.

Resultado: no cumple el hito (cierre colgado y unos 12 s perdidos), aunque lo grabado está sano.
