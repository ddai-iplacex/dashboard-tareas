"""Cambios hechos en la página publicada. Llegan por una rama propia de su repositorio, donde solo escribe quien tiene la
llave de edición. Cada guardado es un sobre sellado con la clave pública de este equipo:
nadie más puede leer lo que se escribió, aunque el repositorio sea público."""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import win32crypt
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import manual
from comun import DATOS, cargar_config, escribir_json, leer_json

ESTADO = DATOS / "cambios.json"  # par de claves (la privada, protegida por Windows), ids aplicados y última revisión leída
RAMA = "cambios"
ARCHIVO = "cambios.json"
MAX_APLICADOS = 2000
ID = re.compile(r"^[0-9a-f]{16}$")
ID_ITEM = re.compile(r"^[\w-]{1,40}$")
MOMENTO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


class ErrorGit(RuntimeError):
    pass


def git(*args: str, carpeta: str | None = None) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    try:
        r = subprocess.run(["git", *(["-C", carpeta] if carpeta else []), *args], capture_output=True, text=True,
                           encoding="utf-8", env=env, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
    except FileNotFoundError:
        raise ErrorGit("No se encontró git en este equipo.")
    except subprocess.TimeoutExpired:
        raise ErrorGit("GitHub no respondió en 2 minutos.")
    if r.returncode:
        raise ErrorGit((r.stderr or r.stdout).strip()[-300:])
    return r.stdout


def subir(archivos: dict[str, bytes], repositorio: str, rama: str, mensaje: str, forzar: bool = False) -> None:
    """Sube `archivos` como único commit de `rama`. Con `forzar` reemplaza la que haya."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for nombre, datos in archivos.items():
            f = Path(d) / nombre
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(datos)
        for args in (["init", "-q", "-b", rama], ["config", "core.autocrlf", "false"], ["config", "user.name", "DDAI Iplacex"],
                     ["config", "user.email", "ddai-iplacex@users.noreply.github.com"], ["add", "-A"],
                     ["commit", "-q", "-m", mensaje], ["push", "-q", *(["--force"] if forzar else []), repositorio, rama]):
            git(*args, carpeta=d)


def _estado() -> dict:
    e = leer_json(ESTADO, None)
    if not e:
        k = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        privada = k.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        publica = k.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        e = {"privada": base64.b64encode(win32crypt.CryptProtectData(privada, "dashboard", None, None, None, 0)).decode(),
             "publica": base64.b64encode(publica).decode(), "aplicados": [], "revision": ""}
        escribir_json(ESTADO, e)
    return e


def para_pagina() -> dict:
    """Lo que la página necesita para guardar: dónde, con qué clave sellar y qué cambios ya están aplicados."""
    e = _estado()
    repo = re.sub(r"^https://github\.com/|\.git$", "", cargar_config().repositorio_pagina)
    return {"repositorio": repo, "rama": RAMA, "llave": e["publica"], "aplicados": e["aplicados"]}


def _abrir(sobre: dict, privada) -> list[dict]:
    """Operaciones de un sobre. Vacío si no se puede abrir: otro equipo, u otro contenido."""
    b = lambda k: base64.b64decode(sobre[k])
    try:
        ops = json.loads(AESGCM(privada.decrypt(b("llave"), OAEP)).decrypt(b("iv"), b("datos"), None))
    except (KeyError, TypeError, ValueError, InvalidTag):
        return []
    return [o for o in ops if isinstance(o, dict)] if isinstance(ops, list) else []


def _aplicar(o: dict) -> None:
    """Una operación {id, f: momento, t: tarea, p?: paso, c: cambio}. Lo que no calza con lo permitido se ignora."""
    c, permitido = o.get("c"), ("hecho", "quitado", "rechazar", "texto") if "p" in o else ("estado", "posponer_hasta", "agregar_nota")
    if not isinstance(c, dict) or not ID_ITEM.match(str(o.get("t"))) or not MOMENTO.match(str(o.get("f"))):
        return
    c = {k: v for k, v in c.items() if k in permitido}
    try:
        if "p" in o:
            if ID_ITEM.match(str(o["p"])):
                manual.cambiar_paso(o["t"], o["p"], c, o["f"])
        else:
            manual.cambiar_tarea(o["t"], c, o["f"])
    except (KeyError, ValueError):
        pass  # la tarea o el paso ya no existen


def recibir() -> int:
    """Aplica los cambios nuevos y devuelve cuántos. ErrorGit si no se puede leer el repositorio."""
    e, repo = _estado(), cargar_config().repositorio_pagina
    revision = git("ls-remote", repo, f"refs/heads/{RAMA}").split("\t")[0].strip()
    if not revision:  # la página solo puede escribir en una rama que ya existe
        subir({ARCHIVO: b'{"sobres": []}'}, repo, RAMA, "Cambios desde la página")
        return 0
    if revision == e["revision"]:
        return 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        git("clone", "-q", "--depth", "1", "--branch", RAMA, repo, d)
        f = Path(d) / ARCHIVO
        try:
            sobres = json.loads(f.read_text(encoding="utf-8")).get("sobres", []) if f.is_file() else []
        except (ValueError, AttributeError):
            sobres = []
    privada = serialization.load_der_private_key(
        win32crypt.CryptUnprotectData(base64.b64decode(e["privada"]), None, None, None, 0)[1], None)
    aplicados = set(e["aplicados"])
    ops = {o["id"]: o for s in sobres if isinstance(s, dict) for o in _abrir(s, privada)
           if ID.match(str(o.get("id"))) and o["id"] not in aplicados}
    for o in sorted(ops.values(), key=lambda o: str(o.get("f"))):
        _aplicar(o)
    escribir_json(ESTADO, {**e, "revision": revision, "aplicados": (e["aplicados"] + list(ops))[-MAX_APLICADOS:]})
    return len(ops)
