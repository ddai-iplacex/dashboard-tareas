@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Se abrira Chrome con un perfil propio de la app. Inicia sesion en Teams con tu cuenta institucional.
echo La ventana se cierra sola cuando Teams termina de cargar.
echo.
".venv\Scripts\python.exe" app\actualizar.py --login-teams
echo.
pause
