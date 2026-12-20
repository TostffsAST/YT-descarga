@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "APP_SCRIPT=%~dp0app.py"
if not exist "%APP_SCRIPT%" (
    echo [ERROR] No se encontro app.py en "%~dp0".
    pause
    exit /b 1
)

set "PYTHON_EXE="

:: 1. Probar lanzador py -3 (si esta instalado)
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -c "import tkinter" >nul 2>nul
    if %errorlevel%==0 (
        for /f "delims=" %%I in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "PYTHON_EXE=%%I"
    )
)

:: 2. Probar python en PATH (evitando el alias vacio de Microsoft Store)
if not defined PYTHON_EXE (
    for /f "delims=" %%I in ('where python 2^>nul') do (
        if not defined PYTHON_EXE (
            "%%I" -c "import tkinter" >nul 2>nul
            if not errorlevel 1 set "PYTHON_EXE=%%I"
        )
    )
)

:: 3. Buscar Python administrado por uv en %APPDATA%\uv\python
if not defined PYTHON_EXE (
    if exist "%APPDATA%\uv\python" (
        for /d %%D in ("%APPDATA%\uv\python\cpython-*") do (
            if not defined PYTHON_EXE (
                if exist "%%D\python.exe" (
                    "%%D\python.exe" -c "import tkinter" >nul 2>nul
                    if not errorlevel 1 set "PYTHON_EXE=%%D\python.exe"
                )
            )
        )
    )
)

:: 4. Ultimo recurso: uv run --no-project
if not defined PYTHON_EXE (
    where uv >nul 2>nul
    if %errorlevel%==0 (
        start "" uv run --no-project python "%APP_SCRIPT%"
        exit /b 0
    )
    echo [ERROR] No se encontro una instalacion de Python 3 con Tkinter.
    echo Ejecuta install.bat o instala Python con: winget install Python.Python.3.12
    pause
    exit /b 1
)

:: Usar pythonw.exe si existe al lado de python.exe para no dejar consola negra abierta
for %%F in ("%PYTHON_EXE%") do set "PYTHONW_EXE=%%~dpFpythonw.exe"
if exist "%PYTHONW_EXE%" (
    start "" "%PYTHONW_EXE%" "%APP_SCRIPT%"
) else (
    start "" "%PYTHON_EXE%" "%APP_SCRIPT%"
)
exit /b 0
