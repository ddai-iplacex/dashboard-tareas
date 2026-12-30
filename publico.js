// Página publicada: pide la contraseña, descifra los datos en el navegador y abre la misma interfaz (app.js).
// Con la llave de edición también guarda cambios. Se escriben en una rama aparte del repositorio, de dos formas:
//  - marcas (estados, plazos, casillas), cifradas con la contraseña: las ve de inmediato quien abra la página;
//  - sobres con todo lo cambiado, incluidos los textos, sellados para el PC del dueño: solo él los abre, les quita los
//    nombres de personas y vuelve a publicar.
const LLAVE = "pendientes_llave";       // contraseña ya derivada; dura hasta cerrar la pestaña
const EDICION = "pendientes_edicion";   // llave de edición de GitHub, en este navegador
const LOCALES = "pendientes_cambios";   // cambios hechos aquí que el PC aún no publica: [{op, guardado}]
const API = "https://api.github.com/repos/";
const DIAS_PRONTO = 3;

const bytes = (b64) => Uint8Array.from(atob(b64.replace(/\s/g, "")), (c) => c.charCodeAt(0));
const base64 = (b) => { let s = ""; for (const x of new Uint8Array(b)) s += String.fromCharCode(x); return btoa(s); };
const utf8 = (s) => new TextEncoder().encode(s);
const texto = (b) => new TextDecoder().decode(b);
const azar = (n) => crypto.getRandomValues(new Uint8Array(n));
const hex = (n) => [...azar(n)].map((b) => b.toString(16).padStart(2, "0")).join("");
const leerLocal = (k, defecto) => { try { return JSON.parse(localStorage.getItem(k)) ?? defecto; } catch { return defecto; } };

let llave, base, marcas = [], locales = leerLocal(LOCALES, []), leidas = 0;

// ---------------------------------------------------------------- cifrado
async function derivar(clave, p) {
  const k = await crypto.subtle.importKey("raw", utf8(clave), "PBKDF2", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: bytes(p.sal), iterations: p.iteraciones }, k, 256));
}
const aes = (cruda, uso) => crypto.subtle.importKey("raw", cruda, "AES-GCM", false, [uso]);
/** Falla si la llave no corresponde: AES-GCM comprueba la integridad de los datos. */
async function descifrar(cruda, p) {
  return JSON.parse(texto(await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes(p.iv) }, await aes(cruda, "decrypt"), bytes(p.datos))));
}
async function cifrar(cruda, datos) {
  const iv = azar(12);
  return { iv: base64(iv), datos: base64(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await aes(cruda, "encrypt"), utf8(JSON.stringify(datos)))) };
}
async function sellar(ops) {
  const cruda = azar(32);
  const publica = await crypto.subtle.importKey("spki", bytes(base.edicion.llave), { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
  return { ids: ops.map((o) => o.id), llave: base64(await crypto.subtle.encrypt({ name: "RSA-OAEP" }, publica, cruda)), ...await cifrar(cruda, ops) };
}

// ---------------------------------------------------------------- lectura
async function publicado() {
  const r = await fetch("datos.json", { cache: "no-store" });
  if (r.status === 404) throw new Error("Por ahora no hay nada publicado.");
  if (!r.ok) throw new Error("No se pudo leer la página. Inténtalo de nuevo.");
  return r.json();
}
const cabeceras = (token) => ({ Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", ...(token ? { Authorization: `Bearer ${token}` } : {}) });
/** {archivo, sha} de los cambios guardados. Sin sesión, GitHub limita las consultas: entonces se usa su copia pública. */
async function leerCambios(token) {
  const r = await fetch(`${API}${base.edicion.repositorio}/contents/cambios.json?ref=${base.edicion.rama}`, { cache: "no-store", headers: cabeceras(token) });
  if (r.ok) { const j = await r.json(); return { archivo: JSON.parse(texto(bytes(j.content))), sha: j.sha }; }
  if (token && r.status !== 404) throw new Error(r.status === 401 ? "La llave de edición venció o no es válida." : `GitHub respondió ${r.status}. Inténtalo de nuevo.`);
  if (r.status !== 404) {
    const c = await fetch(`https://raw.githubusercontent.com/${base.edicion.repositorio}/${base.edicion.rama}/cambios.json`, { cache: "no-store" });
    if (c.ok) return { archivo: await c.json() };
  }
  return { archivo: { sobres: [] } };
}
const marcasDe = (archivo) => archivo.marcas ? descifrar(llave, archivo.marcas).catch(() => []) : [];  // de una contraseña anterior: se descartan
async function traerMarcas() {
  leidas = Date.now();
  try { marcas = await marcasDe((await leerCambios(localStorage.getItem(EDICION))).archivo); } catch { /* sin conexión: se ve lo publicado */ }
}

// ---------------------------------------------------------------- aplicar cambios sobre lo publicado
const guardarLocales = () => localStorage.setItem(LOCALES, JSON.stringify(locales));
const abierta = (t) => t.estado === "pendiente" || t.estado === "esperando";
function condicion(t) {
  if (!abierta(t) || t.estado === "esperando") return [t.estado, null];
  if (!t.plazo) return ["sin_plazo", null];
  const dias = Math.round((Date.parse(t.plazo) - Date.parse(base.hoy)) / 864e5);
  return [dias < 0 ? "atrasado" : dias === 0 ? "hoy" : dias <= DIAS_PRONTO ? "pronto" : "a_tiempo", dias];
}
function aplicar(tareas, { t: tid, p: pid, c, f }) {
  const t = tareas.get(tid);
  if (!t) return;
  if (pid) {
    const p = t.pasos.find((x) => x.id === pid);
    if (!p) { if (c.texto) t.pasos.push({ id: pid, texto: c.texto, hecho: false, sugerido: null }); return; }
    for (const k of ["texto", "hecho", "quitado"]) if (k in c) p[k] = c[k];
    if ("rechazar" in c) p.rechazado = c.rechazar;
    return;
  }
  if ("estado" in c) { t.estado = c.estado ?? t.estado_ia; t.estado_manual = c.estado; t.fecha_manual = f; t.revisar = false; }
  if ("posponer_hasta" in c) { t.posponer_hasta = c.posponer_hasta || null; t.pospuesta = (t.posponer_hasta || "") > base.hoy; }
  if (c.agregar_nota) t.nota_usuario = [t.nota_usuario, c.agregar_nota].filter(Boolean).join("\n");
  [t.condicion, t.dias] = condicion(t);
}
/** Lo publicado, más lo guardado por otros y lo cambiado aquí que el PC aún no ha publicado. */
function componer() {
  const d = structuredClone(base), aplicados = new Set(base.edicion.aplicados);
  const ops = new Map([...marcas, ...locales.map((x) => x.op)].map((o) => [o.id, o]));
  const vigentes = [...ops.values()].filter((o) => !aplicados.has(o.id)).sort((a, b) => a.f.localeCompare(b.f));
  if (!vigentes.length) return d;
  const tareas = new Map(d.tareas.map((t) => [t.id, t]));
  for (const o of vigentes) aplicar(tareas, o);
  for (const t of d.tareas) t.pasos = t.pasos.filter((p) => !p.quitado).map((p) => p.rechazado ? { ...p, sugerido: null } : p);
  const abiertas = d.tareas.filter((t) => t.tipo === "tarea" && abierta(t) && !t.pospuesta);
  const quedan = (lista, estado) => lista.map((x) => ({ ...x, ids: x.ids.filter((i) => tareas.get(i)?.estado === estado && !tareas.get(i).pospuesta) })).filter((x) => x.ids.length);
  d.le_debes = quedan(d.le_debes, "pendiente");
  d.te_deben = quedan(d.te_deben, "esperando");
  for (const p of d.proyectos) {
    const suyas = abiertas.filter((t) => t.proyecto === p.nombre), n = (...c) => suyas.filter((t) => c.includes(t.condicion)).length;
    Object.assign(p, { abiertos: suyas.length, atrasado: n("atrasado"), pronto: n("hoy", "pronto"), esperando: n("esperando"),
      consideraciones: d.tareas.filter((t) => t.tipo === "consideracion" && t.proyecto === p.nombre && abierta(t)).length });
  }
  return d;
}

// ---------------------------------------------------------------- edición
/** Recibe las mismas órdenes que la API local y las anota para guardarlas. */
function editar(ruta, cuerpo) {
  const [, t, , p] = ruta.match(/^\/api\/tarea\/([\w-]+)(\/pasos(?:\/([\w-]+))?)?$/) || [];
  if (!t || !edicion.activa) throw new Error("Eso no se puede hacer desde la página.");
  const esPaso = ruta.includes("/pasos"), pid = esPaso ? p || `m-${hex(4)}` : undefined;
  locales.push({ guardado: false, op: { id: hex(8), f: new Date().toISOString().slice(0, 19) + "Z", t, ...(esPaso ? { p: pid } : {}), c: cuerpo } });
  guardarLocales();
  return esPaso ? { id: pid, pasos: componer().tareas.find((x) => x.id === t).pasos } : { ok: true };
}
const conTexto = (o) => "texto" in o.c || "agregar_nota" in o.c;

const edicion = window.edicion = {
  get activa() { return !!localStorage.getItem(EDICION); },
  sinGuardar: () => locales.filter((x) => !x.guardado).length,
  get enlaceLlave() {
    const [dueno, repo] = base.edicion.repositorio.split("/");
    return `https://github.com/settings/personal-access-tokens/new?${new URLSearchParams({ name: "Editar mis pendientes", description: `Guardar cambios desde la pagina. Solo el repositorio ${repo}.`, target_name: dueno, expires_in: "90", contents: "write" })}`;
  },
  get repositorio() { return base.edicion.repositorio.split("/")[1]; },
  async activar(token) {
    const r = await fetch(API + base.edicion.repositorio, { cache: "no-store", headers: cabeceras(token) });
    if (r.status === 404) throw new Error(`No se encontró el repositorio ${this.repositorio}, o la llave no lo incluye.`);
    if (!r.ok) throw new Error(r.status === 401 ? "Esa llave no es válida." : `GitHub respondió ${r.status}. Inténtalo de nuevo.`);
    if (!(await r.json()).permissions?.push) throw new Error("Esa llave solo permite leer. Necesita «Contents: Read and write».");
    localStorage.setItem(EDICION, token);
  },
  salir() { localStorage.removeItem(EDICION); this.descartar(); },
  descartar() { locales = locales.filter((x) => x.guardado); guardarLocales(); },
  async guardar() {
    const token = localStorage.getItem(EDICION), nuevas = locales.filter((x) => !x.guardado), aplicados = new Set(base.edicion.aplicados);
    const sobre = await sellar(nuevas.map((x) => x.op));
    for (let intento = 1; ; intento++) {
      const { archivo, sha } = await leerCambios(token);
      const previas = (await marcasDe(archivo)).filter((o) => !aplicados.has(o.id));
      marcas = [...previas, ...nuevas.map((x) => x.op).filter((o) => !conTexto(o))];
      const contenido = { sobres: [...(archivo.sobres || []).filter((s) => s.ids.some((i) => !aplicados.has(i))), sobre], marcas: await cifrar(llave, marcas) };
      const r = await fetch(`${API}${base.edicion.repositorio}/contents/cambios.json`, {
        method: "PUT", headers: { ...cabeceras(token), "Content-Type": "application/json" },
        body: JSON.stringify({ message: "Cambios desde la página", branch: base.edicion.rama, content: base64(utf8(JSON.stringify(contenido))), ...(sha ? { sha } : {}) }),
      });
      if (r.ok) break;
      if (r.status !== 409 || intento === 3) throw new Error(r.status === 401 || r.status === 403 ? "La llave de edición venció o no permite escribir." : `No se pudo guardar (GitHub respondió ${r.status}). Tus cambios siguen aquí.`);
    }
    for (const x of nuevas) x.guardado = true;
    guardarLocales();
  },
  /** Vuelve a leer lo publicado y lo guardado por otros, como mucho una vez por minuto. */
  async refrescar() {
    if (Date.now() - leidas < 60e3) return;
    base = await descifrar(llave, await publicado());
    limpiar();
    await traerMarcas();
  },
};
function limpiar() {
  const aplicados = new Set(base.edicion.aplicados);
  locales = locales.filter((x) => !aplicados.has(x.op.id));
  guardarLocales();
}

// ---------------------------------------------------------------- entrada
const form = document.querySelector("#entrar"), clave = form.querySelector("input"), boton = form.querySelector("button"), error = form.querySelector("#error");

async function abrir(cruda, p) {
  base = await descifrar(cruda, p);
  llave = cruda;
  sessionStorage.setItem(LLAVE, base64(cruda));
  limpiar();
  await traerMarcas();
  window.publicado = { leer: componer, editar };  // la usa app.js en lugar de la API local
  document.body.className = "publica";
  document.body.replaceChildren(document.querySelector("#app").content.cloneNode(true));
  await import("./app.js");
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  boton.disabled = true;
  error.textContent = "";
  try {
    const p = await publicado();
    await abrir(await derivar(clave.value.trim().toLowerCase(), p), p);
  } catch (err) {
    error.textContent = err.name === "OperationError" ? "Contraseña incorrecta" : err.message;
    boton.disabled = false;
    clave.select();
  }
});

const guardada = sessionStorage.getItem(LLAVE);
if (guardada) publicado().then((p) => abrir(bytes(guardada), p)).catch(() => sessionStorage.removeItem(LLAVE));  // cambió la contraseña: se pide de nuevo
