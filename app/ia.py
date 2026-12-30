"""Llamadas al motor de IA en modo no interactivo (por defecto `omp -p`)."""
from __future__ import annotations

import json
import shutil
import subprocess

from comun import APP, DATOS, Config, escribir_json

TMP = DATOS / "tmp"


class ErrorIA(RuntimeError):
    pass


def _ejecutar(cfg: Config, prompt: str, datos: dict, instruccion: str) -> str:
    TMP.mkdir(exist_ok=True)
    escribir_json(TMP / "lote.json", datos)
    exe = shutil.which(cfg.comando_ia[0])
    if not exe:
        raise ErrorIA(f"No se encontró el motor de IA '{cfg.comando_ia[0]}' en el PATH.")
    cmd = [exe, *cfg.comando_ia[1:], "--model", cfg.modelo_ia,
           "--system-prompt", (APP / "prompts" / prompt).read_text(encoding="utf-8"), "@lote.json", instruccion]
    try:
        r = subprocess.run(cmd, cwd=TMP, capture_output=True, text=True, encoding="utf-8", timeout=900)
    except subprocess.TimeoutExpired:
        raise ErrorIA("El motor de IA no respondió en 15 minutos.")
    finally:
        (TMP / "lote.json").unlink(missing_ok=True)
    if r.returncode != 0:
        raise ErrorIA(f"El motor de IA terminó con código {r.returncode}: {(r.stderr or r.stdout)[-800:]}")
    return r.stdout


def _tareas(cfg: Config, prompt: str, datos: dict) -> list[dict]:
    salida = _ejecutar(cfg, prompt, datos,
                       "Procesa el lote del archivo adjunto según tus instrucciones. Responde solo con el JSON.")
    ini, fin = salida.find("{"), salida.rfind("}")
    if ini < 0 or fin < ini:
        raise ErrorIA(f"La IA no devolvió JSON: {salida[:300]}")
    try:
        tareas = json.loads(salida[ini:fin + 1]).get("tareas")
    except json.JSONDecodeError as e:
        raise ErrorIA(f"JSON inválido de la IA ({e}): {salida[:300]}")
    if not isinstance(tareas, list):
        raise ErrorIA("La respuesta de la IA no tiene la lista 'tareas'.")
    return [t for t in tareas if isinstance(t, dict)]


def extraer(cfg: Config, datos: dict) -> list[dict]:
    return [t for t in _tareas(cfg, "extraccion.md", datos) if t.get("titulo")]


def proponer_pasos(cfg: Config, datos: dict) -> list[dict]:
    """[{id, pasos}] para tareas que quedaron sin checklist."""
    ids = {t["id"] for t in datos["tareas"]}
    return [{"id": t["id"], "pasos": t.get("pasos")} for t in _tareas(cfg, "pasos.md", datos) if t.get("id") in ids]


def resumir(cfg: Config, datos: dict) -> str:
    return _ejecutar(cfg, "resumen.md", datos, "Prepara el plan con el JSON adjunto.").strip()
