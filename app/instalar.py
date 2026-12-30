"""Instalación en un computador nuevo: verifica requisitos y crea los accesos directos del Escritorio.
Lo ejecuta instalar.bat después de crear el entorno de Python."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pythoncom
import win32com.client
from win32com.shell import shell, shellcon

import acceso

RAIZ = Path(__file__).resolve().parent.parent
CHROME = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
          Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")]


def requisitos() -> list[str]:
    faltan = []
    try:
        win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
    except pythoncom.com_error:
        faltan.append("Outlook clásico (el nuevo Outlook no permite leer el correo desde otras apps)")
    if not any(p.is_file() for p in CHROME):
        faltan.append("Google Chrome (para leer Teams web)")
    if not shutil.which("omp"):
        faltan.append("omp en el PATH (motor de IA que detecta los pendientes)")
    return faltan


def accesos_directos() -> Path:
    escritorio = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, None, 0))
    ws = win32com.client.Dispatch("WScript.Shell")
    for nombre, bat, desc, icono, estilo in (
        ("Mis pendientes", "abrir_dashboard.bat", "Abrir el dashboard de pendientes", "imageres.dll,111", 7),
        ("Mis pendientes - reconectar Teams", "iniciar_sesion_teams.bat", "Volver a iniciar sesión en Teams", "imageres.dll,77", 1),
    ):
        lnk = ws.CreateShortcut(str(escritorio / f"{nombre}.lnk"))
        lnk.TargetPath = str(RAIZ / bat)
        lnk.WorkingDirectory = str(RAIZ)
        lnk.Description = desc
        lnk.IconLocation = rf"C:\Windows\System32\{icono}"
        lnk.WindowStyle = estilo
        lnk.Save()
    return escritorio


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"Accesos directos creados en {accesos_directos()}")
    if not acceso.configurada():
        acceso.pedir()
    faltan = requisitos()
    if faltan:
        print("\nFalta instalar o configurar:")
        for f in faltan:
            print(f"  - {f}")
    else:
        print("Requisitos OK: Outlook clásico, Chrome y omp.")
