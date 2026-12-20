@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================================
echo   Instalador automatico - Descargador yt-dlp (Windows 11)
echo ========================================================
echo.

:: Comprobar si winget esta disponible
where winget >nul 2>nul
if errorlevel 1 (
    echo [ERROR] No se encontro winget en este sistema.
    echo.
    echo Instala "App Installer" ^(Instalador de aplicaciones^) desde Microsoft Store:
    echo   https://apps.microsoft.com/detail/9NBLGGH4NNS1
    echo.
    echo Despues de instalarlo, vuelve a ejecutar install.bat.
    pause
    exit /b 1
)

set "INSTALLED_ANY=0"
set "ERRORS=0"

:: 1. Verificar / instalar Python 3.12
set "HAS_PYTHON="
for /f "delims=" %%I in ('where python 2^>nul') do call :try_python "%%I"
if not defined HAS_PYTHON (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "HAS_PYTHON=1"
)
if not defined HAS_PYTHON (
    if exist "%APPDATA%\uv\python" (
        for /d %%D in ("%APPDATA%\uv\python\cpython-*") do (
            if exist "%%D\python.exe" call :try_python "%%D\python.exe"
        )
    )
)

if defined HAS_PYTHON (
    echo [OK] Python ya esta instalado.
) else (
    echo [1/3] Instalando Python 3.12 con winget...
    winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [AVISO] No se pudo completar la instalacion de Python.Python.3.12.
        set "ERRORS=1"
    ) else (
        echo [OK] Python 3.12 instalado correctamente.
        set "INSTALLED_ANY=1"
    )
)
echo.

:: 2. Verificar / instalar yt-dlp
set "HAS_YTDLP="
where yt-dlp >nul 2>nul
if not errorlevel 1 set "HAS_YTDLP=1"
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\yt-dlp.exe" set "HAS_YTDLP=1"

if defined HAS_YTDLP (
    echo [OK] yt-dlp ya esta instalado.
) else (
    echo [2/3] Instalando yt-dlp con winget...
    winget install --id yt-dlp.yt-dlp -e --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [AVISO] No se pudo completar la instalacion de yt-dlp.yt-dlp.
        set "ERRORS=1"
    ) else (
        echo [OK] yt-dlp instalado correctamente.
        set "INSTALLED_ANY=1"
    )
)
echo.

:: 3. Verificar / instalar FFmpeg
set "HAS_FFMPEG="
where ffmpeg >nul 2>nul
if not errorlevel 1 set "HAS_FFMPEG=1"
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" set "HAS_FFMPEG=1"

if defined HAS_FFMPEG (
    echo [OK] ffmpeg ya esta instalado.
) else (
    echo [3/3] Instalando FFmpeg con winget...
    winget install --id Gyan.FFmpeg -e --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [AVISO] No se pudo completar la instalacion de Gyan.FFmpeg.
        set "ERRORS=1"
    ) else (
        echo [OK] FFmpeg instalado correctamente.
        set "INSTALLED_ANY=1"
    )
)
echo.

echo ========================================================
if "%ERRORS%"=="1" (
    echo   Finalizado con advertencias. Revisa los mensajes arriba.
) else (
    echo   Instalacion completada. Ya puedes ejecutar run.bat.
)
if "%INSTALLED_ANY%"=="1" (
    echo   Nota: Si acabas de instalar Python o FFmpeg, reinicia la
    echo   terminal ^(o cierra y abre el Explorador^) para que Windows
    echo   actualice el PATH antes de ejecutar run.bat.
)
echo ========================================================
echo.
pause
exit /b 0

:try_python
if defined HAS_PYTHON exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "import sys" >nul 2>nul
if not errorlevel 1 set "HAS_PYTHON=1"
exit /b 0
