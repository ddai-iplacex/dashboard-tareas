"""Lectura de Outlook clásico instalado en el equipo (COM). No requiere permisos de Microsoft Graph."""
from __future__ import annotations

import locale
import re
from datetime import datetime, timezone

import pythoncom
import win32com.client

from comun import Config, corto, excluido, iso, item

CARPETA_INBOX, CARPETA_ENVIADOS, CARPETA_CALENDARIO = 6, 5, 9
CLASE_CORREO = 43
MARCADO = 2          # olFlagMarked
IMPORTANCIA_ALTA = 2
IMAGEN_INCRUSTADA = re.compile(r"(?i)^image\d+\.(png|jpe?g|gif)$")
# Inicio del historial citado en respuestas: se corta para no repetir el hilo completo en cada mensaje.
HISTORIAL = re.compile(
    r"(?im)^(?:\s*(?:De|From):\s.+\n\s*(?:Enviado|Sent|Fecha|Date):|-{3,}\s*(?:Mensaje original|Original Message)"
    r"|El .{5,120} escribió:|On .{5,120} wrote:)"
)


class ErrorOutlook(RuntimeError):
    pass


def _mapi():
    pythoncom.CoInitialize()  # necesario en cada hilo (Streamlit atiende en hilos)
    try:
        return win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
    except pythoncom.com_error as e:
        raise ErrorOutlook(f"No se pudo abrir Outlook clásico: {e}")


def directorio(nombres: list[str]) -> dict[str, dict]:
    """{cargo, persona} de cada nombre según el directorio de la institución; vacíos si no está. `persona` es su nombre
    oficial: dos formas de escribir a la misma persona lo comparten."""
    ns, r = _mapi(), {}
    for n in nombres:
        try:
            q = ns.CreateRecipient(n)
            u = q.AddressEntry.GetExchangeUser() if q.Resolve() else None
        except pythoncom.com_error:
            u = None
        r[n] = {"cargo": " ".join((u.JobTitle or "").split()) if u else "", "persona": u.Name if u else ""}
    return r


def _utc(t) -> datetime:
    """Outlook entrega hora local etiquetada como UTC: se reinterpreta como local."""
    return datetime(t.year, t.month, t.day, t.hour, t.minute, t.second).astimezone(timezone.utc)


def _cuerpo(texto: str) -> str:
    m = HISTORIAL.search(texto or "")
    if m and m.start() > 0:
        texto = texto[:m.start()]
    return corto(re.sub(r"\n\s*\n+", "\n\n", (texto or "").replace("\r", "")))


def usuario() -> dict:
    u = _mapi().CurrentUser
    try:
        correo = u.AddressEntry.GetExchangeUser().PrimarySmtpAddress
    except (pythoncom.com_error, AttributeError):
        correo = u.Address
    return {"nombre": u.Name, "correo": correo}


def correos(cfg: Config, enviados: bool, desde: datetime) -> list[dict]:
    carpeta = _mapi().GetDefaultFolder(CARPETA_ENVIADOS if enviados else CARPETA_INBOX)
    campo = "SentOn" if enviados else "ReceivedTime"
    tipo = "enviado" if enviados else "correo"
    items = carpeta.Items
    items.Sort(f"[{campo}]", True)
    out = []
    m = items.GetFirst()
    while m is not None:
        if m.Class == CLASE_CORREO:
            fecha = _utc(getattr(m, campo))
            if fecha < desde:
                break  # orden descendente: lo que sigue es más antiguo
            if not excluido(cfg, m.SenderName, m.Subject):
                adjuntos = [m.Attachments.Item(i).FileName for i in range(1, m.Attachments.Count + 1)]
                out.append(item(
                    id=f"{tipo}:{m.EntryID}", tipo=tipo, hilo=f"correo:{m.ConversationID or m.EntryID}",
                    hilo_titulo=m.ConversationTopic or m.Subject, fecha=iso(fecha), de=m.SenderName,
                    para=[p.strip() for p in (m.To or "").split(";") if p.strip()][:5],
                    asunto=m.Subject, texto=_cuerpo(m.Body), enlace=f"outlook:{m.EntryID}",
                    adjuntos=[a for a in adjuntos if not IMAGEN_INCRUSTADA.match(a)],
                    marcado=m.FlagStatus == MARCADO or None,
                    importancia="high" if m.Importance == IMPORTANCIA_ALTA else None,
                ))
        m = items.GetNext()
    return out


def calendario(desde: datetime, hasta: datetime) -> list[dict]:
    items = _mapi().GetDefaultFolder(CARPETA_CALENDARIO).Items
    items.IncludeRecurrences = True
    items.Sort("[Start]")
    locale.setlocale(locale.LC_TIME, "")  # Restrict exige fechas en el formato regional del sistema
    fmt = lambda d: d.astimezone().strftime("%x %H:%M")
    out = []
    for e in items.Restrict(f"[Start] >= '{fmt(desde)}' AND [Start] <= '{fmt(hasta)}'"):
        inicio = _utc(e.Start)
        out.append(item(
            id=f"evento:{e.EntryID}:{iso(inicio)}", tipo="evento", hilo=f"evento:{e.EntryID}",
            hilo_titulo=e.Subject, fecha=iso(inicio), de=e.Organizer, asunto=e.Subject,
            texto=_cuerpo(e.Body), enlace=f"outlook:{e.EntryID}", lugar=e.Location,
        ))
    return out


def abrir(entry_id: str) -> None:
    """Abre el elemento en Outlook (lo usa el botón del dashboard)."""
    _mapi().GetItemFromID(entry_id).Display()
