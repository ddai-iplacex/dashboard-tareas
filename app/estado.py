"""Modelo de pendientes: fusión de lo que propone la IA con lo existente y con los cambios manuales."""
from __future__ import annotations

import hashlib
import uuid

ESTADOS = ("pendiente", "esperando", "resuelto", "descartado")
ABIERTOS = ("pendiente", "esperando")
PRIORIDADES = ("alta", "media", "baja")
CAMPOS_IA = ("tipo", "titulo", "descripcion", "estado", "prioridad", "plazo", "proyecto",
             "solicitante", "responsable", "referencias", "resolucion")
PASO_PROPIO = "m-"  # prefijo de los pasos que agrega el usuario; los de la IA usan "p-"


def _referencia(item_id: str, descripcion: str, fuentes: dict) -> dict | None:
    it = fuentes.get(item_id)
    if not it:
        return None  # la IA citó un mensaje inexistente: se descarta, nunca se muestra un enlace inventado
    return {
        "item_id": item_id, "tipo": it["tipo"], "fecha": it.get("fecha"), "de": it.get("de", ""),
        "titulo": it.get("hilo_titulo", ""), "enlace": it.get("enlace"), "descripcion": descripcion,
    }


def _norm(texto: str) -> str:
    return " ".join(texto.lower().split())


def _id_paso(texto: str) -> str:
    return "p-" + hashlib.sha1(_norm(texto).encode()).hexdigest()[:8]


def _fusionar_pasos(t: dict, propuestos: list, fuentes: dict) -> None:
    """Reemplaza los pasos de la IA conservando sus ids, y anota qué mensaje sugiere que un paso ya se hizo."""
    previos = {p["id"] for p in t["pasos"]}
    pasos: dict[str, dict] = {}
    for x in propuestos:
        x = x if isinstance(x, dict) else {"texto": x}
        texto = str(x.get("texto") or "").strip()
        if not texto:
            continue
        pid = str(x.get("id") or "")
        if not pid.startswith(PASO_PROPIO):  # los pasos del usuario viven en manual.json
            pid = pid if pid in previos else _id_paso(texto)
            pasos.setdefault(pid, {"id": pid, "texto": texto})
        h = x.get("hecho_segun")
        if isinstance(h, dict) and (r := _referencia(str(h.get("item_id", "")), h.get("descripcion", ""), fuentes)):
            t["sugerencias"][pid] = r
    if pasos:  # al resolver, la IA puede omitirlos: el checklist no se pierde
        t["pasos"] = list(pasos.values())


def _unir(previas: list[dict], nuevas: list[dict]) -> list[dict]:
    por_id = {r["item_id"]: r for r in previas}
    for r in nuevas:
        por_id[r["item_id"]] = r
    return sorted(por_id.values(), key=lambda r: r.get("fecha") or "")


def fusionar(tareas: dict, propuestas: list[dict], fuentes: dict, proyectos: list[str], momento: str) -> list[str]:
    """Aplica las propuestas de la IA sobre `tareas` (in situ). Devuelve los ids tocados."""
    tocadas = []
    for p in propuestas:
        refs = lambda clave: [r for x in p.get(clave) or [] if isinstance(x, dict)
                              and (r := _referencia(str(x.get("item_id", "")), x.get("descripcion", ""), fuentes))]
        origen, evidencia = refs("origen"), refs("evidencia")
        tid = p.get("id")
        if tid not in tareas:
            tid = "t-" + uuid.uuid4().hex[:8]
            tareas[tid] = {"id": tid, "creado": momento, "origen": [], "evidencia": [], "hilos": [],
                           "pasos": [], "sugerencias": {}}
        t = tareas[tid]
        for campo in CAMPOS_IA:
            if campo in p:
                t[campo] = p[campo]
        t["tipo"] = t.get("tipo") if t.get("tipo") in ("tarea", "consideracion") else "tarea"
        t["estado"] = t.get("estado") if t.get("estado") in ESTADOS else "pendiente"
        t["prioridad"] = t.get("prioridad") if t.get("prioridad") in PRIORIDADES else "media"
        t["proyecto"] = t.get("proyecto") if t.get("proyecto") in proyectos else "Sin clasificar"
        _fusionar_pasos(t, p.get("pasos") or [], fuentes)
        t["referencias"] = [r for r in t.get("referencias") or [] if isinstance(r, dict) and r.get("nombre")]
        t["origen"] = _unir(t["origen"], origen)
        t["evidencia"] = _unir(t["evidencia"], evidencia)
        t["hilos"] = sorted(set(t["hilos"]) | {h for h in p.get("hilos") or [] if isinstance(h, str)}
                            | {fuentes[r["item_id"]]["hilo"] for r in origen + evidencia})
        t["actualizado"] = momento
        tocadas.append(tid)
    asignar_folios(tareas)
    return tocadas


def asignar_folios(tareas: dict) -> None:
    """Folio corto y estable (P-014) para citar un pendiente; nunca se reutiliza."""
    siguiente = max((t.get("folio", 0) for t in tareas.values()), default=0) + 1
    for t in sorted((t for t in tareas.values() if "folio" not in t), key=lambda t: t.get("creado", "")):
        t["folio"] = siguiente
        siguiente += 1


def pasos_efectivos(t: dict, cambios: dict) -> list[dict]:
    """Checklist que ve el usuario: pasos de la IA con sus marcas, ediciones y agregados encima.
    `cambios`: {id: {texto, hecho?, editado?, quitado?, rechazado?}}, la parte `pasos` de manual.json."""
    tocados = {_norm(c["texto"]) for c in cambios.values()}
    # Un paso que la IA vuelve a proponer con otro id no duplica ni revive uno que el usuario ya tocó.
    textos = {p["id"]: p["texto"] for p in t["pasos"] if p["id"] in cambios or _norm(p["texto"]) not in tocados}
    for pid, c in cambios.items():  # lo que el usuario marcó, editó o agregó sigue aunque la IA lo omita
        if pid.startswith(PASO_PROPIO) or c.get("hecho") or c.get("editado"):
            textos.setdefault(pid, c["texto"])
    pasos = []
    for pid, texto in textos.items():
        c = cambios.get(pid, {})
        if c.get("quitado"):
            continue
        s = t["sugerencias"].get(pid)
        pasos.append({"id": pid, "texto": c["texto"] if c.get("editado") else texto, "hecho": c.get("hecho"),
                      "propio": pid.startswith(PASO_PROPIO),
                      "sugerido": s if s and s["item_id"] != c.get("rechazado") else None})
    return pasos


def cambiar_paso(t: dict, cambios: dict, pid: str | None, orden: dict, momento: str) -> str:
    """Aplica una orden del usuario a un paso (in situ sobre `cambios`) y devuelve su id. Crea el paso si no hay `pid`,
    o si es uno propio que aún no existe (lo creó la página publicada).
    Órdenes: texto (str), hecho, quitado y rechazar (bool; rechazar = "no, falta" ante una sugerencia).
    KeyError si el paso no existe."""
    if pid is None or pid.startswith(PASO_PROPIO) and pid not in cambios:
        pid = pid or PASO_PROPIO + uuid.uuid4().hex[:8]
        cambios[pid] = {"texto": orden["texto"]}
        return pid
    if pid not in cambios:
        cambios[pid] = {"texto": {p["id"]: p["texto"] for p in t["pasos"]}[pid]}
    c = cambios[pid]
    if "texto" in orden:
        c |= {"texto": orden["texto"], "editado": True}
    for clave, valor in (("hecho", momento), ("quitado", True)):
        if clave in orden:
            c.pop(clave, None)
            if orden[clave]:
                c[clave] = valor
    if "rechazar" in orden:
        c.pop("rechazado", None)
        if orden["rechazar"] and pid in t["sugerencias"]:
            c["rechazado"] = t["sugerencias"][pid]["item_id"]
    return pid


def efectiva(t: dict, manual: dict) -> dict:
    """Tarea con los cambios manuales aplicados. `revisar`: la IA cambió algo después del cambio manual."""
    m = manual.get(t["id"], {})
    e = {k: v for k, v in t.items() if k != "sugerencias"}
    e["pasos"] = pasos_efectivos(t, m.get("pasos", {}))
    if m.get("estado"):
        e["estado"] = m["estado"]
        e["revisar"] = t["estado"] != m["estado"] and t.get("actualizado", "") > m.get("fecha", "")
    e["nota_usuario"] = m.get("nota", "")
    e["posponer_hasta"] = m.get("posponer_hasta")
    e["privada"] = m.get("privada")  # fecha en que se marcó: no va a la página publicada ni al resumen
    return e
