@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creazione ambiente virtuale Python...
    python -m venv .venv
    if errorlevel 1 (
        echo Errore: assicurati che Python 3.10+ sia installato e nel PATH.
        pause
        exit /b 1
    )
    echo Installazione dipendenze...
    .venv\Scripts\pip install -r requirements.txt
)

start "" .venv\Scripts\pythonw.exe app.py
