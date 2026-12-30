"""Lectura de Teams web con un perfil de Chrome propio de la app.

Inicias sesión una vez (iniciar_sesion_teams.bat); después la app abre Chrome oculto y lee las
conversaciones que Teams sincroniza en el almacenamiento local del navegador (IndexedDB).
No usa tokens ni APIs: solo lo que el propio Teams ya descargó en tu equipo."""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import win32api
from playwright.sync_api import Error as ErrorPlaywright
from playwright.sync_api import sync_playwright

from comun import DATOS, Config, corto, excluido, iso, item, texto_html

PERFIL = DATOS / "perfil_teams"
URL = "https://teams.cloud.microsoft/"
LISTO = '[data-tid="app-bar-chat"], button[aria-label*="Chat"]'
ESPERA_SINCRONIZACION = 20  # segundos para que Teams traiga lo nuevo tras cargar
TIPOS_TEXTO = ("RichText/Html", "Text", "RichText")
CHROME = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
          Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")]

LEER = """async (desde) => {
  const nombres = (await indexedDB.databases()).map(d => d.name);
  const abrir = n => new Promise((ok, ko) => { const q = indexedDB.open(n); q.onsuccess = () => ok(q.result); q.onerror = () => ko(q.error); });
  const todo = async (prefijo, store) => {
    const n = nombres.find(x => x.startsWith(prefijo));
    if (!n) return [];
    const db = await abrir(n);
    const v = await new Promise((ok, ko) => { const q = db.transaction(store).objectStore(store).getAll(); q.onsuccess = () => ok(q.result); q.onerror = () => ko(q.error); });
    db.close(); return v;
  };
  const yo = (nombres.map(n => n.match(/:8:orgid:([0-9a-f-]{36}):/)).find(Boolean) || [])[1];
  const convs = (await todo('Teams:conversation-manager:', 'conversations')).map(c => ({
    id: c.id, tipo: c.type,
    titulo: (c.chatTitle && (c.chatTitle.longTitle || c.chatTitle.shortTitle)) || (c.threadProperties && c.threadProperties.topic) || '',
  }));
  const msgs = [];
  for (const rc of await todo('Teams:replychain-manager:', 'replychains-2'))
    for (const m of Object.values(rc.messageMap || {}))
      if (Number(m.originalArrivalTime) >= desde)
        msgs.push({id: m.id, conv: m.conversationId || rc.conversationId, cadena: rc.replyChainId,
                   t: Number(m.originalArrivalTime), de: m.imDisplayName, autor: m.creator, tipo: m.messageType,
                   html: m.content, archivos: m.properties && m.properties.files,
                   importancia: m.properties && m.properties.importance, borrado: !!(m.properties && m.properties.deletetime)});
  return {yo: yo ? '8:orgid:' + yo : null, convs, msgs};
}"""


class ErrorTeams(RuntimeError):
    pass


def _user_agent() -> str:
    """Chrome oculto se anuncia como HeadlessChrome y Teams no carga: se usa el agente del Chrome instalado."""
    exe = next((p for p in CHROME if p.is_file()), None)
    if not exe:
        raise ErrorTeams("No se encontró Google Chrome instalado.")
    mayor = win32api.HIWORD(win32api.GetFileVersionInfo(str(exe), "\\")["FileVersionMS"])
    return (f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{mayor}.0.0.0 Safari/537.36")


def sesion_iniciada() -> bool:
    return PERFIL.is_dir()


def iniciar_sesion() -> int:
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, channel="chrome", headless=False, viewport=None)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL)
        print("Inicia sesión en la ventana de Chrome. Se cerrará sola cuando cargue Teams (máx. 10 min).", flush=True)
        try:
            page.wait_for_selector(LISTO, timeout=600_000)
        except ErrorPlaywright:
            print("No se detectó Teams cargado.", flush=True)
            return 1
        time.sleep(ESPERA_SINCRONIZACION)  # primera sincronización de conversaciones
        ctx.close()
    print("Sesión de Teams guardada.", flush=True)
    return 0


def _archivos(raw) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    return [f.get("fileName") or f.get("title") or "" for f in raw or [] if isinstance(f, dict)]


def mensajes(cfg: Config, desde: datetime, yo: dict) -> list[dict]:
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PERFIL, channel="chrome", headless=True,
                                                   user_agent=_user_agent(), viewport={"width": 1400, "height": 900})
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(URL)
            try:
                page.wait_for_selector(LISTO, timeout=120_000)
            except ErrorPlaywright:
                if "login" in page.url:
                    raise ErrorTeams("La sesión de Teams expiró: ejecuta iniciar_sesion_teams.bat.")
                raise ErrorTeams("Teams web no terminó de cargar en 2 minutos.")
            time.sleep(ESPERA_SINCRONIZACION)
            datos = page.evaluate(LEER, int(desde.timestamp() * 1000))
        finally:
            ctx.close()

    convs = {c["id"]: c for c in datos["convs"]}
    out = []
    for m in datos["msgs"]:
        conv = convs.get(m["conv"], {"tipo": "Chat", "titulo": ""})
        if m["tipo"] not in TIPOS_TEXTO or m["borrado"]:
            continue
        canal = conv["tipo"] in ("Space", "Thread", "Topic", "Conversation")
        if canal and not cfg.incluir_canales:
            continue
        texto = corto(texto_html(m["html"] or ""))
        de = yo["nombre"] if m["autor"] == datos["yo"] else (m["de"] or "")
        if not texto or excluido(cfg, de, ""):
            continue
        titulo = conv["titulo"] or ("Notas personales" if conv["tipo"] == "StreamOfNotes" else "Chat de Teams")
        if conv["tipo"] == "Meeting":
            titulo = f"Chat de reunión: {titulo}"
        enlace = f"https://teams.microsoft.com/l/message/{quote(m['conv'], safe='')}/{m['id']}"
        if not canal:
            enlace += "?context=" + quote('{"contextType":"chat"}')
        out.append(item(
            id=f"{'canal' if canal else 'chat'}:{m['conv']}:{m['id']}", tipo="canal" if canal else "chat",
            hilo=f"canal:{m['conv']}:{m['cadena']}" if canal else f"chat:{m['conv']}", hilo_titulo=titulo,
            fecha=iso(datetime.fromtimestamp(m["t"] / 1000).astimezone()), de=de, texto=texto, enlace=enlace,
            adjuntos=_archivos(m["archivos"]),
            importancia="high" if m["importancia"] in ("high", "urgent") else None,
        ))
    return out
