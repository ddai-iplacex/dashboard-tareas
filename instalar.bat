@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Instalando el Dashboard de pendientes en %CD%
echo.
where py >nul 2>nul || (echo Falta Python 3.11 o superior: instalalo desde python.org y vuelve a ejecutar. & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || (echo No se pudo crear el entorno de Python. & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || (echo Fallo la instalacion de dependencias. & pause & exit /b 1)
".venv\Scripts\python.exe" app\instalar.py
echo.
echo Siguiente paso: ejecuta iniciar_sesion_teams.bat (una vez) y luego abre "Mis pendientes" desde el Escritorio.
pause
