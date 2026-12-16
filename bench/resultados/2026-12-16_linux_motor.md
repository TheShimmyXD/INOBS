# Motor Linux: portal + GStreamer + ffmpeg a MP4 (2026-12-16_00-11-28)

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
- cumple: desfase: 30 pares; mediana +39 ms, peor +50 ms (+ = audio tarde) (< 100 ms)

## ffprobe
```
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=904000/30133|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=30.133000
```
Cuadros de video contados: 904 en 30.13 s.
Destellos detectados: 30 · pitidos detectados: 30.
Desfases (ms): +44, +47, +50, +31, +34, +37, +39, +8, +45, +47, +50, +31, +34, +36, +39, +42, +44, +47, +50, +31, +34, +36, +39, +42, +44, +47, +50, +31, +34, +37.

## Carga a mitad de la grabación
- CPU de gst-launch (top; 100 % = un hilo de 12): 22,0 %
- GPU NVENC: 6 % · GPU total: 7 %

Nota: el desfase incluye la sincronía del propio ffplay (salida de audio frente a pantalla),
que es lo que vería y oiría quien graba.
Resolución del medidor: medido sobre el propio patrón, 0 a 19 ms (silencedetect detecta por
bloques de audio de unos 21 ms).
