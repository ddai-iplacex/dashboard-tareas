"""Servidor local del dashboard: sirve la interfaz (web/) y una API JSON solo en 127.0.0.1.

Uso: python servidor.py   (abre el navegador; si ya está corriendo, solo abre el navegador)
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pythoncom

from comun import APP, DATOS, FUENTES, MANUAL, RAIZ, RELATO, TAREAS, ahora, cargar_config, escribir_json, iso, leer_json
from estado import ABIERTOS, ESTADOS, cambiar_paso, efectiva
import acceso
import exportar
import outlook_local
import publicar
import teams_web
import tern
import vista

PUERTO = 8601
ORIGENES = {f"http://127.0.0.1:{PUERTO}", f"http://localhost:{PUERTO}"}
WEB = RAIZ / "web"
LOG = DATOS / "actualizacion.log"
ENTRY_ID = re.compile(r"^[0-9A-F]{20,400}$")
FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_PASO = 300
COOKIE = "pendientes_sesion"
GENERAL = "resumen"  # id de exportación del resumen general, en vez del de una tarea

_proceso: subprocess.Popen | None = None
_bloqueo_manual = threading.Lock()


def _guardar_manual(tid: str, cambios: dict) -> None:
    with _bloqueo_manual:
        m = leer_json(MANUAL, {})
        e = {**m.get(tid, {}), **cambios}
        if cambios.keys() - {"privada"}:  # marcarla privada no es un cambio de la tarea
            e["fecha"] = iso(ahora())
        m[tid] = {k: v for k, v in e.items() if v not in (None, "")}
        escribir_json(MANUAL, m)


def _guardar_paso(tid: str, pid: str | None, orden: dict) -> dict:
    """Cambia el checklist sin tocar la `fecha` del cambio de estado. KeyError si no existe la tarea o el paso."""
    t = leer_json(TAREAS, {})[tid]
    with _bloqueo_manual:
        m = leer_json(MANUAL, {})
        pid = cambiar_paso(t, m.setdefault(tid, {}).setdefault("pasos", {}), pid, orden, iso(ahora()))
        escribir_json(MANUAL, m)
    return {"id": pid, "pasos": efectiva(t, m)["pasos"]}


def _tarea(tid: str) -> dict | None:
    t = leer_json(TAREAS, {}).get(tid)
    return efectiva(t, leer_json(MANUAL, {})) if t else None


def _exportar(tid: str) -> tuple[Path, Path, str] | None:
    """(archivo, carpeta de trabajo, texto) del prompt de una tarea o del resumen general."""
    cfg = cargar_config()
    if tid == GENERAL:
        relato = leer_json(RELATO, None)
        if not relato:
            return None
        manual, hoy = leer_json(MANUAL, {}), ahora().astimezone().date().isoformat()
        abiertas = [t for t in (efectiva(t, manual) for t in leer_json(TAREAS, {}).values())
                    if t["tipo"] == "tarea" and t["estado"] in ABIERTOS and (t.get("posponer_hasta") or "") <= hoy]
        texto = exportar.prompt_general(relato, abiertas, cfg)
        return exportar.guardar(GENERAL, "general", texto), cfg.carpeta_proyectos, texto
    t = _tarea(tid)
    if not t:
        return None
    texto = exportar.prompt(t, leer_json(FUENTES, {}), cfg)
    return exportar.guardar(tid, t["titulo"], texto), exportar.carpeta_trabajo(t, cfg), texto


def _actualizacion() -> dict:
    corriendo = _proceso is not None and _proceso.poll() is None
    lineas = LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-40:] if LOG.exists() else []
    return {"corriendo": corriendo, "lineas": lineas,
            "codigo": None if corriendo or _proceso is None else _proceso.returncode}


def _iniciar_actualizacion() -> dict:
    global _proceso
    if _proceso is not None and _proceso.poll() is None:
        return _actualizacion()
    salida = open(LOG, "w", encoding="utf-8")
    _proceso = subprocess.Popen([sys.executable, str(APP / "actualizar.py")], cwd=APP, stdout=salida,
                                stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                                creationflags=subprocess.CREATE_NO_WINDOW)
    salida.close()  # el hijo conserva su propio descriptor
    return _actualizacion()


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:  # consola limpia
        pass

    def _con_sesion(self) -> bool:
        # Las cookies de localhost se comparten entre puertos: puede haber de otras apps.
        cookies = dict(c.strip().partition("=")[::2] for c in (self.headers.get("Cookie") or "").split(";"))
        return acceso.valida(cookies.get(COOKIE, ""))

    def _json(self, datos, codigo: int = 200, sesion: str | None = None) -> None:
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if sesion:  # sin Max-Age: dura hasta cerrar el navegador
            self.send_header("Set-Cookie", f"{COOKIE}={sesion}; HttpOnly; SameSite=Strict; Path=/")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _error(self, codigo: int, mensaje: str) -> None:
        self._json({"error": mensaje}, codigo)

    def _archivo(self, ruta: Path) -> None:
        try:
            ruta = ruta.resolve()
            ruta.relative_to(WEB.resolve())
            datos = ruta.read_bytes()
        except (ValueError, OSError):
            return self._error(404, "No encontrado")
        tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        if ruta.suffix == ".woff2":
            tipo = "font/woff2"
        self.send_response(200)
        self.send_header("Content-Type", tipo + ("; charset=utf-8" if tipo.startswith("text/") or ruta.suffix == ".js" else ""))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self) -> None:
        ruta, _, consulta = self.path.partition("?")
        if ruta == "/":
            return self._archivo(WEB / ("index.html" if self._con_sesion() else "entrar.html"))
        if ruta.startswith("/web/"):  # solo código de la interfaz: los datos salen por /api/
            return self._archivo(WEB / ruta.removeprefix("/web/"))
        if not self._con_sesion():
            return self._error(401, "Ingresa la contraseña")
        if ruta == "/api/estado":
            datos = vista.estado_ui(registrar_visita="visita=1" in consulta)
            datos["teams_conectado"] = teams_web.sesion_iniciada()
            datos["actualizacion"] = _actualizacion()
            return self._json(datos)
        if ruta == "/api/actualizacion":
            return self._json(_actualizacion())
        if ruta == "/api/publicacion":
            return self._json(publicar.resumen())
        self._error(404, "No encontrado")

    def do_POST(self) -> None:
        # Solo la propia interfaz puede pedir acciones: bloquea peticiones de otros sitios abiertos en el navegador.
        if self.headers.get("Origin") not in ORIGENES:
            return self._error(403, "Origen no permitido")
        largo = int(self.headers.get("Content-Length") or 0)
        try:
            cuerpo = json.loads(self.rfile.read(largo) or b"{}")
        except json.JSONDecodeError:
            return self._error(400, "JSON inválido")
        ruta = self.path

        if ruta == "/api/entrar":
            if not acceso.configurada():
                return self._error(409, "Falta crear la contraseña: ejecuta cambiar_clave.bat")
            sesion = acceso.entrar(str(cuerpo.get("clave", "")))
            return self._json({"ok": True}, sesion=sesion) if sesion else self._error(403, "Contraseña incorrecta")
        if not self._con_sesion():
            return self._error(401, "Ingresa la contraseña")

        if ruta == "/api/actualizar":
            return self._json(_iniciar_actualizacion())

        if m := re.fullmatch(r"/api/tarea/([\w-]+)", ruta):
            tid = m.group(1)
            if not _tarea(tid):
                return self._error(404, "Pendiente no encontrado")
            cambios = {}
            if "estado" in cuerpo:  # null quita el cambio manual y vuelve al estado que propone la IA
                if cuerpo["estado"] is not None and cuerpo["estado"] not in ESTADOS:
                    return self._error(400, "Estado inválido")
                cambios["estado"] = cuerpo["estado"]
            if "nota" in cuerpo:
                cambios["nota"] = str(cuerpo["nota"])[:4000]
            if "posponer_hasta" in cuerpo:
                v = cuerpo["posponer_hasta"]
                if v and not FECHA.match(str(v)):
                    return self._error(400, "Fecha inválida")
                cambios["posponer_hasta"] = v or None
            if "privada" in cuerpo:
                cambios["privada"] = iso(ahora()) if cuerpo["privada"] else None
            _guardar_manual(tid, cambios)
            return self._json({"ok": True})

        if m := re.fullmatch(r"/api/tarea/([\w-]+)/pasos(?:/([\w-]+))?", ruta):
            orden = {k: bool(cuerpo[k]) for k in ("hecho", "quitado", "rechazar") if k in cuerpo}
            if "texto" in cuerpo or m.group(2) is None:
                orden["texto"] = " ".join(str(cuerpo.get("texto") or "").split())[:MAX_PASO]
                if not orden["texto"]:
                    return self._error(400, "Escribe el paso")
            try:
                return self._json(_guardar_paso(m.group(1), m.group(2), orden))
            except KeyError:
                return self._error(404, "Paso no encontrado")

        if ruta == "/api/publicacion":
            clave = cuerpo.get("clave")
            accion = {"publicar": lambda: publicar.publicar(None if clave is None else str(clave)),
                      "retirar": publicar.retirar}.get(cuerpo.get("accion"))
            if not accion:
                return self._error(400, "Acción inválida")
            try:
                accion()
            except publicar.ErrorPublicar as e:
                return self._error(409, str(e))
            return self._json(publicar.resumen())

        if m := re.fullmatch(r"/api/exportar/([\w-]+)", ruta):
            exp = _exportar(m.group(1))
            if not exp:
                return self._error(404, "No hay nada que exportar")
            archivo, carpeta, texto = exp
            cfg = cargar_config()
            if sesion := cuerpo.get("sesion"):
                try:
                    return self._json({"enviado": exportar.entregar(str(sesion), archivo, carpeta, cfg)})
                except tern.ErrorTern as e:
                    return self._error(409, str(e))
            return self._json({"ruta": str(archivo), "prompt": texto, "comando": exportar.comando(archivo, carpeta, cfg),
                               "sesiones": tern.sesiones()})

        if ruta == "/api/abrir":
            tipo, valor = cuerpo.get("tipo"), str(cuerpo.get("valor", ""))
            if tipo == "outlook":
                if not ENTRY_ID.match(valor):
                    return self._error(400, "Identificador inválido")
                try:
                    outlook_local.abrir(valor)
                except (pythoncom.com_error, outlook_local.ErrorOutlook) as e:
                    return self._error(409, f"No se pudo abrir en Outlook: el correo pudo moverse o borrarse ({e}).")
                return self._json({"ok": True})
            if tipo == "carpeta":
                cfg = cargar_config()
                destino = (cfg.carpeta_proyectos / valor).resolve()
                try:
                    destino.relative_to(cfg.carpeta_proyectos.resolve())
                except ValueError:
                    return self._error(400, "Ruta fuera de la carpeta de proyectos")
                if not destino.exists():
                    return self._error(404, "La carpeta o archivo ya no existe")
                os.startfile(destino)
                return self._json({"ok": True})
            if tipo == "archivo_md":
                destino = Path(valor).resolve()
                try:
                    destino.relative_to(exportar.EXPORTES.resolve())
                except ValueError:
                    return self._error(400, "Ruta no permitida")
                os.startfile(destino)
                return self._json({"ok": True})
            if tipo == "reconectar_teams":
                os.startfile(RAIZ / "iniciar_sesion_teams.bat")
                return self._json({"ok": True})
            return self._error(400, "Tipo inválido")

        self._error(404, "No encontrado")


def main() -> None:
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    except OSError:  # ya está corriendo: solo abrir la interfaz
        webbrowser.open(f"http://localhost:{PUERTO}/")
        return
    url = f"http://localhost:{PUERTO}/"
    print(f"Dashboard en {url}  (cierra esta ventana para detenerlo)", flush=True)
    if "--sin-navegador" not in sys.argv:
        webbrowser.open(url)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
