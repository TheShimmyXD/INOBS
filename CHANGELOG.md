# Changelog

Todos los cambios relevantes de INOBS se registran aquí.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones
[SemVer](https://semver.org/lang/es/): MAYOR.MENOR.PARCHE.

## [Sin publicar]

## [0.1.1] - 2026-12-16

### Corregido
- Windows: ffmpeg ya no abre una consola al grabar ni al guardar. Desde `pythonw` Windows
  le abría una ventana propia y, si se cerraba, ffmpeg moría: la imagen quedaba congelada
  en el último cuadro y solo seguía el audio (una grabación de 27 min salió con 7,7 s de
  video).
- Si la captura se corta sola mientras graba, la app ya no sigue como si nada: para,
  guarda lo grabado hasta ese momento y lo avisa en la ventana (transición
  `engine_lost` en la máquina de estados).
- El registro de ffmpeg se conserva cuando termina con error (antes se borraba aunque el
  aviso del log apuntara a él).
- Windows: la ventana sale en la barra de tareas como INOBS, con su ícono, y no agrupada
  con Python (AppUserModelID en el proceso y en la ventana).

### Agregado
- `shortcut.py`: crea el acceso del menú Inicio con el ícono de varios tamaños
  (`resources/inobs.ico`) y el AppUserModelID de INOBS; `install.bat` lo llama.

## [0.1.0] - 2026-12-16

### Agregado
- Ventana de Grabar y Parar con contador, carpeta recordada y recuperación de una
  grabación cortada.
- Motor de Linux (portal de Wayland, PipeWire y GStreamer) y de Windows 11 (DXGI, WASAPI
  y ffmpeg), con un MP4 por grabación.
- Logo (sello con un punto de grabación) e icono de la ventana; README con capturas en
  claro y oscuro.
- Instaladores `install.sh` (Linux) e `install.bat` (Windows), `requirements*.txt` y
  licencia MIT.
