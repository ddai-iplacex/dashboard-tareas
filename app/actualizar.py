"""Actualización: lee Outlook y Teams del equipo, detecta pendientes con IA y regenera el plan diario.

Uso:  python actualizar.py                actualización incremental
      python actualizar.py --login-teams  iniciar sesión en Teams web (una vez)
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import date, datetime, timedelta
from typing import Callable

import pythoncom
from playwright.sync_api import Error as ErrorPlaywright

from comun import (BLOQUEO, FUENTES, MANUAL, RELATO, RESUMEN, SYNC, TAREAS, Config, ahora, cargar_config,
                   escribir_json, iso, leer_json, parse_iso)
from estado import ABIERTOS, efectiva, fusionar
from ia import ErrorIA, extraer, proponer_pasos, relatar, resumir
import outlook_local
import publicar
import teams_web
from vista import condicion

FUENTES_INCREMENTALES = ("Correo recibido", "Correo enviado", "Teams")

MAX_MSGS_BLOQUE = 80   # un chat largo se divide en bloques consecutivos del mismo hilo
CONTEXTO = 5           # mensajes ya procesados que se incluyen antes de los nuevos
MAX_SIN_PASOS = 20     # tareas sin checklist que se completan por actualización
DIAS_REALIZADO = 14    # lo cerrado en este plazo entra en el relato


def log(msg: str) -> None:
    print(msg, flush=True)


def _carpetas(cfg: Config) -> list[str]:
    """Subcarpetas (2 niveles) de cada proyecto, para que la IA sugiera ubicaciones reales."""
    out = []
    for p in cfg.proyectos:
        base = cfg.carpeta_proyectos / p
        if not base.is_dir():
            continue
        out.append(p)
        for d1 in sorted(x for x in base.iterdir() if x.is_dir()):
            out.append(f"{p}\\{d1.name}")
            out += [f"{p}\\{d1.name}\\{d2.name}" for d2 in sorted(x for x in d1.iterdir() if x.is_dir())]
    return out[:400]


def _compacta(t: dict) -> dict:
    return {k: t[k] for k in ("id", "tipo", "titulo", "estado", "prioridad", "plazo", "proyecto", "responsable")
            if t.get(k)}


def _pasos_ia(t: dict) -> list[dict]:
    return [{"id": p["id"], "texto": p["texto"], "hecho": bool(p["hecho"])} for p in t["pasos"]]


def _hora_local(s: str | None) -> str | None:
    return parse_iso(s).astimezone().isoformat(timespec="minutes") if s else None


def _mensaje(it: dict) -> dict:
    claves = ("tipo", "de", "para", "asunto", "texto", "adjuntos", "marcado", "importancia")
    return {"item_id": it["id"], "fecha": _hora_local(it.get("fecha")), **{k: it[k] for k in claves if k in it}}


def _lotes(cfg: Config, fuentes: dict, hilos: set[str]) -> list[list[dict]]:
    por_hilo: dict[str, list[dict]] = {}
    for it in fuentes.values():
        if it["hilo"] in hilos:
            por_hilo.setdefault(it["hilo"], []).append(it)
    bloques = []
    for h, items in sorted(por_hilo.items(), key=lambda kv: max(i.get("fecha") or "" for i in kv[1])):
        items.sort(key=lambda i: i.get("fecha") or "")
        primero = next(k for k, i in enumerate(items) if not i.get("procesado"))
        items = items[max(0, primero - CONTEXTO):]
        bloques += [{"hilo": h, "titulo": items[-1].get("hilo_titulo", ""),
                     "mensajes": [_mensaje(i) for i in items[k:k + MAX_MSGS_BLOQUE]]}
                    for k in range(0, len(items), MAX_MSGS_BLOQUE)]
    lotes, actual, tam = [], [], 0
    for bloque in bloques:
        n = len(str(bloque))
        if actual and tam + n > cfg.max_caracteres_lote:
            lotes.append(actual)
            actual, tam = [], 0
        actual.append(bloque)
        tam += n
    if actual:
        lotes.append(actual)
    return lotes


def _datos_relato(vigentes: list[dict], manual: dict, hoy: str) -> dict:
    """Tareas agrupadas en los tres actos del relato, con las cifras ya calculadas: la IA narra, no cuenta."""
    dia = date.fromisoformat(hoy)
    corte = (dia - timedelta(days=DIAS_REALIZADO)).isoformat()
    actos: dict[str, list[dict]] = {"realizado": [], "por_realizar": [], "pendiente": []}
    for t in vigentes:
        if t["tipo"] != "tarea" or t["estado"] == "descartado" or t["privada"] or (t.get("posponer_hasta") or "") > hoy:
            continue
        # Sin solicitante ni responsable: el relato no nombra personas.
        d = {"folio": f"P-{t['folio']:03d}", **{k: t[k] for k in ("titulo", "descripcion", "proyecto", "prioridad", "plazo")
                                               if t.get(k)}}
        if t["estado"] == "resuelto":
            cierre = (manual.get(t["id"], {}).get("fecha") if manual.get(t["id"], {}).get("estado") else None) \
                or max((r.get("fecha") or "" for r in t["evidencia"]), default="") or t["actualizado"]
            if cierre[:10] >= corte:
                actos["realizado"].append({**d, "cerrada": cierre[:10], "como": t.get("resolucion") or "La cerraste tú."})
            continue
        d |= {"pasos_hechos": [p["texto"] for p in t["pasos"] if p["hecho"]],
              "pasos_pendientes": [p["texto"] for p in t["pasos"] if not p["hecho"]]}
        cond, dias = condicion(t, dia)
        if cond == "esperando":
            desde = max((r.get("fecha") or "" for r in t["origen"]), default="") or t["creado"]
            actos["pendiente"].append({**d, "esperando_desde": desde[:10]})
        elif cond == "atrasado":
            actos["pendiente"].append({**d, "dias_atraso": -dias})
        else:
            actos["por_realizar"].append(d)
    actos["por_realizar"].sort(key=lambda d: d.get("plazo") or "9")
    abiertas = actos["por_realizar"] + actos["pendiente"]
    pronto = (dia + timedelta(days=7)).isoformat()
    return {"hoy": hoy, "cifras": {
        f"cerradas_ultimos_{DIAS_REALIZADO}_dias": len(actos["realizado"]),
        "por_realizar": len(actos["por_realizar"]),
        "por_realizar_que_vencen_en_7_dias": sum((d.get("plazo") or "9") <= pronto for d in actos["por_realizar"]),
        "por_realizar_sin_plazo": sum("plazo" not in d for d in actos["por_realizar"]),
        "atrasadas": sum("dias_atraso" in d for d in actos["pendiente"]),
        "esperando_a_otros": sum("esperando_desde" in d for d in actos["pendiente"]),
        "pasos_hechos_en_abiertas": sum(len(d["pasos_hechos"]) for d in abiertas),
        "pasos_pendientes_en_abiertas": sum(len(d["pasos_pendientes"]) for d in abiertas),
    }, **actos}


def _textos_al_dia() -> bool:
    """El plan y el relato son de hoy y posteriores al último cambio del usuario."""
    if not (RESUMEN.exists() and RELATO.exists()):
        return False
    escrito = RELATO.stat().st_mtime
    return date.fromtimestamp(escrito) == date.today() and (not MANUAL.exists() or MANUAL.stat().st_mtime <= escrito)


def redactar(cfg: Config, tareas: dict, fuentes: dict, hoy: str) -> dict[str, str]:
    """Rehace el plan del día y el relato. Si uno falla, se conserva el anterior."""
    errores: dict[str, str] = {}
    manual = leer_json(MANUAL, {})  # se relee: el usuario pudo marcar pasos durante la actualización
    vigentes = [efectiva(t, manual) for t in tareas.values()]
    limite = (ahora() + timedelta(days=cfg.dias_calendario_futuro)).isoformat()
    log("IA: preparando el plan del día…")
    try:
        RESUMEN.write_text(resumir(cfg, {
            "hoy": hoy,
            "tareas": [{**_compacta(t), "descripcion": t.get("descripcion", ""),
                        "pasos_pendientes": [p["texto"] for p in t["pasos"] if not p["hecho"]],
                        "pasos_hechos": sum(bool(p["hecho"]) for p in t["pasos"])}
                       for t in vigentes if t["tipo"] == "tarea" and t["estado"] in ABIERTOS and not t["privada"]
                       and (t.get("posponer_hasta") or "") <= hoy],
            "eventos": [{"fecha": _hora_local(it.get("fecha")), "titulo": it.get("asunto"),
                         "texto": it.get("texto", "")[:300]}
                        for it in fuentes.values()
                        if it["tipo"] == "evento" and hoy <= (it.get("fecha") or "") <= limite],
        }), encoding="utf-8")
    except ErrorIA as e:
        errores["IA plan"] = str(e)
        log(f"  ✗ {e}")
    log("IA: escribiendo el resumen…")
    try:
        escribir_json(RELATO, {"fecha": iso(ahora()), **relatar(cfg, _datos_relato(vigentes, manual, hoy))})
    except ErrorIA as e:
        errores["IA resumen"] = str(e)
        log(f"  ✗ {e}")
    return errores


def procesar(cfg: Config, yo: dict, log=log) -> dict[str, str]:
    """Envía a la IA los hilos con mensajes no procesados, fusiona el resultado y rehace el resumen."""
    errores: dict[str, str] = {}
    fuentes = leer_json(FUENTES, {})
    tareas = leer_json(TAREAS, {})
    manual = leer_json(MANUAL, {})
    hilos = {it["hilo"] for it in fuentes.values() if not it.get("procesado")}
    lotes = _lotes(cfg, fuentes, hilos)
    carpetas = _carpetas(cfg)
    hoy = ahora().astimezone().date().isoformat()
    log(f"{len(hilos)} conversaciones con novedades → {len(lotes)} lote(s) para la IA")
    cambios = 0
    for i, lote in enumerate(lotes, 1):
        hilos_lote = {b["hilo"] for b in lote}
        vigentes = [efectiva(t, manual) for t in tareas.values()]
        datos = {
            "hoy": hoy, "yo": yo, "proyectos": cfg.proyectos, "carpetas": carpetas,
            "tareas_abiertas": [{**_compacta(t), "pasos": _pasos_ia(t)} for t in vigentes if t["estado"] in ABIERTOS],
            "tareas_relacionadas": [{**{k: v for k, v in t.items() if k not in ("creado", "actualizado", "revisar")},
                                     "pasos": _pasos_ia(t)}
                                    for t in vigentes if hilos_lote & set(t.get("hilos", []))],
            "hilos": lote,
        }
        log(f"IA: lote {i}/{len(lotes)} ({len(lote)} conversaciones)…")
        t0 = time.monotonic()
        try:
            propuestas = extraer(cfg, datos)
        except ErrorIA as e:
            errores[f"IA lote {i}"] = str(e)
            log(f"  ✗ {e}")
            continue
        tocadas = fusionar(tareas, propuestas, fuentes, cfg.proyectos, iso(ahora()))
        for b in lote:
            for m in b["mensajes"]:
                fuentes[m["item_id"]]["procesado"] = True
        escribir_json(TAREAS, tareas)  # se guarda tras cada lote: un fallo posterior no pierde lo hecho
        escribir_json(FUENTES, fuentes)
        cambios += len(tocadas)
        log(f"  ✓ {len(tocadas)} pendientes nuevos/actualizados ({time.monotonic() - t0:.0f}s)")

    vigentes = (efectiva(t, manual) for t in tareas.values())
    sin_pasos = [t for t in vigentes if t["tipo"] == "tarea" and t["estado"] == "pendiente" and not t["pasos"]
                 and not manual.get(t["id"], {}).get("pasos")][:MAX_SIN_PASOS]  # si los quitó el usuario, no se reponen
    if sin_pasos:
        log(f"IA: proponiendo pasos para {len(sin_pasos)} tarea(s)…")
        datos = {"hoy": hoy, "carpetas": carpetas, "tareas": [
            {**_compacta(t), "descripcion": t.get("descripcion", ""),
             "mensajes": [_mensaje(fuentes[r["item_id"]]) for r in t["origen"][-CONTEXTO:] if r["item_id"] in fuentes]}
            for t in sin_pasos]}
        try:
            cambios += len(fusionar(tareas, proponer_pasos(cfg, datos), fuentes, cfg.proyectos, iso(ahora())))
            escribir_json(TAREAS, tareas)
        except ErrorIA as e:
            errores["IA pasos"] = str(e)
            log(f"  ✗ {e}")

    if cambios or not _textos_al_dia():
        errores |= redactar(cfg, tareas, fuentes, hoy)
    return errores


def recolectar(cfg: Config, desde: Callable[[str], datetime], hoy: datetime
               ) -> tuple[dict, list[dict], dict[str, str]]:
    """Devuelve (usuario, items, errores_por_fuente). Una fuente que falla no detiene las demás."""
    errores: dict[str, str] = {}
    try:
        yo = outlook_local.usuario()
    except (outlook_local.ErrorOutlook, pythoncom.com_error) as e:
        yo, errores["Outlook"] = {"nombre": "", "correo": ""}, str(e)
    fuentes: dict[str, Callable[[], list[dict]]] = {
        "Correo recibido": lambda: outlook_local.correos(cfg, False, desde("Correo recibido")),
        "Correo enviado": lambda: outlook_local.correos(cfg, True, desde("Correo enviado")),
    }
    if cfg.incluir_calendario:  # ventana fija: los eventos futuros cambian
        fuentes["Calendario"] = lambda: outlook_local.calendario(
            hoy - timedelta(days=7), hoy + timedelta(days=cfg.dias_calendario_futuro))
    if teams_web.sesion_iniciada():
        fuentes["Teams"] = lambda: teams_web.mensajes(cfg, desde("Teams"), yo)
    else:
        errores["Teams"] = "Falta iniciar sesión: ejecuta iniciar_sesion_teams.bat."
    items: list[dict] = []
    for nombre, fn in fuentes.items():
        if "Outlook" in errores and nombre != "Teams":
            errores[nombre] = "Outlook no disponible."
            continue
        log(f"Leyendo {nombre}…")
        try:
            nuevos = fn()
        except (outlook_local.ErrorOutlook, teams_web.ErrorTeams, pythoncom.com_error, ErrorPlaywright) as e:
            errores[nombre] = str(e)
            log(f"  ✗ {nombre}: {e}")
            continue
        log(f"  ✓ {len(nuevos)} mensajes")
        items += nuevos
    return yo, items, errores


def actualizar(cfg: Config) -> None:
    inicio = ahora()
    sync = leer_json(SYNC, {})
    ultimas = sync.get("ultima", {})
    inicial = inicio - timedelta(days=cfg.dias_historial)
    desde = lambda f: parse_iso(ultimas[f]) - timedelta(hours=1) if f in ultimas else inicial

    yo, items, errores = recolectar(cfg, desde, inicio)

    fuentes = leer_json(FUENTES, {})
    nuevos = 0
    for it in items:
        previo = fuentes.get(it["id"])
        if not previo or previo["hash"] != it["hash"]:
            fuentes[it["id"]] = {**it, "procesado": False}
            nuevos += 1
    corte = iso(inicio - timedelta(days=cfg.dias_retencion))
    fuentes = {k: v for k, v in fuentes.items() if (v.get("fecha") or "9") >= corte}
    escribir_json(FUENTES, fuentes)
    log(f"{nuevos} mensajes nuevos o modificados")

    errores |= procesar(cfg, yo)
    for f in FUENTES_INCREMENTALES:
        if f not in errores:
            ultimas[f] = iso(inicio)  # una fuente con error se reintenta desde su última marca
    sync = {"ultima": ultimas, "fin": iso(ahora()), "usuario": yo, "errores": errores}
    escribir_json(SYNC, sync)
    if publicar.activa():
        log("Publicando la página web…")
        try:
            publicar.publicar()
            log("  ✓ página actualizada")
        except publicar.ErrorPublicar as e:
            errores["Página web"] = str(e)
            log(f"  ✗ {e}")
            escribir_json(SYNC, sync)
    log("Listo." if not errores else f"Terminado con {len(errores)} error(es).")


def _bloquear() -> bool:
    try:
        fd = os.open(BLOQUEO, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        if time.time() - BLOQUEO.stat().st_mtime < 3 * 3600:
            return False
        BLOQUEO.unlink()  # bloqueo huérfano de una ejecución interrumpida
        return _bloquear()
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--login-teams", action="store_true", help="iniciar sesión en Teams web (una vez)")
    args = ap.parse_args()
    if args.login_teams:
        return teams_web.iniciar_sesion()
    cfg = cargar_config()
    if not _bloquear():
        log("Ya hay una actualización en curso.")
        return 3
    try:
        actualizar(cfg)
    finally:
        BLOQUEO.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
