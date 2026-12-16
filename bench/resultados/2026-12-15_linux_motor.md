# Motor Linux: portal + GStreamer + ffmpeg a MP4 (2026-12-15_23-13-31)

Script: `bench/motor_linux.py --seconds 30`. Motor: `services/_04_service_linux_engine.py`.
Patrón en pantalla y altavoz: ffplay, destello blanco y pitido de 1 kHz de 0.1 s cada segundo.

## Versiones
- gst-launch-1.0 version 1.28.2 (/usr/bin/gst-launch-1.0)
- ffprobe version 8.0.1-3ubuntu2 Copyright (c) 2007-2025 the FFmpeg developers
- Python 3.13.5 (/usr/bin, .venv)
- NVIDIA GeForce GTX 1660 SUPER, 580.196.07

## Resultado
- cumple: duración 30.13 s (pedido 30 ± 0,5)
- cumple: fps 30.00 (≥ 29)
- cumple: audio presente
- NO cumple: desfase: no se pudo medir (sin pares destello-pitido) (< 100 ms)

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=904000/30133|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=30.133000
```
Cuadros de video contados: 904 en 30.13 s.
Destellos detectados: 30 · pitidos detectados: 0.
Desfases (ms): ninguno.

## Carga a mitad de la grabación
- CPU de gst-launch (top; 100 % = un hilo de 12): 20,8 %
- GPU NVENC: 6 % · GPU total: 7 %

Nota: el desfase incluye la sincronía del propio ffplay (salida de audio frente a pantalla),
que es lo que vería y oiría quien graba.
Resolución del medidor: medido sobre el propio patrón, 0 a 19 ms (silencedetect detecta por
bloques de audio de unos 21 ms).

---

# Motor Linux: portal + GStreamer + ffmpeg a MP4 (2026-12-15_23-15-38)

Script: `bench/motor_linux.py --seconds 30`. Motor: `services/_04_service_linux_engine.py`.
Patrón en pantalla y altavoz: ffplay, destello blanco y pitido de 1 kHz de 0.1 s cada segundo.

## Versiones
- gst-launch-1.0 version 1.28.2 (/usr/bin/gst-launch-1.0)
- ffprobe version 8.0.1-3ubuntu2 Copyright (c) 2007-2025 the FFmpeg developers
- Python 3.13.5 (/usr/bin, .venv)
- NVIDIA GeForce GTX 1660 SUPER, 580.196.07

## Resultado
- cumple: duración 30.13 s (pedido 30 ± 0,5)
- cumple: fps 30.00 (≥ 29)
- cumple: audio presente
- cumple: desfase: 30 pares; mediana +10 ms, peor +20 ms (+ = audio tarde) (< 100 ms)

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=904000/30133|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=30.133000
```
Cuadros de video contados: 904 en 30.13 s.
Destellos detectados: 30 · pitidos detectados: 31.
Desfases (ms): +14, +17, +20, +1, +4, +6, +9, +12, +14, +17, +20, +1, +4, +6, +9, +12, +15, +17, +20, +1, +4, +7, +9, +12, +15, +17, +20, +1, +4, +7.

## Carga a mitad de la grabación
- CPU de gst-launch (top; 100 % = un hilo de 12): 21,8 %
- GPU NVENC: 6 % · GPU total: 8 %

Nota: el desfase incluye la sincronía del propio ffplay (salida de audio frente a pantalla),
que es lo que vería y oiría quien graba.
Resolución del medidor: medido sobre el propio patrón, 0 a 19 ms (silencedetect detecta por
bloques de audio de unos 21 ms).
