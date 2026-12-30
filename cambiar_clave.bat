@echo off
chcp 65001 >nul
cd /d "%~dp0app"
title Contraseña del dashboard
"..\.venv\Scripts\python.exe" acceso.py
pause
