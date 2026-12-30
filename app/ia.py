"""Llamadas al motor de IA en modo no interactivo (por defecto `omp -p`)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from comun import APP, DATOS, Config, escribir_json

TMP = DATOS / "tmp"
ACTOS = ("realizado", "por_realizar", "pendiente")  # partes del relato y grupos de tareas que lo sustentan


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


def _objeto(cfg: Config, prompt: str, datos: dict) -> dict:
    salida = _ejecutar(cfg, prompt, datos,
                       "Procesa el lote del archivo adjunto según tus instrucciones. Responde solo con el JSON.")
    ini, fin = salida.find("{"), salida.rfind("}")
    if ini < 0 or fin < ini:
        raise ErrorIA(f"La IA no devolvió JSON: {salida[:300]}")
    try:
        return json.loads(salida[ini:fin + 1])
    except json.JSONDecodeError as e:
        raise ErrorIA(f"JSON inválido de la IA ({e}): {salida[:300]}")


def _tareas(cfg: Config, prompt: str, datos: dict) -> list[dict]:
    tareas = _objeto(cfg, prompt, datos).get("tareas")
    if not isinstance(tareas, list):
        raise ErrorIA("La respuesta de la IA no tiene la lista 'tareas'.")
    return [t for t in tareas if isinstance(t, dict)]


def extraer(cfg: Config, datos: dict) -> list[dict]:
    return [t for t in _tareas(cfg, "extraccion.md", datos) if t.get("titulo")]


def proponer_pasos(cfg: Config, datos: dict) -> list[dict]:
    """[{id, pasos}] para tareas que quedaron sin checklist."""
    ids = {t["id"] for t in datos["tareas"]}
    return [{"id": t["id"], "pasos": t.get("pasos")} for t in _tareas(cfg, "pasos.md", datos) if t.get("id") in ids]


def relatar(cfg: Config, datos: dict) -> dict:
    """{titular, realizado, por_realizar, pendiente}. Se rechaza si cita un folio ajeno o si un acto no cita ninguno."""
    r = _objeto(cfg, "relato.md", datos)
    relato = {k: str(r.get(k) or "").strip() for k in ("titular", *ACTOS)}
    if not all(relato.values()):
        raise ErrorIA("El relato llegó incompleto.")
    citados = {a: set(re.findall(r"P-\d+", relato[a])) for a in relato}
    if sin_cita := [a for a in ACTOS if datos[a] and not citados[a]]:
        raise ErrorIA(f"El relato no citó tareas en: {', '.join(sin_cita)}.")
    ajenos = set().union(*citados.values()) - {t["folio"] for a in ACTOS for t in datos[a]}
    if ajenos:
        raise ErrorIA(f"El relato citó tareas que no existen: {', '.join(sorted(ajenos))}.")
    return relato


def revisar_privacidad(cfg: Config, textos: dict[str, str]) -> tuple[list[str], set[str]]:
    """(nombres de personas que aparecen, ids de los textos con información sensible de alguien)."""
    r = _objeto(cfg, "revision.md", {"textos": [{"id": i, "texto": t} for i, t in textos.items()]})
    nombres, sensibles = r.get("nombres"), r.get("sensibles")
    if not isinstance(nombres, list) or not isinstance(sensibles, list):
        raise ErrorIA("La revisión de privacidad llegó incompleta.")
    return [x for x in nombres if isinstance(x, str)], {str(x) for x in sensibles} & textos.keys()


def resumir(cfg: Config, datos: dict) -> str:
    return _ejecutar(cfg, "resumen.md", datos, "Prepara el plan con el JSON adjunto.").strip()
