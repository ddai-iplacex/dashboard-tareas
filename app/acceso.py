"""Contraseña del dashboard. Se guarda solo su hash, en datos/ (fuera del repositorio); las sesiones viven en memoria
y terminan al cerrar el navegador o el servidor.

Uso: python acceso.py   (crear o cambiar la contraseña)
"""
from __future__ import annotations

import getpass
import hashlib
import secrets
import sys
import threading
import time

from comun import DATOS, escribir_json, leer_json

CLAVE = DATOS / "clave.json"
ESPERA_FALLO = 1.0  # segundos; los intentos fallidos se atienden de a uno

_sesiones: set[str] = set()
_un_intento = threading.Lock()


def _hash(clave: str, sal: bytes) -> str:
    return hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=1).hex()


def configurada() -> bool:
    return CLAVE.exists()


def guardar(clave: str) -> None:
    sal = secrets.token_bytes(16)
    escribir_json(CLAVE, {"sal": sal.hex(), "hash": _hash(clave, sal)})


def entrar(clave: str) -> str | None:
    """Devuelve el identificador de una sesión nueva, o None si la contraseña no coincide."""
    c = leer_json(CLAVE, None)
    with _un_intento:
        if not c or not secrets.compare_digest(_hash(clave, bytes.fromhex(c["sal"])), c["hash"]):
            time.sleep(ESPERA_FALLO)
            return None
    sesion = secrets.token_urlsafe(32)
    _sesiones.add(sesion)
    return sesion


def valida(sesion: str) -> bool:
    return sesion in _sesiones


def pedir() -> None:
    while True:
        clave = getpass.getpass("Contraseña nueva para el dashboard (no se ve al escribir): ")
        if not clave:
            print("No puede estar vacía.")
        elif clave != getpass.getpass("Repítela: "):
            print("No coinciden. Intenta de nuevo.")
        else:
            guardar(clave)
            print("Contraseña guardada en este computador.")
            return


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    pedir()
