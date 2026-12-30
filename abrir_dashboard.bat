@echo off
chcp 65001 >nul
cd /d "%~dp0app"
title Dashboard de pendientes
"..\.venv\Scripts\python.exe" servidor.py
