@echo off
cd /d "%~dp0"
echo Iniciando Next Read en http://127.0.0.1:8766 ...
"C:\Users\carlo\AppData\Local\Python\bin\python.exe" server.py
if errorlevel 1 (
    echo.
    echo Hubo un error al iniciar el servidor.
    pause
)
