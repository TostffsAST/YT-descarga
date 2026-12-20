# YT-DLP Downloader GUI (Windows 11)

Interfaz gráfica de escritorio ligera para `yt-dlp` y `ffmpeg` hecha en Python 3 + Tkinter (sin dependencias externas de `pip`).

## Requisitos

- Windows 11
- Python 3 con Tkinter (incluido en el instalador oficial de Python o en Python administrado por `uv`)
- `yt-dlp` (instalable con `winget install yt-dlp.yt-dlp`)
- `ffmpeg` (instalable con `winget install Gyan.FFmpeg`)

> La aplicación detecta `yt-dlp` y `ffmpeg` automáticamente tanto en `PATH` como en rutas típicas de `winget` (`%LOCALAPPDATA%\Microsoft\WinGet\Links` y `Packages`).

## Cómo ejecutarlo

1. Haz doble clic en `run.bat` (cambia automáticamente al directorio del proyecto con `cd /d "%~dp0"`, evitando `C:\Windows\System32`).
2. También puedes ejecutarlo manualmente desde PowerShell en la carpeta del proyecto:
   ```powershell
   python app.py
   ```
   O si usas `uv`:
   ```powershell
   uv run --no-project python app.py
   ```

## Funciones incluidas

- **Entrada múltiple**: pega una o varias URLs de YouTube (una por línea o separadas por espacio; elimina duplicados automáticamente).
- **Modos**: Video (`MP4` con `--merge-output-format mp4`) o Audio (`MP3` con `-x --audio-format mp3`).
- **Límite de resolución**: Máxima, 2160p, 1440p, 1080p, 720p, 480p y 360p.
- **Playlists**: checkbox **"Descargar playlist completa"** desactivado por defecto (siempre pasa `--no-playlist` si no está marcado).
- **Destino fijo y seguro**: siempre guarda en `C:\Users\<usuario>\Downloads` usando `-P` y validando que nunca se use `C:\Windows\System32` como `cwd` o salida.
- **Progreso en vivo**: hilo en segundo plano con barra de progreso, porcentaje, velocidad, ETA, fase (`[Merger]`, `[ExtractAudio]`, elemento de playlist) y consola embebida con colores.
- **Control**: botón **Cancelar** (termina el árbol de procesos de `yt-dlp` y `ffmpeg`), **Abrir carpeta Descargas** y **Actualizar yt-dlp** (`yt-dlp -U`).
- **Limpieza**: elimina archivos temporales residuales (`.part`, `.ytdl`, `.temp`, `.part-Frag*`) creados durante la descarga actual sin tocar archivos previos del usuario.
- **Verificación al iniciar**: muestra badges de estado de `yt-dlp` y `ffmpeg`, y avisa claramente antes de iniciar una fusión MP4 o conversión MP3 si falta `ffmpeg`.

## Archivos del proyecto

- `app.py` — Aplicación completa en Python 3 + Tkinter.
- `run.bat` — Lanzador para Windows 11 con detección automática de Python y `cd /d "%~dp0"`.
- `README.md` — Guía rápida de uso.
