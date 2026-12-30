"""Publica el dashboard en GitHub Pages: la misma interfaz, con los datos cifrados. Los cambios que se hacen en ella
llegan por cambios.py.

Los datos van cifrados (AES-256-GCM con clave derivada por PBKDF2) con la contraseña que elige el usuario. Cualquiera puede
descargarlos y probar claves sin conexión: con una fácil de adivinar, la página es en la práctica pública. Por eso los
datos personales no salen nunca: las personas aparecen por su cargo, se ocultan contactos y RUT, y quedan fuera las tareas
con información sensible de alguien. Lo demás sale completo, salvo lo marcado como privado.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import win32crypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

import cambios
import outlook_local
import vista
from comun import DATOS, FUENTES, RAIZ, RESUMEN, SYNC, TAREAS, ahora, cargar_config, escribir_json, iso, leer_json
from ia import ErrorIA, revisar_privacidad

ESTADO = DATOS / "publicacion.json"  # contraseña (cifrada por Windows) y fecha de la última publicación, si está activa
REVISION = DATOS / "revision.json"   # nombres que encontró la IA y, por hash de texto revisado, si es sensible
CARGOS = DATOS / "cargos.json"       # {cargo, persona} por nombre: del directorio de Outlook, o el cargo que escribió el usuario
WEB = RAIZ / "web"
RAMA = "gh-pages"
ITERACIONES = 600_000
REVISIONES = 2  # la IA no siempre marca lo mismo: cuenta lo que señale cualquiera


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
    """Cambia los nombres de personas conocidas (remitentes, destinatarios, solicitantes y responsables) por su cargo,
    también cuando aparecen solo con nombre de pila o apellido. Sin cargo conocido: «una persona»."""

    def __init__(self, nombres: set[str], yo: str, hallados: set[str] = frozenset(), cargos: dict[str, dict] | None = None):
        """`hallados`: nombres que la IA encontró en los textos; se buscan tal cual, también en minúscula en una ruta.
        `cargos`: {cargo, persona} por nombre. Dos personas con el mismo cargo se distinguen con un número."""
        self.cargos = {_norm(n): c for n, c in (cargos or {}).items()}
        self.usados: dict[str, int] = {}
        self.completos: set[str] = set()  # nombres y apellidos: el control final verifica que no quede ninguno
        self.contexto = {"Yo"}  # personas de la tarea en curso: deciden de quién es un nombre de pila repetido
        self.yo = _norm(yo)
        nombres = nombres | hallados
        mios = set(self.yo.split())
        literales = sorted((h for h in hallados if len(h) >= 3 and not set(self._palabras(h)) <= mios), key=len, reverse=True)
        self.literal = re.compile(rf"(?<![^\W\d_])(?:{'|'.join(map(re.escape, literales))})(?![^\W\d_])") if literales else None
        self.etiquetas: dict[str, str] = {"Yo": "Yo"}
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
        """Devuelve la clave interna de la persona: su nombre oficial o, si no está en el directorio, el que se usó."""
        d = self.cargos.get(_norm(n), {})
        k = _norm(d.get("persona") or n)
        if k == self.yo:
            k = "Yo"
        if len(n.split()) >= 2:
            self.completos.add(_norm(n))
        if k not in self.etiquetas:
            cargo = d.get("cargo", "")
            if cargo:
                self.usados[cargo] = self.usados.get(cargo, 0) + 1
                cargo += f" {self.usados[cargo]}" if self.usados[cargo] > 1 else ""
            self.etiquetas[k] = cargo or "una persona"
        for p in self._palabras(n):
            self.duenos.setdefault(p, set()).add(k)
        return k

    def en_tarea(self, *nombres: str | None) -> None:
        """Fija las personas de la tarea que se va a filtrar. Yo estoy en todas: son mis correos."""
        self.contexto = {"Yo"} | {k for n in nombres if n for p in self.personas(n) if (k := self._clave(self._palabras(p)))}

    def quien(self, n: str | None) -> str:
        """Solicitante, responsable o remitente: «yo», un área tal cual, o el cargo de la persona."""
        n = (n or "").strip()
        if not n:
            return ""
        if _norm(n) in ("yo", self.yo):
            return "yo"
        personas = self.personas(n)
        areas = [self.texto(p) for p in SEPARADOR.split(n) if p and p not in personas]
        if not personas:
            return self.texto(n)
        e = self._etiqueta(self._palabras(personas[0]))
        return f"{e} ({', '.join(areas)})" if areas and e == "una persona" else e

    def _clave(self, palabras: list[str]) -> str | None:
        """La persona, si las palabras apuntan a una sola conocida o a una sola de esta tarea."""
        duenos = [self.duenos.get(p, set()) for p in palabras]
        comunes = set.intersection(*duenos) if duenos else set()
        if len(comunes) > 1:
            comunes &= self.contexto
        return next(iter(comunes)) if len(comunes) == 1 else None

    def _etiqueta(self, palabras: list[str]) -> str:
        return self.etiquetas.get(self._clave(palabras), "una persona")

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
        return (sum(e in n for e in self.completos) + sum(len(p.findall(s)) for p, _ in CONTACTO)
                + sum(not self.enlace_seguro(u) for u in URL.findall(s))
                + (len(self.literal.findall(s)) if self.literal else 0))


def _yo() -> str:
    return (leer_json(SYNC, {}).get("usuario") or {}).get("nombre", "")


def _cargos(nombres: set[str]) -> dict[str, dict]:
    """{cargo, persona} por nombre. Consulta en Outlook solo los nombres completos que aún no ha buscado: uno de pila
    podría ser de cualquiera."""
    guardados = leer_json(CARGOS, {})
    faltan = sorted({p for n in nombres for p in Anonimizador.personas(n) if len(p.split()) >= 2 or "@" in p} - guardados.keys())
    if faltan:
        try:
            guardados |= outlook_local.directorio(faltan)
        except outlook_local.ErrorOutlook:
            return guardados  # sin Outlook aparecen como «una persona» y se buscan la próxima vez
        # Teams a veces muestra el nombre con palabras de más y el directorio no lo reconoce.
        oficiales = {frozenset(_norm(c["persona"]).split()): c for c in guardados.values() if c["persona"]}
        for n in faltan:
            mias = set(_norm(n).split())
            iguales = [c for o, c in oficiales.items() if len(o) >= 3 and o <= mias]
            if not guardados[n]["persona"] and len(iguales) == 1:
                guardados[n] = dict(iguales[0])
        escribir_json(CARGOS, guardados)
    return guardados


def sin_cargo() -> list[str]:
    """Personas que el directorio no resolvió, para que el usuario escriba su cargo."""
    yo = _norm(_yo())
    return sorted(n for n, c in leer_json(CARGOS, {}).items() if not c["cargo"] and _norm(n) != yo)


def fijar_cargos(nuevos: dict[str, str]) -> None:
    guardados = leer_json(CARGOS, {})
    escribir_json(CARGOS, guardados | {n: {**guardados[n], "cargo": " ".join(str(c).split())[:80]}
                                       for n, c in nuevos.items() if n in guardados})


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


def _revisar(tareas: list[dict], relato: dict | None, plan: str, con_ia: bool) -> tuple[set[str], set[str]]:
    """(nombres hallados por la IA, ids con información sensible; «relato» y «plan» cuentan como ids).
    Con `con_ia` revisa los textos nuevos o cambiados: si no puede, no se publica."""
    e = leer_json(REVISION, {"nombres": [], "revisados": {}})
    textos = {t["id"]: _textos(t) for t in tareas}
    if relato:
        textos["relato"] = "\n".join(v for k, v in relato.items() if k != "fecha")
    if plan:
        textos["plan"] = plan
    huella = {i: hashlib.sha1(s.encode()).hexdigest()[:16] for i, s in textos.items()}
    nuevos = {i: s for i, s in textos.items() if huella[i] not in e["revisados"]}
    if nuevos and con_ia:
        nombres, sensibles = [], set()
        try:
            for _ in range(REVISIONES):
                n, s = revisar_privacidad(cargar_config(), nuevos)
                nombres += n
                sensibles |= s
        except ErrorIA as err:
            raise ErrorPublicar(f"No se publicó: no se pudo revisar la privacidad de los textos. {err}")
        e = {"nombres": sorted({*e["nombres"], *(n.strip() for n in nombres if n.strip())}),
             "revisados": {h: i in sensibles if i in nuevos else e["revisados"][h] for i, h in huella.items()}}
        escribir_json(REVISION, e)
    return set(e["nombres"]), {i for i, h in huella.items() if e["revisados"].get(h)}


def contenido(revisar: bool = True) -> dict:
    """Lo que ve quien abre la página: todo el dashboard, sin lo privado y con los datos personales ocultos."""
    d = vista.estado_ui(registrar_visita=False, publica=True)
    # Un resumen o un plan anteriores a la última marca de privada pueden hablar de ella: esperan a reescribirse.
    relato, plan = d["relato"], d["plan"]
    if relato and relato["fecha"] < d["privada_desde"]:
        relato = None
    if plan and iso(datetime.fromtimestamp(RESUMEN.stat().st_mtime, timezone.utc)) < d["privada_desde"]:
        plan = ""
    hallados, sensibles = _revisar(d["tareas"], relato, plan, con_ia=revisar)
    folios = sorted(f"P-{t['folio']:03d}" for t in d["tareas"] if t["id"] in sensibles)
    if folios:
        d = vista.estado_ui(registrar_visita=False, publica=True, excluir=frozenset(sensibles))
    if "relato" in sensibles or relato and any(f in " ".join(relato.values()) for f in folios):
        relato = None
    if "plan" in sensibles:
        plan = ""
    fuentes = leer_json(FUENTES, {})
    nombres = _nombres(fuentes, leer_json(TAREAS, {}))
    a = Anonimizador(nombres, _yo(), hallados, _cargos(nombres | hallados))
    # Los enlaces a correos solo abren en este equipo, y los de Teams llevan identificadores de las personas del chat.
    mensaje = lambda r: {"tipo": r["tipo"], "fecha": r.get("fecha"), "de": a.quien(r.get("de")),
                         "titulo": a.texto(r.get("titulo")), "descripcion": a.texto(r.get("descripcion"))}

    def archivo(r: dict) -> dict:
        ub = r.get("ubicacion") or ""
        web = r["clase"] == "url" and a.enlace_seguro(ub)
        return {"nombre": a.texto(r["nombre"]), "ubicacion": ub if web else a.texto(ub), "clase": "url" if web else "texto"}

    def paso(p: dict) -> dict:
        s = p["sugerido"]
        texto = a.texto(p["texto"])  # `oculto`: se cambió algo al filtrar; editarlo en la página perdería el original
        return {"id": p["id"], "texto": texto, "oculto": texto != p["texto"], "hecho": bool(p["hecho"]),
                "sugerido": s and {"tipo": s["tipo"], "fecha": s.get("fecha"), "descripcion": a.texto(s.get("descripcion"))}}

    def ficha(t: dict) -> dict:
        mensajes = t["origen"] + t["evidencia"]
        a.en_tarea(t.get("solicitante"), t.get("responsable"), *(r.get("de") for r in mensajes),
                   *(p for r in mensajes for p in fuentes.get(r.get("item_id"), {}).get("para") or []))
        return {
            **{k: t.get(k) for k in COPIADOS},
            **{k: a.texto(t.get(k)) for k in ("titulo", "descripcion", "resolucion", "nota_usuario")},
            "solicitante": a.quien(t.get("solicitante")), "responsable": a.quien(t.get("responsable")),
            "pasos": [paso(p) for p in t["pasos"]],
            "origen": [mensaje(r) for r in t["origen"]], "evidencia": [mensaje(r) for r in t["evidencia"]],
            "referencias": [archivo(r) for r in t.get("referencias", [])],
        }

    tareas = [ficha(t) for t in d["tareas"]]
    a.en_tarea()
    datos = {
        "hoy": d["hoy"], "yo": "yo", "tareas": tareas, "proyectos": d["proyectos"], "visita_anterior": d["visita_anterior"],
        "llegadas": d["llegadas"], "salidas": d["salidas"],
        "le_debes": [{**x, "nombre": a.quien(x["nombre"])} for x in d["le_debes"]],
        "te_deben": [{**x, "nombre": a.quien(x["nombre"])} for x in d["te_deben"]],
        "relato": relato and {k: v if k == "fecha" else a.texto(v) for k, v in relato.items()},
        "plan": a.texto(plan), "publicado": iso(ahora()), "sensibles": folios,
    }
    if n := a.restos(json.dumps(datos, ensure_ascii=False)):
        raise ErrorPublicar(f"No se publicó: el control encontró {n} dato(s) personal(es) que el filtro no quitó.")
    datos["edicion"] = cambios.para_pagina()  # claves e ids al azar: después del control, que busca teléfonos y RUT
    return datos


# ---------------------------------------------------------------- contraseña y cifrado

b64 = lambda b: base64.b64encode(b).decode()


def fijar_clave(clave: str) -> None:
    """Contraseña de la página, sin distinguir mayúsculas. La protege Windows: solo la lee este usuario."""
    clave = clave.strip().lower()
    if not clave:
        raise ErrorPublicar("La contraseña no puede estar vacía.")
    protegida = win32crypt.CryptProtectData(clave.encode(), "dashboard", None, None, None, 0)
    escribir_json(ESTADO, {**leer_json(ESTADO, {}), "clave": b64(protegida), "sal": b64(secrets.token_bytes(16))})


def _clave(e: dict) -> str | None:
    return win32crypt.CryptUnprotectData(base64.b64decode(e["clave"]), None, None, None, 0)[1].decode() if "clave" in e else None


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
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for nombre, datos in archivos.items():
            f = Path(d) / nombre
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(datos)
        for args in (["init", "-q", "-b", RAMA], ["config", "core.autocrlf", "false"], ["config", "user.name", "DDAI Iplacex"],
                     ["config", "user.email", "ddai-iplacex@users.noreply.github.com"], ["add", "-A"],
                     ["commit", "-q", "-m", "Publicación"], ["push", "-q", "--force", repositorio, RAMA]):
            try:
                cambios.git(*args, carpeta=d)
            except cambios.ErrorGit as e:
                raise ErrorPublicar(f"No se pudo subir a GitHub: {e}")


# ---------------------------------------------------------------- acciones

def activa() -> bool:
    return "fecha" in leer_json(ESTADO, {})


def publicar(clave: str | None = None) -> None:
    """Publica el estado actual; con `clave`, cambia antes la contraseña."""
    if clave is not None:
        fijar_clave(clave)
    e = leer_json(ESTADO, {})
    if "clave" not in e:
        raise ErrorPublicar("Escribe una contraseña para la página.")
    datos = contenido()
    del datos["sensibles"]  # es solo para el panel local
    _subir(sitio(cifrar(datos, _clave(e), base64.b64decode(e["sal"]))), cargar_config().repositorio_pagina)
    escribir_json(ESTADO, {**e, "fecha": iso(ahora())})


def retirar() -> None:
    """Quita los datos de la página. La contraseña se conserva para la próxima vez."""
    _subir(sitio(None), cargar_config().repositorio_pagina)
    escribir_json(ESTADO, {k: v for k, v in leer_json(ESTADO, {}).items() if k != "fecha"})


def resumen() -> dict:
    """Para el panel del dashboard: qué se publicaría y, si está activa, dónde y con qué contraseña."""
    e, cfg = leer_json(ESTADO, {}), cargar_config()
    try:
        d, error = contenido(revisar=False), None
    except ErrorPublicar as err:
        d, error = {"tareas": [], "sensibles": []}, str(err)
    ts = d["tareas"]
    abierta = lambda t: t["estado"] in ("pendiente", "esperando")
    privadas = vista.estado_ui(registrar_visita=False)["privadas"]
    return {"activa": "fecha" in e, "fecha": e.get("fecha"), "clave": _clave(e), "url": cfg.url_pagina, "error": error,
            "sensibles": d["sensibles"], "sin_cargo": sin_cargo(),
            "tareas": sum(t["tipo"] == "tarea" and abierta(t) for t in ts),
            "consideraciones": sum(t["tipo"] == "consideracion" and abierta(t) for t in ts),
            "cerradas": sum(not abierta(t) for t in ts), "privadas": privadas}
