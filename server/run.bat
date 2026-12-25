@echo off
REM TESTIGO - servidor (captura MIDI + audio). Uso: run.bat [--demo] [--list] [--midi "..." --device N]
cd /d %~dp0

REM python-rtmidi solo publica wheel para Python de 64 bits (win_amd64).
REM Usamos 'py -3.12' (64 bits); si no existe, cae en 'python' con aviso.
set "PYCMD=py -3.12"

if not exist .venv (
    echo Creando entorno virtual con Python 64-bit...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo [error] No se pudo crear el venv con 'py -3.12'.
        echo         Verifica que tengas Python 3.12 de 64 bits instalado.
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat
pip install --disable-pip-version-check --no-cache-dir -q -r requirements.txt
python capture.py %*
pause
