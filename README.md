# Descargador yt-dlp (GUI para Windows 11)

Interfaz gráfica de escritorio ligera para `yt-dlp` y `ffmpeg` hecha en Python 3 + Tkinter. Disponible tanto como **versión 100% portable** (un único `.zip` con todo incluido) como desde código fuente.

## Versión portable (para cualquier usuario)

No necesitas instalar Python, `winget`, `yt-dlp` ni `ffmpeg`. Todo viene empaquetado en un único archivo `.zip` listo para descomprimir y usar:

- **Descarga directa (Google Drive)**: [Descargador-yt-dlp-Portable-Win11.zip](https://drive.google.com/file/d/14HOGVNEFPAvynVA4JPNxLsmeFYlNla26/view?usp=drivesdk) (`210.9 MB`)
- **Carpeta en Google Drive**: [Descargador-yt-dlp-Portable](https://drive.google.com/drive/folders/1yZm-sGdhd7trj45WI5lJAYKBdl4bop4l)

### Pasos para usarla
1. **Descarga el archivo `.zip`** desde el enlace de Google Drive de arriba (`Descargador-yt-dlp-Portable-Win11.zip`).
2. **Descomprímelo** en una carpeta de tu PC (haz clic derecho sobre el `.zip` → *Extraer todo...*).
3. **Ábrelo**: entra a la carpeta descomprimida y haz doble clic en **`Descargador yt-dlp.exe`**.

### Qué incluye el `.zip`
```text
Descargador yt-dlp.exe     # Aplicación gráfica portable (Windows 11)
_internal\                 # Entorno Python + Tkinter empaquetado
bin\
  ├─ yt-dlp.exe            # v2026.12.12
  ├─ ffmpeg.exe            # v9.1-full_build (gyan.dev)
  └─ ffprobe.exe           # v9.1-full_build (gyan.dev)
```

> **Nota sobre Windows SmartScreen**: al abrir `Descargador yt-dlp.exe` por primera vez, Windows puede mostrar el aviso *"Windows protegió su PC"* porque el ejecutable no cuenta con firma digital comercial. Haz clic en ***Más información*** → ***Ejecutar de todas formas***.

> **Importante**: no muevas `Descargador yt-dlp.exe` fuera de su carpeta; debe permanecer junto a `_internal\` y `bin\`. Las descargas se guardan siempre en tu carpeta **Descargas** (`%USERPROFILE%\Downloads`).

> **Actualizaciones**: puedes mantener `yt-dlp` al día directamente con el botón **Actualizar yt-dlp** dentro de la app (ejecuta `bin\yt-dlp.exe -U`).

> **Nota sobre el repositorio Git**: los binarios pesados (`.exe`, `.zip`, `bin/`, `dist/`, `dist_package/`, `build/`, `*.spec`) están excluidos en `.gitignore` para mantener el repositorio ligero; por eso el ejecutable portable se distribuye desde Google Drive.

## Uso rápido desde el repositorio (Windows 11)

1. **Descarga y extrae el proyecto**: en GitHub haz clic en **Code → Download ZIP** y extrae el contenido en una carpeta de tu PC (por ejemplo, en *Documentos* o el *Escritorio*).
2. **Instala las dependencias**: haz doble clic en **`install.bat`**. Comprobará automáticamente si te falta **Python 3.12**, **yt-dlp** o **FFmpeg** y los instalará usando `winget` (solo lo que falte).
3. **Abre la aplicación**: haz doble clic en **`run.bat`** para iniciar el descargador.

> **Nota sobre Windows SmartScreen**: al ejecutar `install.bat` o `run.bat` por primera vez, Windows puede mostrar el aviso *"Windows protegió su PC"*. Haz clic en ***Más información*** → ***Ejecutar de todas formas***.

> Si `install.bat` acaba de instalar Python o FFmpeg, reinicia la terminal (o cierra y vuelve a abrir la ventana del Explorador) antes de lanzar `run.bat` para que Windows actualice el `PATH`.

## Requisitos (solo modo código fuente)

- Windows 11 con `winget` (incluido en *App Installer* desde Microsoft Store).
- Python 3 con Tkinter (`Python.Python.3.12`), `yt-dlp` (`yt-dlp.yt-dlp`) y `ffmpeg` (`Gyan.FFmpeg`) — todos instalados automáticamente por `install.bat` si faltan.

> La aplicación prioriza automáticamente los binarios portables dentro de `<carpeta_app>\bin\` y, si no existen, busca `yt-dlp` y `ffmpeg` en `PATH` y en rutas típicas de `winget` (`%LOCALAPPDATA%\Microsoft\WinGet\Links` y `Packages`).

## Ejecución manual (opcional)

Desde PowerShell dentro de la carpeta del proyecto:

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
- **Destino fijo y seguro**: siempre guarda en la carpeta `Downloads` del usuario actual (`%USERPROFILE%\Downloads`) usando `-P` y validando que nunca se use `C:\Windows\System32` como `cwd` o salida.
- **Progreso en vivo**: hilo en segundo plano con barra de progreso, porcentaje, velocidad, ETA, fase (`[Merger]`, `[ExtractAudio]`, elemento de playlist) y consola embebida con colores.
- **Control**: botón **Cancelar** (termina el árbol de procesos de `yt-dlp` y `ffmpeg`), **Abrir carpeta Descargas** y **Actualizar yt-dlp** (`yt-dlp -U`).
- **Limpieza**: elimina archivos temporales residuales (`.part`, `.ytdl`, `.temp`, `.part-Frag*`) creados durante la descarga actual sin tocar archivos previos del usuario.
- **Verificación al iniciar**: muestra badges de estado de `yt-dlp` y `ffmpeg`, y avisa claramente antes de iniciar una fusión MP4 o conversión MP3 si falta `ffmpeg`.

## Archivos del proyecto

- `install.bat` — Instalador automático de Python 3.12, `yt-dlp` y `FFmpeg` mediante `winget`.
- `run.bat` — Lanzador para Windows 11 con detección automática de Python y `cd /d "%~dp0"`.
- `app.py` — Aplicación completa en Python 3 + Tkinter (compatible con PyInstaller y `bin\` portable).
- `README.md` — Guía rápida de la versión portable y del modo código fuente.
