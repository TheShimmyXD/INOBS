# Prueba de corte, linux (2026-12-15_23-33-38)

Script: `bench/corte.py --seconds 10`. Corte: SIGKILL a gst-launch y al proceso hijo, a los 10 s.
Último contador del hijo antes del corte: `t=9.0 s {}`.
Resultado: cumple (MP4 recuperado con imagen y audio, duración
10 ± 2 s y al menos 8.5 s de imagen).

## Lo que quedó tras el corte
```
corte_linux_2026-12-15_23-33-38.mkv: 0.00 s, 298 cuadros
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=30/1|start_time=0.000000
stream|index=1|codec_name=flac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.030000
stream|index=2|codec_name=flac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.020000
format|duration=N/A
```

## MP4 recuperado con recover()
```
corte_linux_2026-12-15_23-33-38.mp4: 10.01 s, 298 cuadros
stream|index=0|codec_name=h264|codec_type=video|width=1920|height=1080|avg_frame_rate=298000/9933|start_time=0.000000
stream|index=1|codec_name=aac|codec_type=audio|channels=2|avg_frame_rate=0/0|start_time=0.000000
format|duration=10.014000
Imagen: 9.93 s (298 cuadros a 30 fps).
```
