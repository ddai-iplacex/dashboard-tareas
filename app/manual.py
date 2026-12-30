"""Cambios del usuario sobre las tareas (manual.json). Los pide la interfaz local o llegan desde la página publicada;
solo escribe el proceso del servidor, así que un bloqueo en memoria basta."""
from __future__ import annotations

import re
import threading

import estado
from comun import MANUAL, TAREAS, ahora, escribir_json, iso, leer_json

FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_PASO, MAX_NOTA = 300, 4000

_bloqueo = threading.Lock()


def tarea(tid: str) -> dict | None:
    """La tarea con los cambios del usuario aplicados."""
    t = leer_json(TAREAS, {}).get(tid)
    return estado.efectiva(t, leer_json(MANUAL, {})) if t else None


def cambiar_tarea(tid: str, cuerpo: dict, momento: str | None = None) -> None:
    """`cuerpo`: estado (null vuelve al que propone la IA), nota, agregar_nota, posponer_hasta, privada.
    Con `momento` (un cambio hecho antes, en otro lugar) no pisa una decisión posterior.
    KeyError si no existe la tarea; ValueError si un valor no es válido."""
    if tid not in leer_json(TAREAS, {}):
        raise KeyError(tid)
    cambios = {}
    if "estado" in cuerpo:
        if cuerpo["estado"] is not None and cuerpo["estado"] not in estado.ESTADOS:
            raise ValueError("Estado inválido")
        cambios["estado"] = cuerpo["estado"]
    if "nota" in cuerpo:
        cambios["nota"] = str(cuerpo["nota"])[:MAX_NOTA]
    if "posponer_hasta" in cuerpo:
        v = cuerpo["posponer_hasta"]
        if v and not FECHA.match(str(v)):
            raise ValueError("Fecha inválida")
        cambios["posponer_hasta"] = v or None
    if "privada" in cuerpo:
        cambios["privada"] = iso(ahora()) if cuerpo["privada"] else None
    with _bloqueo:
        m = leer_json(MANUAL, {})
        previo = m.get(tid, {})
        if momento and previo.get("fecha", "") > momento:
            cambios.pop("estado", None)
            cambios.pop("posponer_hasta", None)
        if agregar := str(cuerpo.get("agregar_nota") or "").strip():
            cambios["nota"] = "\n".join(x for x in (previo.get("nota"), agregar) if x)[-MAX_NOTA:]
        e = {**previo, **cambios}
        if cambios.keys() - {"privada"}:  # marcarla privada no es un cambio de la tarea
            e["fecha"] = momento or iso(ahora())
        m[tid] = {k: v for k, v in e.items() if v not in (None, "")}
        escribir_json(MANUAL, m)


def cambiar_paso(tid: str, pid: str | None, cuerpo: dict, momento: str | None = None) -> dict:
    """Cambia el checklist sin tocar la `fecha` del cambio de estado. Sin `pid` crea un paso.
    KeyError si no existe la tarea o el paso; ValueError si el texto está vacío."""
    orden = {k: bool(cuerpo[k]) for k in ("hecho", "quitado", "rechazar") if k in cuerpo}
    if "texto" in cuerpo or pid is None:
        orden["texto"] = " ".join(str(cuerpo.get("texto") or "").split())[:MAX_PASO]
        if not orden["texto"]:
            raise ValueError("Escribe el paso")
    t = leer_json(TAREAS, {})[tid]
    with _bloqueo:
        m = leer_json(MANUAL, {})
        pid = estado.cambiar_paso(t, m.setdefault(tid, {}).setdefault("pasos", {}), pid, orden, momento or iso(ahora()))
        escribir_json(MANUAL, m)
    return {"id": pid, "pasos": estado.efectiva(t, m)["pasos"]}
