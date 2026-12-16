# Parada con la pantalla quieta, linux (2026-12-16_00-14-19)

Script: `bench/parada.py --seconds 20 --hilos`. Motor: `services/_04_service_linux_engine.py`, llamado en hilos propios.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 20 s.

stop() tardó 1.2 s. Imagen: 20.13 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=20.133000|nb_frames=604
stream|index=1|codec_type=audio|duration=20.050000|nb_frames=941
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido
