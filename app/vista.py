"""Arma el estado que muestra el dashboard: tareas con su condición, cambios desde la última visita,
respuestas pendientes y avance por proyecto."""
from __future__ import annotations

from datetime import date, timedelta

from comun import DATOS, MANUAL, RELATO, RESUMEN, SYNC, TAREAS, ahora, cargar_config, escribir_json, iso, leer_json, parse_iso
from estado import ABIERTOS, efectiva

VISITA = DATOS / "visita.json"
NUEVA_VISITA = timedelta(minutes=30)  # volver después de este rato cuenta como una visita nueva
DIAS_PRONTO = 3


def condicion(t: dict, hoy: date) -> tuple[str, int | None]:
    """(condición, días). Días negativos = atraso."""
    if t["estado"] in ("resuelto", "descartado"):
        return t["estado"], None
    if t["estado"] == "esperando":
        return "esperando", None
    if not t.get("plazo"):
        return "sin_plazo", None
    try:
        dias = (date.fromisoformat(t["plazo"]) - hoy).days
    except ValueError:
        return "sin_plazo", None
    return ("atrasado" if dias < 0 else "hoy" if dias == 0 else "pronto" if dias <= DIAS_PRONTO else "a_tiempo"), dias


def _rotar_visita() -> str | None:
    """Devuelve el inicio de la visita anterior: lo que cambió desde ahí es 'nuevo' para el usuario."""
    v = leer_json(VISITA, {})
    momento = ahora()
    if not v.get("actual") or momento - parse_iso(v["actual"]) > NUEVA_VISITA:
        v = {"anterior": v.get("actual"), "actual": iso(momento)}
    else:
        v["actual"] = iso(momento)
    escribir_json(VISITA, v)
    return v.get("anterior")


def _ultima_actividad(t: dict) -> str:
    return max((r.get("fecha") or "" for r in t.get("origen", []) + t.get("evidencia", [])), default="")


def estado_ui(registrar_visita: bool, publica: bool = False, excluir: frozenset[str] = frozenset()) -> dict:
    """Con `publica`, lo que se cuenta y lista no incluye las tareas marcadas como privadas ni las de `excluir`."""
    cfg = cargar_config()
    manual = leer_json(MANUAL, {})
    sync = leer_json(SYNC, {})
    yo = (sync.get("usuario") or {}).get("nombre", "")
    hoy = date.today()
    anterior = _rotar_visita() if registrar_visita else leer_json(VISITA, {}).get("anterior")

    tareas, privadas = [], []
    for t in leer_json(TAREAS, {}).values():
        e = efectiva(t, manual)
        if t["id"] in excluir:
            continue
        if e["privada"]:
            privadas.append(e["privada"])
            if publica:
                continue
        e["estado_ia"] = t["estado"]
        e["condicion"], e["dias"] = condicion(e, hoy)
        e["fecha_manual"] = manual.get(t["id"], {}).get("fecha")
        e["estado_manual"] = manual.get(t["id"], {}).get("estado")
        e["pospuesta"] = bool(e.get("posponer_hasta") and e["posponer_hasta"] > hoy.isoformat())
        e["ultima_actividad"] = _ultima_actividad(e)
        for r in e.get("referencias", []):
            ub = r.get("ubicacion") or ""
            r["clase"] = ("url" if ub.startswith("http") else
                          "local" if ub and (cfg.carpeta_proyectos / ub).exists() else "texto")
        tareas.append(e)

    abiertas = [t for t in tareas if t["tipo"] == "tarea" and t["estado"] in ABIERTOS and not t["pospuesta"]]
    cambio = lambda t: max(t.get("actualizado") or "", t.get("fecha_manual") or "")
    llegadas = [t["id"] for t in tareas if anterior and (t.get("creado") or "") > anterior]
    salidas = [t["id"] for t in tareas if anterior and t["estado"] in ("resuelto", "descartado") and cambio(t) > anterior]

    def es_yo(nombre: str) -> bool:
        n = (nombre or "").strip().lower()
        return not n or n == "yo" or (yo and n == yo.lower())

    le_debes: dict[str, dict] = {}
    te_deben: dict[str, dict] = {}
    for t in abiertas:
        if t["estado"] == "pendiente" and es_yo(t.get("responsable", "")) and not es_yo(t.get("solicitante", "")):
            d = le_debes.setdefault(t["solicitante"], {"nombre": t["solicitante"], "ids": [], "dias": None})
            d["ids"].append(t["id"])
            if t["dias"] is not None and (d["dias"] is None or t["dias"] < d["dias"]):
                d["dias"] = t["dias"]
        elif t["estado"] == "esperando" and not es_yo(t.get("responsable", "")):
            d = te_deben.setdefault(t["responsable"], {"nombre": t["responsable"], "ids": [], "desde": None})
            d["ids"].append(t["id"])
            desde = t["ultima_actividad"] or t.get("creado")
            if desde and (d["desde"] is None or desde < d["desde"]):
                d["desde"] = desde

    proyectos = []
    for p in cfg.proyectos + ["Sin clasificar"]:
        del_p = [t for t in abiertas if t["proyecto"] == p]
        proyectos.append({
            "nombre": p,
            "abiertos": len(del_p),
            "atrasado": sum(t["condicion"] == "atrasado" for t in del_p),
            "pronto": sum(t["condicion"] in ("hoy", "pronto") for t in del_p),
            "esperando": sum(t["condicion"] == "esperando" for t in del_p),
            "consideraciones": sum(1 for t in tareas if t["proyecto"] == p and t["tipo"] == "consideracion"
                                   and t["estado"] in ABIERTOS),
        })

    return {
        "hoy": hoy.isoformat(),
        "yo": yo,
        "tareas": tareas,
        "llegadas": llegadas,
        "salidas": salidas,
        "visita_anterior": anterior,
        "le_debes": sorted(le_debes.values(), key=lambda d: (d["dias"] is None, d["dias"] or 0)),
        "te_deben": sorted(te_deben.values(), key=lambda d: d["desde"] or ""),
        "proyectos": proyectos,
        "plan": RESUMEN.read_text(encoding="utf-8") if RESUMEN.exists() else "",
        "relato": leer_json(RELATO, None),
        "privadas": len(privadas),
        "privada_desde": max(privadas, default=""),
        "sync": {"fin": sync.get("fin"), "errores": sync.get("errores", {})},
    }
