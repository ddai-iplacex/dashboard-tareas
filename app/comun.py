"""Rutas, configuración y E/S de archivos compartidas por el recolector, la IA y el dashboard."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
APP = RAIZ / "app"

FUENTES = DATOS / "fuentes.json"      # mensajes normalizados por id
TAREAS = DATOS / "tareas.json"        # pendientes generados por la IA (solo escribe el actualizador)
MANUAL = DATOS / "manual.json"        # cambios del usuario (solo escribe el dashboard)
SYNC = DATOS / "sync.json"            # marca de la última sincronización y errores por fuente
RESUMEN = DATOS / "resumen.md"        # plan "qué hacer hoy"
RELATO = DATOS / "relato.json"        # resumen narrado: realizado, por realizar y pendiente
BLOQUEO = DATOS / "actualizando.lock"

DATOS.mkdir(exist_ok=True)


@dataclass(frozen=True)
class Config:
    dias_historial: int
    dias_retencion: int
    incluir_canales: bool
    incluir_calendario: bool
    dias_calendario_futuro: int
    carpeta_proyectos: Path
    proyectos: list[str]
    excluir_remitentes: list[str]
    excluir_asuntos: list[str]
    repositorio_pagina: str
    url_pagina: str
    repositorio_cambios: str
    comando_ia: list[str]
    modelo_ia: str
    modelo_omp: str
    max_caracteres_lote: int


def cargar_config() -> Config:
    with open(RAIZ / "config.toml", "rb") as f:
        c = tomllib.load(f)
    return Config(
        dias_historial=c["dias_historial"],
        dias_retencion=c["dias_retencion"],
        incluir_canales=c["incluir_canales"],
        incluir_calendario=c["incluir_calendario"],
        dias_calendario_futuro=c["dias_calendario_futuro"],
        carpeta_proyectos=Path(os.path.expandvars(c["carpeta_proyectos"])),
        proyectos=c["proyectos"],
        excluir_remitentes=[s.lower() for s in c["excluir_remitentes"]],
        excluir_asuntos=[s.lower() for s in c["excluir_asuntos"]],
        repositorio_pagina=c["repositorio_pagina"],
        url_pagina=c["url_pagina"],
        repositorio_cambios=c["repositorio_cambios"],
        comando_ia=c["comando_ia"],
        modelo_ia=c["modelo_ia"],
        modelo_omp=c["modelo_omp"],
        max_caracteres_lote=c["max_caracteres_lote"],
    )


def leer_json(ruta: Path, defecto: Any) -> Any:
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return defecto


def escribir_json(ruta: Path, datos: Any) -> None:
    """Escritura atómica: el dashboard nunca lee un archivo a medio escribir."""
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# ---------------------------------------------------------------- normalización de mensajes

MAX_TEXTO = 2500


def texto_html(h: str) -> str:
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", h or "")
    h = re.sub(r"<[^>]+>", "", h)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(h)).strip()


def corto(s: str) -> str:
    s = (s or "").strip()
    return s if len(s) <= MAX_TEXTO else s[:MAX_TEXTO] + " […]"


def item(**campos: Any) -> dict:
    """Mensaje normalizado. `hash` detecta cambios entre actualizaciones."""
    base = {k: v for k, v in campos.items() if v not in (None, "", [])}
    base["hash"] = hashlib.sha1(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return base


def excluido(cfg: Config, remitente: str, asunto: str) -> bool:
    r, a = (remitente or "").lower(), (asunto or "").lower()
    return any(x in r for x in cfg.excluir_remitentes) or any(x in a for x in cfg.excluir_asuntos)
