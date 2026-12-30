"""Exporta un pendiente, o el resumen general, como prompt .md para resolverlo en una sesión de omp."""
from __future__ import annotations

import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

import tern
from comun import APP, RAIZ, Config, parse_iso

EXPORTES = RAIZ / "exportes"
VECINOS = 4          # mensajes de contexto antes y después de cada mensaje citado
MAX_MENSAJES = 60
NOMBRE_TIPO = {"correo": "Correo recibido", "enviado": "Correo enviado", "chat": "Chat de Teams",
               "canal": "Canal de Teams", "evento": "Evento de calendario"}


def _slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()[:50] or "pendiente"


def _fecha(s: str | None) -> str:
    return parse_iso(s).astimezone().strftime("%d-%m-%Y %H:%M") if s else "sin fecha"


def _contexto(t: dict, fuentes: dict) -> list[dict]:
    """Mensajes citados por la tarea y sus vecinos en el mismo hilo, en orden cronológico."""
    citados = {r["item_id"] for r in t.get("origen", []) + t.get("evidencia", [])}
    elegidos: dict[str, dict] = {}
    for hilo in t.get("hilos", []):
        msgs = sorted((i for i in fuentes.values() if i["hilo"] == hilo), key=lambda i: i.get("fecha") or "")
        for k, m in enumerate(msgs):
            if m["id"] in citados:
                for v in msgs[max(0, k - VECINOS):k + VECINOS + 1]:
                    elegidos[v["id"]] = v
    for i in citados:  # citados de hilos que no quedaron en `hilos`
        if i in fuentes:
            elegidos[i] = fuentes[i]
    return sorted(elegidos.values(), key=lambda i: i.get("fecha") or "")[-MAX_MENSAJES:]


def _ubicacion(ub: str, cfg: Config) -> str:
    if not ub or "://" in ub:
        return ub
    p = Path(ub) if Path(ub).is_absolute() else cfg.carpeta_proyectos / ub
    return str(p) if p.exists() else f"{ub} (adjunto o ruta a confirmar)"


def carpeta_trabajo(t: dict, cfg: Config) -> Path:
    p = cfg.carpeta_proyectos / t["proyecto"]
    return p if p.is_dir() else cfg.carpeta_proyectos


def _checklist(t: dict) -> str:
    return "\n".join(f"- [{'x' if p['hecho'] else ' '}] {p['texto']}" for p in t["pasos"])


def _herramientas() -> str:
    python = RAIZ / ".venv" / "Scripts" / "python.exe"
    return f"""## Herramientas

**Leer un correo completo y su lista de adjuntos** (Outlook clásico, por COM; reemplaza el EntryID):

```powershell
& "{python}" -c "import sys; sys.stdout.reconfigure(encoding='utf-8'); sys.path.insert(0, r'{APP}'); import outlook_local; m = outlook_local._mapi().GetItemFromID('ENTRYID'); print(m.Subject); print(m.Body); print([m.Attachments.Item(i).FileName for i in range(1, m.Attachments.Count + 1)])"
```

**Guardar un adjunto** en la carpeta del proyecto: igual que arriba, con `m.Attachments.Item(N).SaveAsFile(r'RUTA\\nombre.ext')`.

**Abrir un correo en Outlook** para que yo lo vea: `outlook_local.abrir('ENTRYID')`.
"""


REGLAS = """## Reglas

- No envíes correos ni mensajes, y no muevas ni borres correos ni archivos: yo envío y confirmo.
- Privacidad: no copies datos personales o sensibles de estudiantes, docentes o colaboradores fuera de los archivos institucionales, no los subas a servicios externos y no los incluyas en tus respuestas más allá de lo necesario.
- Trabaja tú, sin delegar en subagentes: pueden usar modelos de otro proveedor y este contenido es institucional.
- Si algo es ambiguo, elige la interpretación más conservadora y dilo.
- Responde en español.
"""


def _origen_breve(r: dict) -> str:
    enlace = r.get("enlace") or ""
    ref = f"EntryID `{enlace.removeprefix('outlook:')}`" if enlace.startswith("outlook:") else enlace
    return f"{NOMBRE_TIPO.get(r['tipo'], r['tipo'])} · {r.get('titulo', '')} · {_fecha(r.get('fecha'))}" + (f" · {ref}" if ref else "")


def prompt_general(relato: dict, tareas: list[dict], cfg: Config) -> str:
    """Prompt para resolver el conjunto: el relato del dashboard y todas las tareas abiertas, sin los mensajes completos."""
    abiertas = sorted(tareas, key=lambda t: (t["estado"] == "esperando", t.get("plazo") or "9", t["prioridad"] != "alta"))
    fichas = []
    for t in abiertas:
        datos = [("Estado", t["estado"]), ("Plazo", t.get("plazo")), ("Prioridad", t["prioridad"]), ("Proyecto", t["proyecto"]),
                 ("Lo pide", t.get("solicitante")), ("Responsable", t.get("responsable")), ("Mi nota", t.get("nota_usuario"))]
        partes = [f"### P-{t['folio']:03d} · {t['titulo']}", " · ".join(f"**{k}:** {v}" for k, v in datos if v),
                  t.get("descripcion", ""), _checklist(t)]
        if t["origen"]:
            partes.append("Mensajes: " + "; ".join(_origen_breve(r) for r in t["origen"][-3:]))
        if t.get("referencias"):
            partes.append("Archivos: " + "; ".join(f"{r['nombre']} ({_ubicacion(r.get('ubicacion', ''), cfg)})" for r in t["referencias"]))
        fichas.append("\n\n".join(p for p in partes if p))
    return f"""# Resolver mis pendientes, a partir del resumen general

> Exportado desde el Dashboard de Pendientes el {datetime.now().strftime('%d-%m-%Y %H:%M')} · {len(abiertas)} tareas abiertas

## Tu objetivo

Ayúdame a **resolver la situación que describe este resumen**, no solo a ordenarla: destrabar lo pendiente, sacar lo que vence y dejar cada tarea cerrada o con su próximo paso hecho. Trabajas en mi PC: puedes leer y crear archivos en mis carpetas de proyecto y leer mis correos de Outlook con las herramientas de abajo.

## El resumen

**{relato['titular']}**

**Lo realizado.** {relato['realizado']}

**Lo que sigue.** {relato['por_realizar']}

**Lo pendiente.** {relato['pendiente']}

## Cómo trabajar

1. **Diagnostica:** en máximo 10 líneas, dime qué tareas destraban a otras, cuáles puedes resolver ahora con lo que hay en mis carpetas y correos, y cuáles dependen de alguien más.
2. **Propón el orden** en una tabla (folio, qué harás, entregable, qué necesitas de mí) y espera mi OK.
3. **Resuelve de a una tarea.** Antes de cada una lee sus mensajes completos con Outlook; abajo solo está el extracto. Nunca sobrescribas archivos originales: crea versiones nuevas (sufijo `_v2` o la fecha) en la carpeta del proyecto. Verifica cifras y fórmulas.
4. **Redacta** los correos o mensajes que hagan falta: respuestas a quien pidió algo y recordatorios a quien me debe una respuesta, listos para copiar.
5. **Cierra** con una tabla: folio, qué quedó hecho, archivo o texto entregado, pasos que debo marcar en el dashboard y si corresponde **Cerrar tarea** o **Esperando a otro**.

## Tareas abiertas

Lo marcado con `[x]` ya está hecho.

{chr(10).join(f + chr(10) for f in fichas)}
## Dónde trabajar

- Raíz de todos los proyectos: `{cfg.carpeta_proyectos}`. Cada proyecto es una subcarpeta con su nombre.

{_herramientas()}
{REGLAS}"""


def prompt(t: dict, fuentes: dict, cfg: Config) -> str:
    carpeta = carpeta_trabajo(t, cfg)
    es_tarea = t["tipo"] == "tarea"
    citados = {r["item_id"]: r.get("descripcion", "") for r in t.get("origen", []) + t.get("evidencia", [])}
    L: list[str] = []
    w = L.append

    w(f"# Pendiente: {t['titulo']}\n")
    w(f"> Exportado desde el Dashboard de Pendientes el {datetime.now().strftime('%d-%m-%Y %H:%M')} · id `{t['id']}`\n")
    w("## Tu objetivo\n")
    if es_tarea:
        w("Ayúdame a **resolver este pendiente por completo**, desde entender qué se pide hasta dejar el entregable "
          "listo y la respuesta redactada. Trabajas en mi PC: puedes leer y crear archivos en mis carpetas de "
          "proyecto y leer mis correos de Outlook con las herramientas descritas abajo.\n")
    else:
        w("Esta es una **consideración** (una decisión, criterio o dato importante) detectada en mis conversaciones. "
          "Ayúdame a **aplicarla**: identifica qué documentos, bases, reportes o procesos de mis carpetas se ven "
          "afectados, propón los cambios y déjala registrada donde corresponda.\n")

    w("## El pendiente\n")
    for etiqueta, valor in (("Estado", t["estado"]), ("Prioridad", t["prioridad"]), ("Plazo", t.get("plazo")),
                            ("Proyecto", t["proyecto"]), ("Lo pide", t.get("solicitante")),
                            ("Responsable", t.get("responsable"))):
        if valor:
            w(f"- **{etiqueta}:** {valor}")
    w(f"\n{t.get('descripcion', '')}\n")
    if t.get("nota_usuario"):
        w(f"**Mi nota:** {t['nota_usuario']}\n")
    if t.get("pasos"):
        w("### Checklist del dashboard (lo marcado ya está hecho; el resto es un punto de partida, no definitivo)\n")
        w(_checklist(t) + "\n")

    w("## Mensajes de origen\n")
    w("Mensajes que originan el pendiente (⭐) y su contexto inmediato. Los textos largos están recortados "
      "(terminan en `[…]`): lee el correo completo con Outlook (ver Herramientas).\n")
    for n, m in enumerate(_contexto(t, fuentes), 1):
        marca = " ⭐" if m["id"] in citados else ""
        w(f"### {n}. {NOMBRE_TIPO.get(m['tipo'], m['tipo'])}{marca} · {m.get('hilo_titulo', '')}")
        w(f"- **De:** {m.get('de', '')} · **Fecha:** {_fecha(m.get('fecha'))}")
        if m.get("para"):
            w(f"- **Para:** {', '.join(m['para'])}")
        enlace = m.get("enlace") or ""
        if enlace.startswith("outlook:"):
            w(f"- **Outlook EntryID:** `{enlace.removeprefix('outlook:')}`")
        elif enlace:
            w(f"- **Enlace:** {enlace}")
        if m.get("adjuntos"):
            w(f"- **Adjuntos:** {', '.join(m['adjuntos'])}")
        if citados.get(m["id"]):
            w(f"- **Por qué importa:** {citados[m['id']]}")
        w("\n" + "\n".join(f"> {linea}" for linea in (m.get("texto") or "").splitlines()) + "\n")

    if t.get("referencias"):
        w("## Archivos y documentos mencionados\n")
        for r in t["referencias"]:
            w(f"- **{r['nombre']}:** {_ubicacion(r.get('ubicacion', ''), cfg)}")
        w("")

    w("## Dónde trabajar\n")
    w(f"- Carpeta del proyecto: `{carpeta}`")
    w(f"- Raíz de todos los proyectos: `{cfg.carpeta_proyectos}`")
    w("- Busca primero en estas carpetas los archivos mencionados (por nombre parecido y fecha reciente).\n")

    w(_herramientas())
    w("**Teams:** el texto de los mensajes ya está arriba; los enlaces abren la conversación en Teams.\n")

    w("## Cómo trabajar\n")
    w("1. **Entiende:** resume en 3 a 5 líneas qué se pide, cuál es el entregable, el plazo y qué información falta. "
      "Si falta algo crítico que no puedes encontrar en mis carpetas o correos, pregúntame antes de seguir.")
    w("2. **Planifica:** propón un plan corto con los archivos que vas a leer o crear y espera mi OK.")
    w("3. **Ejecuta:** haz el análisis o el documento. Nunca sobrescribas archivos originales: crea versiones "
      "nuevas (sufijo `_v2` o la fecha) en la carpeta del proyecto. Verifica cifras y fórmulas antes de entregar.")
    w("4. **Comunica:** redacta la respuesta (correo o mensaje de Teams) lista para copiar, dirigida a quien lo pidió.")
    w("5. **Cierra:** entrega un checklist de lo hecho, la ruta de cada archivo creado y una nota de 1 o 2 líneas "
      "para pegar en el dashboard. Dime si corresponde marcarlo como **Hecho** o **Esperando a otro**.\n")

    w(REGLAS)

    w("## Terminado cuando\n")
    if es_tarea:
        w("- El entregable pedido existe, revisado y guardado en la carpeta del proyecto (o la acción pedida está hecha).")
        w("- La respuesta a quien lo pidió está redactada y lista para enviar.")
    else:
        w("- Sé exactamente qué documentos o procesos cambian por esta consideración y quedaron actualizados o con una "
          "propuesta concreta de cambio.")
    w("- Tengo el checklist final y la nota para el dashboard.")
    return "\n".join(L) + "\n"


def guardar(nombre: str, titulo: str, texto: str) -> Path:
    EXPORTES.mkdir(exist_ok=True)
    ruta = EXPORTES / f"{nombre}-{_slug(titulo)}.md"
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def _modelos(cfg: Config) -> list[str]:
    """El prompt lleva mensajes institucionales: también los subagentes de omp usan los modelos de config.toml."""
    return ["--model", cfg.modelo_omp, "--smol", cfg.modelo_ia, "--slow", cfg.modelo_omp]


def comando(ruta: Path, carpeta: Path, cfg: Config) -> str:
    return f'cd "{carpeta}"; omp {" ".join(_modelos(cfg))} "@{ruta}"'


def entregar(sesion: str, ruta: Path, carpeta: Path, cfg: Config) -> str:
    """Lleva el prompt a una sesión de omp abierta en Tern, o a una nueva. Devuelve el nombre del destino."""
    if sesion != tern.NUEVA:
        return tern.enviar(sesion, ruta)
    omp = shutil.which("omp")
    if not omp:
        raise tern.ErrorTern("No se encontró omp en el PATH.")
    tern.abrir_nueva([omp, *_modelos(cfg), f"@{ruta}"], carpeta)
    return "una sesión nueva"
