"""Entrega de prompts a las sesiones de omp abiertas en Tern, por su línea de comandos (`tern --help`)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

NUEVA = "nueva"
# Los prompts llevan mensajes institucionales: solo van a sesiones con un modelo de Anthropic.
FAMILIAS = ("claude", "opus", "sonnet", "haiku")
ESTE_EQUIPO = 0  # `host` de los paneles locales; los de equipos remotos no ven los archivos de este


class ErrorTern(RuntimeError):
    pass


def _tern(*args: str, comando: list[str] | None = None) -> object:
    """Ejecuta `tern ARGS --json [-- COMANDO]` y devuelve su respuesta."""
    exe = shutil.which("tern")
    if not exe:
        raise ErrorTern("No se encontró Tern en este equipo.")
    # Sin TERN_*: el resultado no depende de desde qué panel se inició el servidor.
    env = {k: v for k, v in os.environ.items() if not k.startswith("TERN_")}
    try:
        r = subprocess.run([exe, *args, "--json", *(["--", *comando] if comando else [])], capture_output=True, text=True,
                           encoding="utf-8", timeout=20, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise ErrorTern("Tern no respondió.")
    if r.returncode:
        raise ErrorTern(f"Tern: {(r.stderr or r.stdout).strip()[-300:]}")
    return json.loads(r.stdout)


def _motivo(a: dict) -> str | None:
    """Por qué no conviene enviar a esta sesión, o None si se puede."""
    if a["state"] != "idle":
        return {"working": "trabajando", "waiting_input": "espera tu respuesta"}.get(a["state"], "cerrada")
    if not (a.get("model") or "").lower().startswith(FAMILIAS):
        return "su modelo no es de Anthropic"
    return None


def sesiones() -> list[dict]:
    """Sesiones de omp abiertas en Tern en este equipo. Vacía si Tern no está abierto."""
    try:
        agentes = _tern("agents", "--all-windows")
    except ErrorTern:
        return []
    return [{"id": str(a["pane"]), "titulo": a.get("title") or "omp", "carpeta": Path(a.get("cwd") or "").name,
             "modelo": a.get("model") or "", "motivo": _motivo(a), "ventana": a.get("window") or ""}
            for a in agentes if a["host"] == ESTE_EQUIPO and Path(a.get("program") or "").stem.lower() == "omp"]


def enviar(sesion: str, archivo: Path) -> str:
    """Escribe en la sesión la orden de leer el prompt y la muestra. Devuelve su título."""
    destino = next((s for s in sesiones() if s["id"] == sesion), None)
    if not destino:
        raise ErrorTern("Esa sesión ya no está abierta en Tern. Elige otra.")
    if destino["motivo"]:
        raise ErrorTern(f"No se envió: la sesión «{destino['titulo']}» no está disponible ({destino['motivo']}).")
    ventana = ("--window", destino["ventana"])
    _tern("run", sesion, f'Lee completo el archivo "{archivo}" y resuélvelo siguiendo sus instrucciones.', *ventana)
    _tern("focus", sesion, *ventana)
    return destino["titulo"]


def abrir_nueva(comando: list[str], carpeta: Path) -> None:
    """omp en una pestaña nueva de Tern; si Tern no está abierto o no existe, en una consola aparte."""
    try:
        bloque = _tern("new", "tab", "--cwd", str(carpeta), "--keep-open", comando=comando)
        _tern("focus", str(bloque["block"]))
    except ErrorTern:
        subprocess.Popen(comando, cwd=carpeta, creationflags=subprocess.CREATE_NEW_CONSOLE)
