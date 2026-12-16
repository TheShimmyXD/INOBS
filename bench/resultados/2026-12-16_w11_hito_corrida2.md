# Hito Primera cinta, w11 (2026-12-16_10-46-32)

Script: `bench/hito.py`. Archivo medido: `INOBS_2026-12-16_10-45-51.mp4` (grabado desde la ventana).
Resultado: cumple los chequeos automáticos; la aprobación del video es del autor.

## Versiones
- Python 3.12.10 (python.exe)
- ffprobe version 9.1-essentials_build-www.gyan.dev Copyright (c) 2007-2026 the FFmpeg developers

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=562000/18733|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=37.486479
```

## Duración por pista
```
stream|index=0|codec_type=video|duration=37.466000|nb_frames=1124
stream|index=1|codec_type=audio|duration=37.486479|nb_frames=1759
```
Contenedor: 37.49 s; imagen: 37.47 s, 1124 cuadros (30.00 fps de media).
Hueco de imagen más largo: 34 ms (en t = 37.23 s).

## Audio (volumedetect)
- Pista de audio 0: media -12.4 dB, pico -0.5 dB

## Chequeos
- sí: imagen y audio dentro de 1.0 s
- sí: ningún hueco de imagen mayor que 0.2 s
- sí: ningún pico de audio en -0.1 dB o más
