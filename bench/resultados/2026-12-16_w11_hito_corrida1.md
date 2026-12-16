# Hito Primera cinta, w11 (2026-12-16_10-43-43)

Script: `bench/hito.py`. Archivo medido: `INOBS_2026-12-16_10-42-58.mp4` (grabado desde la ventana).
Resultado: no cumple los chequeos automáticos; la aprobación del video es del autor.

## Versiones
- Python 3.12.10 (python.exe)
- ffprobe version 9.1-essentials_build-www.gyan.dev Copyright (c) 2007-2026 the FFmpeg developers

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=958000/31933|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=31.971646
```

## Duración por pista
```
stream|index=0|codec_type=video|duration=31.933000|nb_frames=958
stream|index=1|codec_type=audio|duration=31.971646|nb_frames=1500
```
Contenedor: 31.97 s; imagen: 31.93 s, 958 cuadros (30.00 fps de media).
Hueco de imagen más largo: 34 ms (en t = 31.83 s).

## Audio (volumedetect)
- Pista de audio 0: media -10.6 dB, pico 0.0 dB

## Chequeos
- sí: imagen y audio dentro de 1.0 s
- sí: ningún hueco de imagen mayor que 0.2 s
- NO: ningún pico de audio en -0.1 dB o más
