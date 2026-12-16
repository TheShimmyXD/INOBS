# Hito Primera cinta, linux (2026-12-16_00-10-38)

Script: `bench/hito.py`. Archivo medido: `INOBS_2026-12-16_00-09-14.mp4` (grabado desde la ventana).
Resultado: no cumple los chequeos automáticos; la aprobación del video es del autor.

## Versiones
- Python 3.14.4 (python)
- ffprobe version 8.0.1-3ubuntu2 Copyright (c) 2007-2025 the FFmpeg developers
- GStreamer 1.28.2

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=30/1|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=59.700000
```

## Duración por pista
```
stream|index=0|codec_type=video|duration=59.700000|nb_frames=1791
stream|index=1|codec_type=audio|duration=39.810000|nb_frames=1868
```
Contenedor: 59.70 s; imagen: 59.70 s, 1791 cuadros (30.00 fps de media).
Hueco de imagen más largo: 34 ms (en t = 59.23 s).

## Audio (volumedetect)
- Pista de audio 0: media -65.4 dB, pico -50.7 dB

## Chequeos
- NO: imagen y audio dentro de 1.0 s
- sí: ningún hueco de imagen mayor que 0.2 s
- sí: ningún pico de audio en -0.1 dB o más
