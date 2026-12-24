@echo off
REM TESTIGO - servidor (captura MIDI + audio). Uso: run.bat [--demo] [--list] [--midi "..." --device N]
cd /d %~dp0
if not exist .venv (
    echo Creando entorno virtual...
    python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
python capture.py %*
pause
