"""Publica el dashboard en GitHub Pages: la misma interfaz, en solo lectura y con los datos cifrados.

La página es pública, así que lo que protege los datos es el cifrado (AES-256-GCM con clave derivada por PBKDF2), no la
pantalla de contraseña. Por eso la contraseña la genera el programa: una corta o adivinable se rompe sin conexión.
Sale todo el contenido del dashboard, salvo lo marcado como privado. Solo se ocultan los datos personales: nombres de
remitentes, destinatarios y responsables, los que una revisión con IA encuentra en los textos, contactos y RUT.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import win32crypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

import vista
from comun import DATOS, FUENTES, RAIZ, RESUMEN, SYNC, TAREAS, ahora, cargar_config, escribir_json, iso, leer_json
from ia import ErrorIA, nombres as nombres_en

ESTADO = DATOS / "publicacion.json"  # existe solo si la publicación está activa
NOMBRES = DATOS / "nombres.json"     # nombres que encontró la IA y textos ya revisados (por hash)
WEB = RAIZ / "web"
RAMA = "gh-pages"
ITERACIONES = 600_000
ALFABETO = "abcdefghjkmnpqrstuvwxyz23456789"  # sin caracteres que se confundan al dictarla


class ErrorPublicar(RuntimeError):
    pass


# ---------------------------------------------------------------- datos personales

INSTITUCIONAL = re.compile(
    r"(?i)direcci|direct|coordina|vicerrec|rector|\bequipo|\b[aá]reas?\b|\bunidad|escuela|registro|soporte|\bcomit|secretar|"
    r"\bmesa\b|sistema|iplacex|enovus|corpa|gerencia|jefat|admisi|finanz|calidad|acad[eé]m|docen|power|microsoft|\bteams\b|"
    r"\bsedes?\b|\bcanal\b|\bgrupo|analista|encargad|instituc|planific|desarrollo|informaci|biblioteca|asuntos|recursos|"
    r"\bpersonas\b|estudiant|notific")
SEPARADOR = re.compile(r"\s*[(|/,;)]\s*|\s+[-–]\s+")  # «Nombre (Dirección X)», «Nombre | Área»
PALABRA = r"(?:[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+|[A-ZÁÉÍÓÚÜÑ]{3,})"
SECUENCIA = re.compile(rf"(?<![A-Za-zÁ-ú]){PALABRA}(?:[ _-](?:(?:de|del|la|las|los) )*{PALABRA})*(?![a-záéíóúüñ])")
URL = re.compile(r"https?://[^\s<>\"')\]\\]+")
CONTACTO = [(re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+"), "[correo]"),
            (re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b"), "[RUT]"),
            (re.compile(r"(?<!\d)(?:\+?56[ -]?)?9[ -]?\d{4}[ -]?\d{4}(?!\d)"), "[teléfono]")]


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


class Anonimizador:
    """Cambia los nombres de personas conocidas (remitentes, destinatarios, solicitantes y responsables) por
    «Persona N», también cuando aparecen solo con nombre de pila o apellido."""

    def __init__(self, nombres: set[str], yo: str, hallados: set[str] = frozenset()):
        """`hallados`: nombres que la IA encontró en los textos; se buscan tal cual, también en minúscula en una ruta."""
        self.yo = _norm(yo)
        nombres = nombres | hallados
        mios = set(self.yo.split())
        literales = sorted((h for h in hallados if len(h) >= 3 and not set(self._palabras(h)) <= mios), key=len, reverse=True)
        self.literal = re.compile(rf"(?<![^\W\d_])(?:{'|'.join(map(re.escape, literales))})(?![^\W\d_])") if literales else None
        self.etiquetas: dict[str, str] = {}
        self.duenos: dict[str, set[str]] = {}
        partes = {p for n in nombres for p in self.personas(n) if _norm(p) != self.yo}
        for p in sorted(partes, key=lambda p: (-len(p.split()), p)):  # primero los completos: «Ana» puede ser «Ana Soto»
            duenos = [self.duenos.get(x, set()) for x in self._palabras(p)]
            if not duenos or not set.intersection(*duenos):
                self._registrar(p)
        for p in _norm(yo).split():  # mi nombre no identifica a otra persona
            if len(p) >= 3:
                self.duenos.setdefault(p, set()).add("Yo")

    @staticmethod
    def personas(n: str) -> list[str]:
        """Partes de «Nombre (Dirección X)» que nombran a una persona y no a un área."""
        return [p for p in SEPARADOR.split(n) if p and ("@" in p or not INSTITUCIONAL.search(p) and not re.search(r"\d", p))]

    @staticmethod
    def _palabras(n: str) -> list[str]:
        return [p for p in re.findall(r"[a-z]{3,}", _norm(n.split("@")[0])) if p not in ("del", "las", "los")]

    def _registrar(self, n: str) -> str:
        e = self.etiquetas.setdefault(_norm(n), f"Persona {len(self.etiquetas) + 1}")
        for p in self._palabras(n):
            self.duenos.setdefault(p, set()).add(e)
        return e

    def quien(self, n: str | None) -> str:
        """Solicitante o responsable: «yo», un área tal cual, «Persona N» o «Persona N (área)»."""
        n = (n or "").strip()
        if not n:
            return ""
        if _norm(n) in ("yo", self.yo):
            return "yo"
        personas = self.personas(n)
        areas = [self.texto(p) for p in SEPARADOR.split(n) if p and p not in personas]
        if not personas:
            return self.texto(n)
        return self._registrar(personas[0]) + (f" ({', '.join(areas)})" if areas else "")

    def _etiqueta(self, palabras: list[str]) -> str:
        """«Persona N» si las palabras apuntan a una sola persona conocida."""
        duenos = [self.duenos.get(p, set()) for p in palabras]
        comunes = set.intersection(*duenos) if duenos else set()
        return next(iter(comunes)) if len(comunes) == 1 else "una persona"

    def _secuencia(self, m: re.Match) -> str:
        partes = re.split(rf"({PALABRA})", m.group())
        salida, racha = [], []  # racha: palabras seguidas que son nombres conocidos

        def cerrar() -> None:
            if racha:
                salida.append(self._etiqueta([_norm(p) for p in racha]))
                racha.clear()

        separador = ""
        for i, p in enumerate(partes):
            if i % 2 == 0:
                separador = p
            elif _norm(p) in self.duenos:
                if not racha:
                    salida.append(separador)
                racha.append(p)
            else:
                cerrar()
                salida += [separador, p]
        cerrar()
        return "".join(salida)

    def enlace_seguro(self, url: str) -> bool:
        """Un enlace se conserva si no identifica a nadie: ni carpetas personales, ni chats, ni nombres en la ruta."""
        n = _norm(url)
        return not re.search(r"/personal/|teams\.|@|%40|orgid|\?", n) and not any(
            p in self.duenos for p in re.findall(r"[a-z]{4,}", n))

    def texto(self, s: str | None) -> str:
        s = URL.sub(lambda m: m.group() if self.enlace_seguro(m.group()) else "[enlace]", s or "")
        for patron, marca in CONTACTO:
            s = patron.sub(marca, s)
        s = SECUENCIA.sub(self._secuencia, s)
        return self.literal.sub(lambda m: self._etiqueta(self._palabras(m.group())), s) if self.literal else s

    def restos(self, s: str) -> int:
        """Nombres completos, contactos o RUT que siguen a la vista. Debe ser 0 para publicar."""
        n = _norm(s)
        return (sum(e in n for e in self.etiquetas if len(e.split()) >= 2) + sum(len(p.findall(s)) for p, _ in CONTACTO)
                + sum(not self.enlace_seguro(u) for u in URL.findall(s))
                + (len(self.literal.findall(s)) if self.literal else 0))


def _nombres(fuentes: dict, tareas: dict) -> set[str]:
    n = {x for i in fuentes.values() for x in (i.get("de"), *(i.get("para") or []))}
    n |= {t.get(k) for t in tareas.values() for k in ("solicitante", "responsable")}
    return {x.strip() for x in n if x and x.strip().lower() != "yo"}


# ---------------------------------------------------------------- contenido

COPIADOS = ("id", "folio", "tipo", "estado", "prioridad", "plazo", "proyecto", "condicion", "dias", "pospuesta",
            "posponer_hasta", "creado", "actualizado", "fecha_manual", "estado_manual", "estado_ia", "revisar",
            "ultima_actividad")


def _textos(t: dict) -> str:
    return "\n".join(x for x in (
        t["titulo"], t.get("descripcion"), t.get("resolucion"), t.get("nota_usuario"), *(p["texto"] for p in t["pasos"]),
        *(x for r in t["origen"] + t["evidencia"] for x in (r.get("titulo"), r.get("descripcion"))),
        *(x for r in t.get("referencias", []) for x in (r["nombre"], r.get("ubicacion")))) if x)


def _revisar_textos(tareas: list[dict], relato: dict | None, plan: str) -> None:
    """La IA busca nombres en los textos que aún no ha revisado. Sin revisión no se publica."""
    e = leer_json(NOMBRES, {"nombres": [], "revisados": []})
    textos = [_textos(t) for t in tareas] + (["\n".join(v for k, v in relato.items() if k != "fecha")] if relato else [])
    textos += [plan] if plan else []
    huella = lambda s: hashlib.sha1(s.encode()).hexdigest()[:16]
    vistos = set(e["revisados"])
    nuevos = [s for s in textos if huella(s) not in vistos]
    if nuevos:
        try:
            hallados = nombres_en(cargar_config(), nuevos)
        except ErrorIA as err:
            raise ErrorPublicar(f"No se publicó: no se pudo revisar si quedaban nombres. {err}")
        escribir_json(NOMBRES, {"nombres": sorted({*e["nombres"], *(n.strip() for n in hallados if n.strip())}),
                                "revisados": [huella(s) for s in textos]})


def contenido(revisar: bool = True) -> dict:
    """Lo que ve quien abre la página: todo el dashboard, sin lo privado y con los datos personales ocultos."""
    d = vista.estado_ui(registrar_visita=False, publica=True)
    # Un resumen o un plan anteriores a la última marca de privada pueden hablar de ella: esperan a reescribirse.
    relato, plan = d["relato"], d["plan"]
    if relato and relato["fecha"] < d["privada_desde"]:
        relato = None
    if plan and iso(datetime.fromtimestamp(RESUMEN.stat().st_mtime, timezone.utc)) < d["privada_desde"]:
        plan = ""
    if revisar:
        _revisar_textos(d["tareas"], relato, plan)
    sync = leer_json(SYNC, {})
    a = Anonimizador(_nombres(leer_json(FUENTES, {}), leer_json(TAREAS, {})), (sync.get("usuario") or {}).get("nombre", ""),
                     set(leer_json(NOMBRES, {}).get("nombres", [])))
    # Los enlaces a correos solo abren en este equipo, y los de Teams llevan identificadores de las personas del chat.
    mensaje = lambda r: {"tipo": r["tipo"], "fecha": r.get("fecha"), "de": a.quien(r.get("de")),
                         "titulo": a.texto(r.get("titulo")), "descripcion": a.texto(r.get("descripcion"))}

    def archivo(r: dict) -> dict:
        ub = r.get("ubicacion") or ""
        web = r["clase"] == "url" and a.enlace_seguro(ub)
        return {"nombre": a.texto(r["nombre"]), "ubicacion": ub if web else a.texto(ub), "clase": "url" if web else "texto"}
    tareas = [{
        **{k: t.get(k) for k in COPIADOS},
        **{k: a.texto(t.get(k)) for k in ("titulo", "descripcion", "resolucion", "nota_usuario")},
        "solicitante": a.quien(t.get("solicitante")), "responsable": a.quien(t.get("responsable")),
        "pasos": [{"id": p["id"], "texto": a.texto(p["texto"]), "hecho": bool(p["hecho"]), "sugerido": bool(p["sugerido"])}
                  for p in t["pasos"]],
        "origen": [mensaje(r) for r in t["origen"]], "evidencia": [mensaje(r) for r in t["evidencia"]],
        "referencias": [archivo(r) for r in t.get("referencias", [])],
    } for t in d["tareas"]]
    datos = {
        "hoy": d["hoy"], "yo": "yo", "tareas": tareas, "proyectos": d["proyectos"], "visita_anterior": d["visita_anterior"],
        "llegadas": d["llegadas"], "salidas": d["salidas"],
        "le_debes": [{**x, "nombre": a.quien(x["nombre"])} for x in d["le_debes"]],
        "te_deben": [{**x, "nombre": a.quien(x["nombre"])} for x in d["te_deben"]],
        "relato": relato and {k: v if k == "fecha" else a.texto(v) for k, v in relato.items()},
        "plan": a.texto(plan), "publicado": iso(ahora()),
    }
    if n := a.restos(json.dumps(datos, ensure_ascii=False)):
        raise ErrorPublicar(f"No se publicó: el control encontró {n} dato(s) personal(es) que el filtro no quitó.")
    return datos


# ---------------------------------------------------------------- contraseña y cifrado

b64 = lambda b: base64.b64encode(b).decode()


def _guardar(e: dict) -> None:
    escribir_json(ESTADO, e)


def _nueva_clave() -> dict:
    clave = "-".join("".join(secrets.choice(ALFABETO) for _ in range(5)) for _ in range(4))  # ~99 bits
    protegida = win32crypt.CryptProtectData(clave.encode(), "dashboard", None, None, None, 0)  # solo este usuario de Windows
    return {"clave": b64(protegida), "sal": b64(secrets.token_bytes(16))}


def _clave(e: dict) -> str:
    return win32crypt.CryptUnprotectData(base64.b64decode(e["clave"]), None, None, None, 0)[1].decode()


def cifrar(datos: dict, clave: str, sal: bytes) -> dict:
    llave = PBKDF2HMAC(SHA256(), 32, sal, ITERACIONES).derive(clave.encode())
    iv = secrets.token_bytes(12)
    return {"iteraciones": ITERACIONES, "sal": b64(sal), "iv": b64(iv),
            "datos": b64(AESGCM(llave).encrypt(iv, json.dumps(datos, ensure_ascii=False).encode(), None))}


# ---------------------------------------------------------------- sitio

def sitio(cifrado: dict | None) -> dict[str, bytes]:
    """Archivos de la página. Sin `cifrado`, la página avisa que no hay nada publicado."""
    app = re.search(r"<body>(.*?)<script", (WEB / "index.html").read_text(encoding="utf-8"), re.S).group(1)
    html = (WEB / "publico.html").read_text(encoding="utf-8").replace("{{APP}}", app).replace("/web/", "")
    archivos = {"index.html": html.encode(), ".nojekyll": b"", "robots.txt": b"User-agent: *\nDisallow: /\n"}
    for f in [WEB / "app.css", WEB / "app.js", WEB / "publico.js", *(WEB / "fonts").iterdir(), *(WEB / "img").iterdir()]:
        archivos[f.relative_to(WEB).as_posix()] = f.read_bytes()
    if cifrado:
        archivos["datos.json"] = json.dumps(cifrado).encode()
    return archivos


def _subir(archivos: dict[str, bytes], repositorio: str) -> None:
    """Reemplaza la rama completa por un único commit: las versiones anteriores no quedan en el historial."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for nombre, datos in archivos.items():
            f = Path(d) / nombre
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(datos)
        for args in (["init", "-q", "-b", RAMA], ["config", "core.autocrlf", "false"], ["config", "user.name", "DDAI Iplacex"],
                     ["config", "user.email", "ddai-iplacex@users.noreply.github.com"], ["add", "-A"],
                     ["commit", "-q", "-m", "Publicación"], ["push", "-q", "--force", repositorio, RAMA]):
            try:
                r = subprocess.run(["git", "-C", d, *args], capture_output=True, text=True, encoding="utf-8", env=env,
                                   timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
            except FileNotFoundError:
                raise ErrorPublicar("No se encontró git en este equipo.")
            except subprocess.TimeoutExpired:
                raise ErrorPublicar("GitHub no respondió en 2 minutos.")
            if r.returncode:
                raise ErrorPublicar(f"No se pudo subir a GitHub: {(r.stderr or r.stdout).strip()[-300:]}")


# ---------------------------------------------------------------- acciones

def activa() -> bool:
    return ESTADO.exists()


def publicar(nueva_clave: bool = False) -> None:
    """Publica el estado actual. La primera vez, o con `nueva_clave`, genera la contraseña."""
    e = leer_json(ESTADO, None)
    if not e or nueva_clave:
        e = _nueva_clave()
    _subir(sitio(cifrar(contenido(), _clave(e), base64.b64decode(e["sal"]))), cargar_config().repositorio_pagina)
    _guardar({**e, "fecha": iso(ahora())})


def retirar() -> None:
    _subir(sitio(None), cargar_config().repositorio_pagina)
    ESTADO.unlink(missing_ok=True)


def resumen() -> dict:
    """Para el panel del dashboard: qué se publicaría y, si está activa, dónde y con qué contraseña."""
    e, cfg = leer_json(ESTADO, None), cargar_config()
    try:
        ts, error = contenido(revisar=False)["tareas"], None
    except ErrorPublicar as err:
        ts, error = [], str(err)
    abierta = lambda t: t["estado"] in ("pendiente", "esperando")
    privadas = vista.estado_ui(registrar_visita=False)["privadas"]
    return {"activa": bool(e), "fecha": e and e["fecha"], "clave": e and _clave(e), "url": cfg.url_pagina, "error": error,
            "tareas": sum(t["tipo"] == "tarea" and abierta(t) for t in ts),
            "consideraciones": sum(t["tipo"] == "consideracion" and abierta(t) for t in ts),
            "cerradas": sum(not abierta(t) for t in ts), "privadas": privadas}
