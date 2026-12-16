# Parada con la pantalla quieta, linux (2026-12-16_00-15-27)

Script: `bench/parada.py --seconds 20 --qt`. Motor: `services/_04_service_linux_engine.py`, llamado por el coordinador de la ventana, con el bucle de eventos de Qt.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 20 s.

stop() tardó 0.9 s. Imagen: 19.60 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=19.600000|nb_frames=588
stream|index=1|codec_type=audio|duration=19.550000|nb_frames=918
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido

## Parada con la pantalla quieta, linux (2026-12-16_00-24-44)

Script: `bench/parada.py --seconds 20 --qt`. Motor: `services/_04_service_linux_engine.py`, llamado por el coordinador de la ventana, con el bucle de eventos de Qt.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 5 s.

stop() tardó 0.9 s. Imagen: 19.77 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=19.766000|nb_frames=593
stream|index=1|codec_type=audio|duration=19.690000|nb_frames=924
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido

## Parada con la pantalla quieta, linux (2026-12-16_00-25-17)

Script: `bench/parada.py --seconds 20 --qt`. Motor: `services/_04_service_linux_engine.py`, llamado por el coordinador de la ventana, con el bucle de eventos de Qt.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 5 s.

stop() tardó 0.7 s. Imagen: 20.00 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=20.000000|nb_frames=600
stream|index=1|codec_type=audio|duration=19.930000|nb_frames=936
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido

## Parada con la pantalla quieta, linux (2026-12-16_00-25-39)

Script: `bench/parada.py --seconds 20 --qt`. Motor: `services/_04_service_linux_engine.py`, llamado por el coordinador de la ventana, con el bucle de eventos de Qt.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 5 s.

stop() tardó 0.7 s. Imagen: 19.77 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=19.766000|nb_frames=593
stream|index=1|codec_type=audio|duration=19.690000|nb_frames=924
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido

## Parada con la pantalla quieta, linux (2026-12-16_00-26-00)

Script: `bench/parada.py --seconds 20 --qt`. Motor: `services/_04_service_linux_engine.py`, llamado por el coordinador de la ventana, con el bucle de eventos de Qt.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 5 s.

stop() tardó 1.0 s. Imagen: 19.80 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=19.800000|nb_frames=594
stream|index=1|codec_type=audio|duration=19.730000|nb_frames=926
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido
## Parada con la pantalla quieta, linux (2026-12-16_00-27-10)

Script: `bench/parada.py --seconds 20 --qt --forzar-corte`. Motor: `services/_04_service_linux_engine.py`, llamado por el coordinador de la ventana, con el bucle de eventos de Qt.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 3 s. Corte forzado: SIGWINCH en vez de SIGINT; el MP4 debe salir recortado.

stop() tardó 3.8 s. Imagen: 20.10 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=20.100000|nb_frames=603
stream|index=1|codec_type=audio|duration=20.093000|nb_frames=943
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido

## Parada con la pantalla quieta, linux (2026-12-16_00-27-35)

Script: `bench/parada.py --seconds 20 --qt --forzar-corte`. Motor: `services/_04_service_linux_engine.py`, llamado por el coordinador de la ventana, con el bucle de eventos de Qt.
Pantalla sin cambios durante la grabación; sin patrón. Tope del EOS: 3 s. Corte forzado: SIGWINCH en vez de SIGINT; el MP4 debe salir recortado.

stop() tardó 3.8 s. Imagen: 19.60 s (pedido 20 s).

```
stream|index=0|codec_type=video|duration=19.600000|nb_frames=588
stream|index=1|codec_type=audio|duration=19.578000|nb_frames=919
```

- sí: stop() termina en menos de 5.0 s (con el paso a MP4)
- sí: imagen dentro de 1.0 s de lo pedido

