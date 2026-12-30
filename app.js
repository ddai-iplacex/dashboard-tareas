// Dashboard de pendientes: interfaz sin dependencias sobre la API local (app/servidor.py).
// En la página publicada es la misma: publico.js entrega los datos descifrados y, con la llave de edición, anota los cambios.
const PUBLICA = !!window.publicado;
const edita = () => !PUBLICA || window.edicion.activa;
const LOCAL = "http://localhost:8601/";  // el dashboard en el PC (app/servidor.py): ahí están Tern y omp

const VISTAS = [
  { id: "hoy", nombre: "Hoy" },
  { id: "pendientes", nombre: "Pendientes" },
  { id: "esperando", nombre: "Esperando" },
  { id: "consideraciones", nombre: "Consideraciones" },
  { id: "resueltas", nombre: "Resueltas" },
];
const ICONOS = {
  correo: '<path d="M3.5 6.5h17v11h-17z"/><path d="m4 7 8 6 8-6"/>',
  enviado: '<path d="M20.5 3.5 10 14"/><path d="m20.5 3.5-6.5 17-4-6.5-6.5-4z"/>',
  chat: '<path d="M4 5.5h16v10H9l-5 4z"/>',
  canal: '<path d="M9 4 7 20M17 4l-2 16M4.5 9h15M3.5 15h15"/>',
  evento: '<path d="M4 6h16v14H4z"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
  carpeta: '<path d="M3.5 6.5h6l2 2h9v10h-17z"/>',
  enlace: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v6H4V6h6"/>',
  archivo: '<path d="M6 3.5h8l4 4v13H6z"/><path d="M14 3.5v4h4"/>',
  cerrar: '<path d="m6 6 12 12M18 6 6 18"/>',
  alerta: '<path d="M12 4 2.8 20h18.4z"/><path d="M12 10v4M12 17v.5"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8v.5"/>',
  teams: '<circle cx="9" cy="8" r="3"/><path d="M3.5 19c.5-3.5 2.8-5 5.5-5s5 1.5 5.5 5"/><path d="M16 5.5a2.5 2.5 0 1 1 0 5M17.5 14c1.8.6 2.8 2.2 3 5"/>',
  editar: '<path d="M4 20l1-4.5L16.5 4 20 7.5 8.5 19z"/>',
  abajo: '<path d="m6 9.5 6 6 6-6"/>',
};
const NOMBRE_TIPO = { correo: "Correo", enviado: "Correo enviado", chat: "Chat de Teams", canal: "Canal de Teams", evento: "Calendario" };
const PRIO = { alta: 0, media: 1, baja: 2 };
const ORDEN_COND = { atrasado: 0, hoy: 1, pronto: 2, a_tiempo: 3, sin_plazo: 4, esperando: 5 };

const s = {
  datos: null, vista: "hoy", proyecto: null, busqueda: "", sondeo: null,
  plegados: new Set(JSON.parse(localStorage.getItem("plegados") || "[]")),  // secciones de Hoy que el usuario cerró
  abierto: null,    // id del ítem desplegado
  editando: null,   // id del paso en edición
  exportes: {},     // prompts generados, por id de tarea o "resumen"
  sesionOmp: localStorage.getItem("sesionOmp"),  // última sesión de Tern elegida: "Resolver con omp" va directo a ella
  borradores: {},   // texto sin guardar, por data-foco: sobrevive a cada repintado
};
const $ = (sel) => document.querySelector(sel);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icono = (n) => `<svg aria-hidden="true" viewBox="0 0 24 24">${ICONOS[n] || ICONOS.archivo}</svg>`;
const plural = (n, uno, varios = uno + "s") => `${n} ${n === 1 ? uno : varios}`;

// ---------------------------------------------------------------- fechas y textos
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const fechaCorta = (iso) => { const [, m, d] = iso.slice(0, 10).split("-").map(Number); return `${d} ${MESES[m - 1]}`; };
const fechaLarga = (iso) => { const f = new Date(iso + "T12:00").toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long" }); return f[0].toUpperCase() + f.slice(1); };
function cuando(iso) {
  if (!iso) return "";
  const f = new Date(iso), hoy = new Date();
  const h = f.toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit", hour12: false });
  const dif = Math.round((new Date(hoy.toDateString()) - new Date(f.toDateString())) / 864e5);
  if (dif === 0) return `hoy ${h}`;
  if (dif === 1) return `ayer ${h}`;
  return `${f.getDate()} ${MESES[f.getMonth()]} ${h}`;
}
function plazo(t) {
  if (!t.plazo) return "—";
  if (t.dias === 0) return "Hoy";
  if (t.dias === 1) return "Mañana";
  if (t.dias === -1) return "Ayer";
  return fechaCorta(t.plazo);
}
function estadoTexto(t) {
  switch (t.condicion) {
    case "atrasado": return `Atrasada ${-t.dias} d`;
    case "hoy": return "Vence hoy";
    case "pronto": return t.dias === 1 ? "Vence mañana" : `En ${t.dias} días`;
    case "a_tiempo": return "A tiempo";
    case "sin_plazo": return "Sin plazo";
    case "esperando": return "En espera";
    case "resuelto": return t.tipo === "consideracion" ? "Revisada" : "Resuelta";
    default: return "Descartada";
  }
}
const st = (t) => `<span class="st" data-c="${t.condicion}">${estadoTexto(t)}</span>`;
const folio = (t) => `P-${String(t.folio ?? 0).padStart(3, "0")}`;
const proyectoCorto = (p) => p.replace(/^\d+\.\s*/, "");
const abierta = (t) => t.estado === "pendiente" || t.estado === "esperando";
const hechos = (t) => t.pasos.filter((p) => p.hecho).length;
const completa = (t) => t.pasos.length > 0 && hechos(t) === t.pasos.length;
function proximo(t) {
  if (t.estado === "esperando") return `Esperando a ${t.responsable || "otra persona"}`;
  const p = t.pasos.find((x) => !x.hecho);
  return p ? `Próximo paso: ${p.texto}` : completa(t) ? "Todos los pasos listos: puedes cerrarla" : t.descripcion || "";
}

function md(texto) {
  const lineas = esc(texto).split(/\r?\n/);
  const inline = (l) => l.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>").replace(/(^|\W)\*(\S.*?)\*(?=\W|$)/g, "$1<i>$2</i>");
  let html = "", lista = null;
  const cerrar = () => { if (lista) { html += `</${lista}>`; lista = null; } };
  for (const l of lineas) {
    let m;
    if ((m = l.match(/^(#{2,3})\s+(.*)/))) { cerrar(); html += `<h3>${inline(m[2])}</h3>`; }
    else if ((m = l.match(/^\s*\d+\.\s+(.*)/))) { if (lista !== "ol") { cerrar(); html += "<ol>"; lista = "ol"; } html += `<li>${inline(m[1])}</li>`; }
    else if ((m = l.match(/^\s*[-*]\s+(.*)/))) { if (lista !== "ul") { cerrar(); html += "<ul>"; lista = "ul"; } html += `<li>${inline(m[1])}</li>`; }
    else if (l.trim() === "") cerrar();
    else if (!/^#\s/.test(l)) { cerrar(); html += `<p>${inline(l)}</p>`; }
  }
  cerrar();
  return html;
}

// ---------------------------------------------------------------- API
async function api(ruta, cuerpo) {
  if (PUBLICA) return cuerpo === undefined ? window.publicado.leer() : window.publicado.editar(ruta, cuerpo);
  const r = await fetch(ruta, cuerpo === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo),
  });
  if (r.status === 401) location.replace("/");  // la sesión terminó: vuelve a pedir la contraseña
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `Error ${r.status}`);
  return j;
}

async function cargar(primera = false) {
  s.datos = await api(`/api/estado${primera ? "?visita=1" : ""}`);
  if (s.datos.actualizacion?.corriendo) sondear();
  pintar();
}

// ---------------------------------------------------------------- selección de datos
const tareas = () => s.datos.tareas;
const porId = (id) => tareas().find((t) => t.id === id);
function filtrar(lista) {
  const q = s.busqueda.trim().toLowerCase();
  return lista.filter((t) => (!s.proyecto || t.proyecto === s.proyecto) && (!q ||
    [t.titulo, t.descripcion, t.solicitante, t.responsable, folio(t), ...t.pasos.map((p) => p.texto), ...(t.referencias || []).map((r) => r.nombre)]
      .join(" ").toLowerCase().includes(q)));
}
const ordenPlazo = (a, b) => (ORDEN_COND[a.condicion] - ORDEN_COND[b.condicion]) || ((a.dias ?? 999) - (b.dias ?? 999)) || (PRIO[a.prioridad] - PRIO[b.prioridad]);
const pendientes = () => tareas().filter((t) => t.tipo === "tarea" && t.estado === "pendiente" && !t.pospuesta).sort(ordenPlazo);
const deHoy = () => pendientes().filter((t) => ["atrasado", "hoy", "pronto"].includes(t.condicion) || (t.condicion === "sin_plazo" && t.prioridad === "alta"));
const esperando = () => tareas().filter((t) => t.tipo === "tarea" && t.estado === "esperando" && !t.pospuesta)
  .sort((a, b) => (a.ultima_actividad || "").localeCompare(b.ultima_actividad || ""));
const consideraciones = () => tareas().filter((t) => t.tipo === "consideracion" && abierta(t))
  .sort((a, b) => (b.ultima_actividad || "").localeCompare(a.ultima_actividad || ""));
const cierre = (t) => t.fecha_manual || t.actualizado || "";
const resueltas = () => tareas().filter((t) => !abierta(t)).sort((a, b) => cierre(b).localeCompare(cierre(a)));
const DE_VISTA = { hoy: deHoy, pendientes, esperando, consideraciones, resueltas };

// ---------------------------------------------------------------- pintado
/** Repinta sin perder el foco ni el cursor del elemento con el mismo data-foco. */
function conFoco(pintado) {
  const a = document.activeElement, clave = a?.dataset?.foco, cursor = clave ? a.selectionStart : null;
  pintado();
  if (!clave) return;
  const n = document.querySelector(`[data-foco="${CSS.escape(clave)}"]`);
  n?.focus({ preventScroll: true });
  if (n && cursor != null) n.setSelectionRange(cursor, cursor);
}
const repintar = () => conFoco(() => { if (PUBLICA) pintarBarra(); pintarRiel(); pintarPrincipal(); });
function pintar() {
  conFoco(() => {
    pintarBarra();
    pintarRiel();
    pintarPrincipal();
    $("#lateral").innerHTML = lateral();
  });
}

function pintarBarra() {
  const d = s.datos, a = d.actualizacion;
  if (PUBLICA) {
    const n = window.edicion.sinGuardar();
    $("#estado-sync").textContent = `Actualizado ${cuando(d.publicado)}${edita() ? "" : " · solo lectura"}`;
    $("#edicion").innerHTML = !edita() ? '<button class="btn" data-acc="editar">Editar</button>'
      : `<button class="btn btn-quieto" data-acc="${n ? "descartar-cambios" : "salir-edicion"}">${n ? "Descartar cambios" : "Salir de edición"}</button>
        <button class="btn btn-azul" data-acc="guardar-cambios" ${n ? "" : "disabled"}>${n ? `Guardar ${plural(n, "cambio")}` : "Guardar cambios"}</button>`;
    return;
  }
  const sync = $("#estado-sync"), btn = $("#actualizar");
  btn.disabled = a.corriendo;
  btn.textContent = a.corriendo ? "Actualizando…" : "Actualizar";
  $("#progreso").hidden = !a.corriendo;
  if (a.corriendo) {
    const ultima = [...a.lineas].reverse().find((l) => l.trim()) || "Iniciando…";
    sync.textContent = ultima.trim();
  } else sync.textContent = d.sync.fin ? `Actualizado ${cuando(d.sync.fin)}` : "Aún no se ha actualizado";
  const avisos = [];
  if (!d.teams_conectado) avisos.push(`<button class="aviso" data-acc="teams">${icono("teams")}Conectar Teams</button>`);
  const errs = Object.keys(d.sync.errores || {}).length;
  if (errs && !a.corriendo) avisos.push(`<button class="aviso" data-acc="errores" aria-expanded="false">${icono("alerta")}${plural(errs, "problema")} al actualizar</button>`);
  if (!a.corriendo && a.codigo) avisos.push(`<button class="aviso" data-acc="log" aria-expanded="false">${icono("alerta")}La actualización falló</button>`);
  $("#avisos").innerHTML = avisos.join("");
}

function pintarRiel() {
  const n = (total, alerta) => `<span class="n${alerta ? " alerta" : ""}">${total}</span>`;
  $("#vistas").innerHTML = VISTAS.map((v) => {
    const l = DE_VISTA[v.id]();
    return `<li><a href="#${v.id}" data-vista="${v.id}" ${s.vista === v.id && !s.proyecto ? 'aria-current="page"' : ""}>${v.nombre}${n(l.length, v.id === "hoy" && l.some((t) => t.condicion === "atrasado"))}</a></li>`;
  }).join("");
  $("#proyectos-nav").innerHTML = s.datos.proyectos.filter((p) => p.abiertos || p.consideraciones).map((p) =>
    `<li><a href="#pendientes" data-proyecto="${esc(p.nombre)}" ${s.proyecto === p.nombre ? 'aria-current="page"' : ""}>${esc(proyectoCorto(p.nombre))}${n(p.abiertos, p.atrasado)}</a></li>`).join("");
}

/** Un cuadro por paso, como los del isotipo: lleno, por confirmar o vacío. */
function avance(t) {
  if (!t.pasos.length) return '<span class="avance"><span>Sin pasos</span></span>';
  const cuadros = t.pasos.map((p) => `<i data-p="${estadoPaso(p)}"></i>`).join("");
  const dudas = t.pasos.filter((p) => estadoPaso(p) === "parte").length;
  return `<span class="avance"><span class="cuadros" aria-hidden="true">${cuadros}</span><span>${hechos(t)} de ${t.pasos.length}<span class="sr"> pasos listos${dudas ? `, ${dudas} por confirmar` : ""}</span></span></span>`;
}
const estadoPaso = (p) => p.hecho ? "si" : p.sugerido ? "parte" : "no";

const titulo = (t, detalle) => `<span class="tit"><b>${esc(t.titulo)}${s.datos.llegadas.includes(t.id) ? ' <span class="nuevo">Nuevo</span>' : ""}${t.privada ? ' <span class="nuevo">Privada</span>' : ""}</b><small><span class="folio">${folio(t)}</span> · ${esc(detalle)}</small></span>`;
const LISTAS = {
  tarea: {
    cab: ["Plazo", "Pendiente", "Avance", "Estado"],
    celdas: (t) => `<span class="c1" data-c="${t.condicion}">${plazo(t)}</span>${titulo(t, proximo(t))}${avance(t)}<span class="c4">${st(t)}</span>`,
  },
  espera: {
    cab: ["Desde", "Pendiente", "Avance", "Proyecto"],
    celdas: (t) => `<span class="c1">${t.ultima_actividad ? fechaCorta(new Date(t.ultima_actividad).toLocaleDateString("sv")) : "—"}</span>${titulo(t, proximo(t))}${avance(t)}<span class="c4">${esc(proyectoCorto(t.proyecto))}</span>`,
  },
  consideracion: {
    cab: ["Revisada", "Consideración", "Fecha"],
    celdas: (t) => `${titulo(t, t.descripcion || "")}<span class="c4">${esc(cuando(t.ultima_actividad))}</span>`,
  },
  cerrada: {
    cab: ["Cerrada", "Pendiente y cómo se resolvió", "Avance", "Estado"],
    celdas: (t) => `<span class="c1">${fechaCorta(new Date(cierre(t)).toLocaleDateString("sv"))}</span>${titulo(t, t.resolucion || (t.estado_manual ? "La cerraste tú" : ""))}${hechos(t) ? avance(t) : '<span class="avance"></span>'}<span class="c4">${st(t)}</span>`,
  },
};
const tipoLista = (t) => !abierta(t) ? "cerrada" : t.tipo === "consideracion" ? "consideracion" : t.estado === "esperando" ? "espera" : "tarea";

function lista(ts, tipo) {
  const { cab } = LISTAS[tipo];
  return `<div class="tabla ${tipo}"><div class="cab" aria-hidden="true">${cab.map((c) => `<span>${c}</span>`).join("")}</div>${ts.map(item).join("")}</div>`;
}
function item(t) {
  const des = s.abierto === t.id, tipo = tipoLista(t);
  return `<article class="item ${tipo}${des ? " abierto" : ""}" data-item="${t.id}">
    ${tipo === "consideracion" ? `<label class="revisada"><input type="checkbox" data-revisada="${t.id}" data-foco="revisada-${t.id}" aria-label="Revisada: ${esc(t.titulo)}" ${edita() ? "" : "disabled"}></label>` : ""}
    <button class="fila" data-id="${t.id}" data-foco="fila-${t.id}" aria-expanded="${des}">${LISTAS[tipo].celdas(t)}<span class="chev">${icono("abajo")}</span></button>
    ${des ? panel(t) : ""}</article>`;
}
const leyenda = '<p class="ley"><span><i data-p="si"></i>Hecho</span><span><i data-p="parte"></i>Parece hecho, por confirmar</span><span><i data-p="no"></i>Falta</span></p>';

function filtroActivo() {
  const chip = (texto, acc, nombre) => `<span class="chip">${esc(texto)}<button data-acc="${acc}" aria-label="Quitar filtro ${nombre}">${icono("cerrar")}</button></span>`;
  return (s.proyecto ? chip(proyectoCorto(s.proyecto), "quitar-proyecto", "de proyecto") : "") + (s.busqueda ? chip(`“${s.busqueda}”`, "quitar-busqueda", "de búsqueda") : "");
}
const cabeza = (h1, bajada) => `<div class="cabeza"><div><h1>${esc(h1)}</h1><p>${bajada}</p></div>${filtroActivo()}</div>`;
const vacio = (h2, p) => `<div class="vacio-grande"><h2>${h2}</h2><p>${p}</p></div>`;
const porProyecto = (ts, tipo) => [...new Set(ts.map((t) => t.proyecto))].map((p) => {
  const g = ts.filter((t) => t.proyecto === p);
  return `<h2 class="grupo"><span>${esc(proyectoCorto(p))}</span><span>${g.length}</span></h2>${lista(g, tipo)}`;
}).join("");

const VISTA = {
  hoy() {
    const ts = filtrar(deHoy()), atr = ts.filter((t) => t.condicion === "atrasado").length;
    const total = ts.reduce((n, t) => n + t.pasos.length, 0), listos = ts.reduce((n, t) => n + hechos(t), 0);
    const sig = filtrar(pendientes()).find((t) => t.condicion === "a_tiempo");
    return cabeza("Hoy", `${fechaLarga(s.datos.hoy)} · ${plural(ts.length, "pendiente")} para hoy y los próximos 3 días${atr ? `, <b class="atr">${plural(atr, "atrasada")}</b>` : ""}${total ? ` · ${listos} de ${total} pasos listos` : ""}`)
      + relato()
      + (ts.length ? lista(ts, "tarea") + leyenda : vacio("Nada vence hoy", sig ? `Lo próximo: ${esc(sig.titulo)}, ${fechaCorta(sig.plazo)}.` : "No hay plazos próximos."))
      + cambios()
      + (s.datos.plan ? `<details class="plan" data-seccion="plan" ${s.plegados.has("plan") ? "" : "open"}><summary><h2>Plan sugerido para hoy</h2><small>La IA lo rehace en cada actualización</small></summary><div class="md">${md(s.datos.plan)}</div></details>` : "");
  },
  pendientes() {
    if (s.busqueda.trim()) {
      const res = filtrar(tareas()).sort((a, b) => (abierta(b) - abierta(a)) || ordenPlazo(a, b));
      const grupos = [["tarea", "Pendientes"], ["espera", "Esperando"], ["consideracion", "Consideraciones"], ["cerrada", "Resueltas"]]
        .map(([tipo, nombre]) => [tipo, nombre, res.filter((t) => tipoLista(t) === tipo)]).filter(([, , g]) => g.length);
      return cabeza("Resultados", `${plural(res.length, "coincidencia")} en pendientes, esperas, consideraciones y resueltas`)
        + (grupos.map(([tipo, nombre, g]) => `<h2 class="grupo"><span>${nombre}</span><span>${g.length}</span></h2>${lista(g, tipo)}`).join("")
          || vacio("Sin resultados", "Prueba con el nombre de una persona, un folio (P-014), un paso o parte del título."));
    }
    const ts = filtrar(pendientes()), posp = tareas().filter((t) => t.tipo === "tarea" && t.pospuesta && abierta(t)).length;
    return cabeza(s.proyecto ? proyectoCorto(s.proyecto) : "Pendientes", `${plural(ts.length, "abierto")}, por plazo${posp ? ` · ${plural(posp, "pospuesto")} hasta su fecha` : ""}`)
      + (!ts.length ? vacio("Nada pendiente aquí", s.proyecto ? "Prueba quitando el filtro." : "Cuando llegue un pedido nuevo aparecerá en esta lista.")
        : (s.proyecto ? lista(ts, "tarea") : porProyecto(ts, "tarea")) + leyenda);
  },
  esperando() {
    const ts = filtrar(esperando());
    return cabeza("Esperando a otros", "Lo que pediste y sigue sin respuesta, lo más antiguo primero.")
      + (ts.length ? lista(ts, "espera") + leyenda : vacio("No esperas nada de nadie", "Cuando pidas algo por correo o Teams y no te respondan, aparecerá aquí."));
  },
  consideraciones() {
    const ts = filtrar(consideraciones());
    return cabeza("Consideraciones", "Decisiones, criterios y datos que conviene recordar. Al marcarlas como revisadas pasan a Resueltas.")
      + (ts.length ? porProyecto(ts, "consideracion") : vacio("Sin consideraciones por revisar", "Aquí aparecen cambios de criterio, definiciones y decisiones detectadas en tus conversaciones."));
  },
  resueltas() {
    const ts = filtrar(resueltas());
    return cabeza("Resueltas", "Qué se cerró, cómo y con qué evidencia. Puedes reabrir cualquiera.")
      + (ts.length ? lista(ts, "cerrada") : vacio("Aún no hay resueltas", "Lo que cierres, o lo que la IA vea resuelto en tus mensajes, quedará aquí con su evidencia."));
  },
};
function pintarPrincipal() {
  $("#principal").innerHTML = s.datos.tareas.length ? VISTA[s.vista]()
    : vacio("Todavía no hay pendientes", "Presiona <b>Actualizar</b> para leer tu correo, calendario y Teams. La primera vez revisa 30 días y tarda unos 20 minutos; las siguientes, mucho menos.");
}

/** Resumen narrado que abre Hoy. Cada folio citado lleva a su tarea. */
function relato() {
  const r = s.datos.relato;
  if (!r) return "";
  const porFolio = new Map(tareas().map((t) => [folio(t), t]));
  // El paréntesis y la puntuación van con el folio: no se separan al cortar la línea.
  const texto = (x) => esc(x).replace(/(\(?)(P-\d+)(\)?[.,;:]?)/g, (todo, antes, f, despues) => porFolio.has(f)
    ? `<span class="cita">${antes}<button data-abrir="${porFolio.get(f).id}" title="${esc(porFolio.get(f).titulo)}">${f}</button>${despues}</span>` : todo);
  const acto = (nombre, x) => `<section><h3>${nombre}</h3><p>${texto(x)}</p></section>`;
  return `<details class="relato" data-seccion="relato" ${s.plegados.has("relato") ? "" : "open"}><summary><h2>${esc(r.titular)}</h2><span class="chev">${icono("abajo")}</span></summary>
    ${acto("Lo realizado", r.realizado)}${acto("Lo que sigue", r.por_realizar)}${acto("Lo pendiente", r.pendiente)}
    <div class="relato-pie"><small>Escrito por la IA ${esc(cuando(r.fecha))}. Se reescribe al actualizar.</small>${botonOmp("resumen", "btn btn-sm")}</div>
    ${cajaOmp("resumen")}</details>`;
}

function cambios() {
  const d = s.datos, desde = d.visita_anterior ? cuando(d.visita_anterior) : "";
  const caja = (h2, ids, nada) => {
    const ts = ids.map(porId).filter(Boolean);
    const li = ts.slice(0, 6).map((t) => `<li><button data-abrir="${t.id}"><span>${esc(t.titulo)}</span><em>${t.tipo === "consideracion" ? "Consideración" : esc(NOMBRE_TIPO[t.origen?.at(-1)?.tipo] || "")}</em></button></li>`).join("");
    return `<section><h2>${h2} <span>${ts.length}</span></h2>${li ? `<ul>${li}</ul>` : `<p>${nada}</p>`}</section>`;
  };
  return `<div class="cambios">${caja("Nuevo", d.llegadas, "Nada nuevo desde tu última visita.")}${caja("Cerrado", d.salidas, "Nada se cerró desde tu última visita.")}
    ${desde ? `<small>Desde tu última visita, ${esc(desde)}</small>` : ""}</div>`;
}

function lateral() {
  const d = s.datos;
  const quien = (x, vista, detalle, c, texto) => `<button class="quien" data-persona="${esc(x.nombre)}" data-ir="${vista}"><span><b>${esc(x.nombre[0].toUpperCase() + x.nombre.slice(1))}</b><small>${detalle}</small></span><span class="st" data-c="${c}">${texto}</span></button>`;
  const debes = d.le_debes.slice(0, 6).map((x) => quien(x, "pendientes", plural(x.ids.length, "pendiente"),
    x.dias === null ? "sin_plazo" : x.dias < 0 ? "atrasado" : x.dias <= 3 ? "pronto" : "a_tiempo",
    x.dias === null ? "Sin plazo" : x.dias < 0 ? `${-x.dias} d de atraso` : x.dias === 0 ? "Hoy" : x.dias === 1 ? "Mañana" : `En ${x.dias} d`)).join("");
  const deben = d.te_deben.slice(0, 6).map((x) => {
    const dias = x.desde ? Math.max(0, Math.round((Date.now() - new Date(x.desde)) / 864e5)) : null;
    return quien(x, "esperando", plural(x.ids.length, "pedido"), "esperando", dias === null ? "—" : dias === 0 ? "Hoy" : `Hace ${dias} d`);
  }).join("");
  const proys = d.proyectos.filter((p) => p.abiertos).map((p) => {
    const resto = p.abiertos - p.atrasado - p.pronto - p.esperando;
    const seg = (n, c) => n ? `<i data-c="${c}" style="flex:${n}"></i>` : "";
    return `<button class="proy" data-proyecto="${esc(p.nombre)}"><span><b>${esc(proyectoCorto(p.nombre))}</b><small>${plural(p.abiertos, "abierto")}</small></span>
      <span class="barra-p">${seg(p.atrasado, "atrasado")}${seg(p.pronto, "pronto")}${seg(p.esperando, "esperando")}${seg(resto, "a_tiempo")}</span><span class="sr">${p.atrasado} con atraso, ${p.pronto} vencen pronto, ${p.esperando} en espera, ${resto} a tiempo o sin plazo</span></button>`;
  }).join("");
  return `<h2 class="rotulo">Le debes respuesta a</h2>${debes || "<p>No le debes respuesta a nadie.</p>"}
    <h2 class="rotulo">Te deben respuesta</h2>${deben || "<p>Nadie te debe respuesta.</p>"}
    <h2 class="rotulo">Proyectos</h2>${proys}
    <p class="ley"><span><i data-c="atrasado"></i>Con atraso</span><span><i data-c="pronto"></i>Vence pronto</span><span><i data-c="esperando"></i>En espera</span><span><i data-c="a_tiempo"></i>A tiempo o sin plazo</span></p>`;
}

// ---------------------------------------------------------------- ítem desplegado
function abrirFuente(r) {
  if ((r.enlace || "").startsWith("outlook:")) return `<button class="btn btn-sm" data-outlook="${esc(r.enlace.slice(8))}">${icono("correo")}Abrir en Outlook</button>`;
  return r.enlace ? `<a class="btn btn-sm" href="${esc(r.enlace)}" target="_blank" rel="noopener">${icono("enlace")}Abrir en Teams</a>` : "";
}
const fuente = (r) => `<li>${icono(r.tipo)}<div><b>${esc(r.titulo || NOMBRE_TIPO[r.tipo] || r.tipo)}</b>
  <small>${esc(NOMBRE_TIPO[r.tipo] || "")}${r.de ? " · " + esc(r.de) : ""} · ${esc(cuando(r.fecha))}</small>${r.descripcion ? `<p>${esc(r.descripcion)}</p>` : ""}${abrirFuente(r)}</div></li>`;
function referencia(r) {
  const acc = r.clase === "url" ? `<a class="btn btn-sm" href="${esc(r.ubicacion)}" target="_blank" rel="noopener">${icono("enlace")}Abrir</a>`
    : r.clase === "local" ? `<button class="btn btn-sm" data-carpeta="${esc(r.ubicacion)}">${icono("carpeta")}Abrir</button>` : "";
  const meta = r.clase === "url" ? "" : r.ubicacion && r.ubicacion !== r.nombre ? r.ubicacion : "Adjunto o mencionado en el mensaje";
  return `<li>${icono(r.clase === "local" ? "carpeta" : "archivo")}<div><b>${esc(r.nombre)}</b>${meta ? `<small>${esc(meta)}</small>` : ""}${acc}</div></li>`;
}

function paso(p, editable) {
  if (s.editando === p.id) return `<li class="paso"><form class="en-linea" data-editar="${p.id}">
    <input data-foco="editar-${p.id}" aria-label="Editar paso" maxlength="300" value="${esc(s.borradores[`editar-${p.id}`] ?? p.texto)}">
    <button class="btn btn-sm">Guardar</button><button class="btn btn-sm btn-quieto" type="button" data-acc="cancelar-edicion">Cancelar</button></form></li>`;
  const duda = editable && estadoPaso(p) === "parte";
  return `<li class="paso" data-p="${estadoPaso(p)}">
    <label><input type="checkbox" data-paso="${p.id}" data-foco="paso-${p.id}" ${p.hecho ? "checked" : ""} ${editable ? "" : "disabled"}><span>${esc(p.texto)}</span></label>
    ${editable ? `<span class="paso-acc">${p.oculto ? "" : `<button data-editar-paso="${p.id}" aria-label="Editar paso: ${esc(p.texto)}" title="Editar">${icono("editar")}</button>`}<button data-quitar-paso="${p.id}" aria-label="Quitar paso: ${esc(p.texto)}" title="Quitar">${icono("cerrar")}</button></span>` : ""}
    ${duda ? `<div class="duda"><p><b>Parece hecho.</b> ${esc(p.sugerido.descripcion || "")} <small>${esc(NOMBRE_TIPO[p.sugerido.tipo] || "")} · ${esc(cuando(p.sugerido.fecha))}</small></p>
      <button class="btn btn-sm" data-confirmar="${p.id}">Sí, está hecho</button><button class="btn btn-sm" data-rechazar="${p.id}">No, falta</button>${abrirFuente(p.sugerido)}</div>` : ""}</li>`;
}
function checklist(t) {
  const editable = abierta(t) && edita();
  if (!abierta(t) && !hechos(t)) return "";  // la cerró la IA o tú sin marcar pasos: mostrarlos vacíos confunde
  return `<h3 class="rotulo">Checklist${t.pasos.length ? ` · ${hechos(t)} de ${t.pasos.length}` : ""}</h3>
    ${t.pasos.length ? `<ul class="checklist">${t.pasos.map((p) => paso(p, editable)).join("")}</ul>` : "<p>Aún sin pasos. Agrega el primero, o la IA los propondrá en la próxima actualización.</p>"}
    ${editable ? `<form class="en-linea" data-agregar="${t.id}"><input data-foco="nuevo-${t.id}" aria-label="Agregar un paso" placeholder="Agregar un paso" maxlength="300" value="${esc(s.borradores[`nuevo-${t.id}`] ?? "")}"><button class="btn btn-sm">Agregar</button></form>` : ""}
    ${editable && completa(t) ? '<div class="completa" role="status"><p><b>Todos los pasos están listos.</b> ¿Cerramos la tarea?</p><button class="btn btn-navy" data-estado="resuelto">Cerrar tarea</button></div>' : ""}`;
}

/** En la página publicada abre esta misma tarea en el dashboard del PC. */
const botonOmp = (id, clase = "btn") => PUBLICA ? `<a class="${clase}" href="${LOCAL}#omp=${id}" target="_blank" rel="noopener" data-omp-local="${id}">Resolver con omp</a>`
  : `<button class="${clase}" data-exportar="${id}">Resolver con omp</button>`;
/** Prompt listo: a qué sesión de omp enviarlo, o copiarlo. */
function cajaOmp(id) {
  if (PUBLICA) return s.ompLocal !== id ? "" : `<div class="export"><p role="status"><b>Se abrió en el dashboard de este equipo.</b> Elige ahí la sesión y presiona «Enviar a omp». Si no cargó, abre primero el dashboard: omp solo funciona en el computador donde lo tienes instalado.${window.edicion.sinGuardar() ? " Tienes cambios sin guardar: omp aún no los ve." : ""}</p></div>`;
  const ex = s.exportes[id];
  if (!ex) return "";
  const opciones = ex.sesiones.map((x) => `<option value="${x.id}" ${x.motivo ? "disabled" : ""} ${x.id === ex.destino ? "selected" : ""}>${esc([x.titulo.slice(0, 60), x.carpeta.slice(0, 40), x.modelo].filter(Boolean).join(" · "))}${x.motivo ? ` (${esc(x.motivo)})` : ""}</option>`).join("");
  return `<div class="export" data-caja="${id}">
    <p role="status">${ex.enviado ? `<b>Enviado a «${esc(ex.enviado)}».</b> Sigue la conversación en Tern.` : `<b>Prompt listo para omp.</b> ${id === "resumen" ? "Incluye el resumen y todas las tareas abiertas con su checklist." : "Incluye el checklist, los mensajes de origen y las rutas."}`}</p>
    <label for="destino-${id}">${ex.enviado ? "Enviar también a" : "Enviar a"}</label>
    <select id="destino-${id}" data-foco="destino-${id}" data-destino="${id}">${opciones}<option value="nueva" ${ex.destino === "nueva" ? "selected" : ""}>Sesión nueva en Tern</option></select>
    <button class="btn btn-navy" data-enviar="${id}">Enviar a omp</button>
    <small>Envía a sesiones de Tern libres y con modelo de Anthropic. Si dejaste un texto a medio escribir en la sesión, se enviará junto con el prompt.</small>
    <button class="btn btn-sm" data-copiar="prompt">Copiar prompt</button><button class="btn btn-sm" data-copiar="comando">Copiar comando</button><button class="btn btn-sm" data-ver-md="${id}">Ver el .md</button></div>`;
}

function panel(t) {
  const consid = t.tipo === "consideracion", ab = abierta(t);
  const tu = (n) => (!n || n.toLowerCase() === "yo" || n === s.datos.yo) ? "Tú" : n;
  const meta = [["Pide", t.solicitante && tu(t.solicitante)], ["Responsable", tu(t.responsable)], ["Plazo", t.plazo && fechaCorta(t.plazo)],
    ["Pospuesta hasta", t.pospuesta && fechaCorta(t.posponer_hasta)], ["Proyecto", proyectoCorto(t.proyecto)], ["Prioridad", t.prioridad]]
    .filter(([, v]) => v).map(([k, v]) => `<span>${k}: <b>${esc(v)}</b></span>`).join("");
  const resolver = `<span class="sep"></span>${PUBLICA ? "" : `<button class="btn" data-privada="${t.id}" aria-pressed="${!!t.privada}" title="Las privadas no salen en la página web, el resumen ni el plan">${t.privada ? "Quitar privada" : "Hacer privada"}</button>`}${botonOmp(t.id)}`;
  const cierreTxt = ab ? "" : t.resolucion || (t.estado_manual ? `La cerraste tú, ${cuando(t.fecha_manual)}.` : "");
  return `<div class="panel">
    ${t.revisar ? `<p class="aviso-revisar">${icono("info")}<span>Hubo actividad nueva después de tu último cambio y la IA ahora la ve como <b>${esc(t.estado_ia)}</b>. Revisa los mensajes y decide.</span></p>` : ""}
    <div class="columnas"><div>
      <p>${esc(t.descripcion || "")}</p>
      <p class="meta">${meta}</p>
      ${cierreTxt ? `<h3 class="rotulo">Cómo se resolvió</h3><p>${esc(cierreTxt)}</p>` : ""}
      ${consid ? (ab && t.pasos.length ? `<h3 class="rotulo">Cómo aplicarla</h3><ul class="md">${t.pasos.map((p) => `<li>${esc(p.texto)}</li>`).join("")}</ul>` : "") : checklist(t)}
      ${PUBLICA && t.nota_usuario ? `<h3 class="rotulo">Mi nota</h3><p class="texto-nota">${esc(t.nota_usuario)}</p>` : ""}
      ${PUBLICA ? (edita() ? `<h3 class="rotulo"><label for="nota">Agregar a mi nota</label></h3>
      <form class="nota" data-nota="${t.id}"><textarea id="nota" data-foco="nota-${t.id}" rows="2" placeholder="Se suma a lo que ya anotaste.">${esc(s.borradores[`nota-${t.id}`] ?? "")}</textarea><button class="btn btn-sm">Agregar</button></form>` : "")
        : `<h3 class="rotulo"><label for="nota">Mi nota</label></h3>
      <form class="nota" data-nota="${t.id}"><textarea id="nota" data-foco="nota-${t.id}" rows="2" placeholder="Qué hiciste, qué falta, a quién le preguntaste. La IA la lee al actualizar.">${esc(s.borradores[`nota-${t.id}`] ?? t.nota_usuario ?? "")}</textarea><button class="btn btn-sm">Guardar nota</button></form>`}
    </div><div class="fuentes">
      ${t.evidencia?.length ? `<h3 class="rotulo">Evidencia</h3><ul>${t.evidencia.map(fuente).join("")}</ul>` : ""}
      <h3 class="rotulo">Dónde está la información</h3>${t.origen?.length ? `<ul>${[...t.origen].reverse().map(fuente).join("")}</ul>` : "<p>Sin mensajes vinculados.</p>"}
      ${t.referencias?.length ? `<h3 class="rotulo">Archivos y documentos</h3><ul>${t.referencias.map(referencia).join("")}</ul>` : ""}
    </div></div>
    ${cajaOmp(t.id)}
    ${!edita() ? (ab ? `<div class="pie">${resolver}</div>` : "") : `<div class="pie">${!ab ? '<button class="btn" data-estado="pendiente">Reabrir</button>'
      : consid ? '<button class="btn" data-estado="resuelto">Marcar revisada</button>' + resolver
        : `${completa(t) ? "" : '<button class="btn" data-estado="resuelto">Cerrar tarea</button>'}
        ${t.estado === "esperando" ? '<button class="btn" data-estado="pendiente">Ya me respondieron</button>' : '<button class="btn" data-estado="esperando">Esperando a otro</button>'}
        <button class="btn" data-estado="descartado">Descartar</button>
        <label>Posponer hasta <input type="date" id="posponer" min="${new Date(Date.now() + 864e5).toLocaleDateString("sv")}" value="${esc(t.posponer_hasta || "")}"></label>
        ${resolver}`}</div>`}
  </div>`;
}

// ---------------------------------------------------------------- acciones
let temporizadorToast;
function avisar(texto, deshacer) {
  const el = $("#toast");
  el.innerHTML = `<span>${esc(texto)}</span>${deshacer ? '<button data-acc="deshacer">Deshacer</button>' : ""}`;
  el.hidden = false;
  el._deshacer = deshacer;
  clearTimeout(temporizadorToast);
  temporizadorToast = setTimeout(() => { el.hidden = true; }, deshacer ? 7000 : 4000);
}

async function cambiarEstado(id, estado) {
  const t = porId(id), previo = t.estado_manual ?? null, consid = t.tipo === "consideracion";
  await api(`/api/tarea/${id}`, { estado });
  if (s.abierto === id) s.abierto = null;
  await cargar();
  avisar(`${folio(t)} ${{ resuelto: consid ? "revisada" : "cerrada", esperando: "en espera", descartado: "descartada", pendiente: "de vuelta en pendientes" }[estado]}`,
    async () => { await api(`/api/tarea/${id}`, { estado: previo }); await cargar(); });
}

async function cambiarPaso(tid, pid, orden) {
  try {
    const r = await api(`/api/tarea/${tid}/pasos${pid ? `/${pid}` : ""}`, orden);
    porId(tid).pasos = r.pasos;
  } finally { repintar(); }  // si falló, la casilla vuelve a su estado real
}

/** Prepara el prompt. Si ya elegiste una sesión de Tern y sigue disponible, lo lleva directo a ella; sin `directo`, solo lo deja listo. */
async function resolverConOmp(id, directo = true) {
  const ex = await api(`/api/exportar/${id}`, {});
  const libres = ex.sesiones.filter((x) => !x.motivo);
  const elegida = libres.find((x) => x.id === s.sesionOmp);
  s.exportes[id] = { ...ex, destino: (elegida || libres[0])?.id || "nueva" };
  try { if (elegida && directo) await enviarAOmp(id); }
  finally {  // si no se pudo enviar, el panel queda para elegir otra sesión o copiar el prompt
    repintar();
    document.querySelector(`[data-caja="${id}"]`)?.scrollIntoView({ block: "nearest" });
  }
}
async function enviarAOmp(id) {
  const ex = s.exportes[id];
  ex.enviado = (await api(`/api/exportar/${id}`, { sesion: ex.destino })).enviado;
  if (ex.destino !== "nueva") localStorage.setItem("sesionOmp", s.sesionOmp = ex.destino);
  repintar();
  avisar(`Enviado a ${ex.enviado}`);
}

/** Llegada desde «Resolver con omp» de la página publicada (#omp=id). Nunca envía solo: cualquier sitio puede abrir este enlace. */
async function llegarDeLaPagina() {
  const id = location.hash.match(/^#omp=([\w-]+)$/)?.[1];
  if (!id || PUBLICA) return;
  if (id === "resumen") { s.plegados.delete("relato"); irA("hoy"); }
  else {
    irA("hoy");
    if (!porId(id)) return avisar("Esa tarea no está en el dashboard de este equipo");
    abrir(id);
  }
  await resolverConOmp(id, false);
}

/** Pide la llave que permite guardar cambios desde la página publicada. */
function pintarLlave(estado = "") {
  $("#llave").innerHTML = `<h2 id="llave-titulo">Editar desde la página</h2>
    <p>La contraseña permite mirar. Para modificar hace falta una llave de edición, que se activa una vez en cada navegador.</p>
    <form class="en-linea" data-llave><input type="password" aria-label="Llave de edición" placeholder="Pega aquí la llave: github_pat_…" autocomplete="off" required><button class="btn btn-navy">Activar</button></form>
    <p role="status">${esc(estado)}</p>
    <h3 class="rotulo">Si aún no tienes una</h3>
    <ol class="md"><li><a href="${esc(window.edicion.enlaceLlave)}" target="_blank" rel="noopener">Crea la llave en GitHub</a>: el formulario se abre casi completo.</li>
      <li>En <b>Repository access</b>, elige <b>Only select repositories</b> y marca <b>${esc(window.edicion.repositorio)}</b>.</li>
      <li>Presiona <b>Generate token</b>, copia la llave y pégala aquí.</li></ol>
    <p>Queda guardada en este navegador y permite modificar todo el repositorio: no la actives en un equipo compartido.</p>
    <div class="pie"><button class="btn btn-quieto" type="button" data-acc="cerrar-llave">Cerrar</button></div>`;
}

/** Panel de la página web publicada: qué sale, dónde está y con qué contraseña. */
function pintarPagina(p, estado = "", ocupado = false) {
  const n = `${plural(p.tareas, "tarea abierta", "tareas abiertas")}, ${plural(p.consideraciones, "consideración", "consideraciones")} y ${plural(p.cerradas, "cerrada")}`;
  $("#pagina").innerHTML = `<h2 id="pagina-titulo">Página web</h2>
    <p>${p.activa ? `<b>Publicada ${esc(cuando(p.fecha))}.</b> Se actualiza cuando presionas Actualizar y cuando llegan cambios hechos en ella.` : "<b>Sin publicar.</b> Es este mismo dashboard, para abrirlo desde cualquier parte."}</p>
    <dl><dt>Dirección</dt><dd><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.url)}</a><button class="btn btn-sm" data-copiar-texto="${esc(p.url)}">Copiar</button></dd>
      <dt><label for="clave-pagina">Contraseña</label></dt><dd><input id="clave-pagina" value="${esc(p.clave || "")}" autocomplete="off" spellcheck="false"></dd></dl>
    <h3 class="rotulo">Qué sale</h3>
    <p>${p.error ? `<b class="atr">${esc(p.error)}</b>` : `${n}.`} ${p.privadas ? `${plural(p.privadas, "privada")} no ${p.privadas === 1 ? "sale" : "salen"}.` : "No has marcado ninguna como privada: hazlo con «Hacer privada» al desplegarla."}${p.sensibles.length ? ` Quedan fuera por tener información sensible de una persona: ${p.sensibles.join(", ")}.` : ""}</p>
    <p>Sale todo su contenido: resumen, plan, checklist, notas, fuentes y archivos. Las personas aparecen por su cargo; se ocultan correos, teléfonos, RUT y enlaces a chats.</p>
    ${p.sin_cargo.length ? `<details ${s.cargosAbiertos ? "open" : ""}><summary>${plural(p.sin_cargo.length, "persona")} sin cargo en el directorio</summary>
      <p>En la página aparecen como «una persona». Escribe su cargo si quieres que se muestre.</p>
      <form class="cargos" data-cargos>${p.sin_cargo.map((n, i) => `<label for="cargo-${i}">${esc(n)}</label><input id="cargo-${i}" data-nombre="${esc(n)}" maxlength="80" autocomplete="off">`).join("")}<button class="btn btn-sm">Guardar cargos</button></form></details>` : ""}
    <h3 class="rotulo">Cambios hechos en la página</h3>
    <p>${p.edicion.error ? `No se pudieron leer: ${esc(p.edicion.error)}` : p.edicion.recibido ? `Los últimos llegaron ${esc(cuando(p.edicion.recibido))}.` : "Aún no llega ninguno."} Este equipo los recibe cada minuto mientras el dashboard esté abierto.</p>
    <h3 class="rotulo">Cómo se protege</h3>
    <p>Los datos van cifrados con la contraseña. Si es fácil de adivinar, trata la página como pública: comparte solo lo que podría ver cualquiera.</p>
    <div class="pie"><button class="btn btn-navy" data-pagina="publicar">${p.activa ? "Publicar ahora" : "Publicar"}</button>${p.activa ? '<button class="btn" data-pagina="retirar">Dejar de publicar</button>' : ""}<span class="sep"></span><button class="btn btn-quieto" data-acc="cerrar-pagina">Cerrar</button></div>
    <p role="status">${esc(estado)}</p>`;
  $("#pagina").querySelectorAll("[data-pagina]").forEach((b) => { b.disabled = ocupado || (!!p.error && b.dataset.pagina !== "retirar"); });
}
async function cambiarPagina(accion) {
  const escrita = $("#clave-pagina").value.trim().toLowerCase();
  const orden = accion === "publicar" && escrita !== s.pagina.clave ? { accion, clave: escrita } : { accion };
  pintarPagina({ ...s.pagina, clave: escrita }, accion === "retirar" ? "Retirando la página…" : "Revisando la privacidad y publicando…", true);
  let estado;
  try {
    s.pagina = await api("/api/publicacion", orden);
    estado = accion === "retirar" ? "Página retirada." : "Publicada. GitHub tarda cerca de un minuto en mostrarla.";
  } catch (err) { estado = err.message; }
  pintarPagina(s.pagina, estado);
}

async function actualizar() {
  $("#actualizar").disabled = true;  // respuesta inmediata mientras el servidor arranca el proceso
  await api("/api/actualizar", {});
  await cargar();
}
function sondear() {
  if (s.sondeo) return;
  s.sondeo = setInterval(async () => {
    const a = await api("/api/actualizacion");
    s.datos.actualizacion = a;
    if (a.corriendo) return pintarBarra();
    clearInterval(s.sondeo); s.sondeo = null;
    await cargar();
    avisar(a.codigo === 0 ? "Actualización terminada" : "La actualización terminó con problemas");
  }, 1200);
}

function irA(vista, { proyecto = null, busqueda = "" } = {}) {
  s.vista = vista; s.proyecto = proyecto; s.busqueda = busqueda; s.abierto = null; s.editando = null;
  $("#buscar").value = busqueda;
  if (location.hash.slice(1) !== vista) history.replaceState(null, "", "#" + vista);
  repintar();
  $("#principal").scrollTop = 0;
}

function desplegar(id) {
  s.abierto = id; s.editando = null;
  repintar();
  const el = document.querySelector(`[data-item="${id}"]`);
  if (!el) return;
  const c = $("#principal"), r = el.getBoundingClientRect(), v = c.getBoundingClientRect();
  if (r.top < v.top) c.scrollTop += r.top - v.top - 13;
  else if (r.bottom > v.bottom) c.scrollTop += Math.min(r.bottom - v.bottom, r.top - v.top) - 13;
}
/** Abre un ítem desde fuera de su lista: va a la vista donde está, o lo busca por folio si está pospuesto. */
function abrir(id) {
  if (!DE_VISTA[s.vista]().some((t) => t.id === id)) {
    const v = VISTAS.find((x) => DE_VISTA[x.id]().some((t) => t.id === id));
    if (v) irA(v.id); else irA("pendientes", { busqueda: folio(porId(id)) });
  }
  desplegar(id);
  document.querySelector(`.fila[data-id="${id}"]`)?.focus({ preventScroll: true });
}

const ACCIONES = {
  "quitar-proyecto": () => irA(s.vista, { busqueda: s.busqueda }),
  "quitar-busqueda": () => irA(s.vista, { proyecto: s.proyecto }),
  "cancelar-edicion": () => { delete s.borradores[`editar-${s.editando}`]; s.editando = null; repintar(); },
  teams: async () => { await api("/api/abrir", { tipo: "reconectar_teams" }); avisar("Se abrió Chrome: inicia sesión en Teams y luego actualiza."); },
  errores: (b) => mostrarErrores(b, "Problemas en la última actualización", Object.entries(s.datos.sync.errores).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")),
  log: (b) => mostrarErrores(b, "Últimas líneas de la actualización", `<dd>${s.datos.actualizacion.lineas.slice(-12).map(esc).join("<br>")}</dd>`),
  pagina: async () => { s.pagina = await api("/api/publicacion"); pintarPagina(s.pagina); $("#pagina").showModal(); },
  "cerrar-pagina": () => $("#pagina").close(),
  editar: () => { pintarLlave(); $("#llave").showModal(); },
  "cerrar-llave": () => $("#llave").close(),
  "salir-edicion": async () => { window.edicion.salir(); await cargar(); },
  "descartar-cambios": async () => { window.edicion.descartar(); await cargar(); avisar("Cambios descartados"); },
  "guardar-cambios": async (b) => {
    b.disabled = true; b.textContent = "Guardando…";
    try { await window.edicion.guardar(); avisar("Guardado. Las notas y los pasos nuevos los verán los demás cuando tu PC los reciba."); }
    finally { await cargar(); }
  },
  deshacer: async () => { $("#toast").hidden = true; await $("#toast")._deshacer?.(); },
};
const conAviso = (fn) => async (e) => { try { await fn(e); } catch (err) { avisar(err.message); } };

document.addEventListener("click", conAviso(async (e) => {
  const b = e.target.closest("button, a");
  if (!b) return;
  const d = b.dataset, tid = s.abierto;
  if (d.vista) { e.preventDefault(); irA(d.vista); }
  else if (d.proyecto) { e.preventDefault(); irA("pendientes", { proyecto: d.proyecto }); }
  else if (d.persona) irA("pendientes", { busqueda: d.persona });
  else if (d.abrir) abrir(d.abrir);
  else if (d.id) { if (s.abierto === d.id) { s.abierto = null; repintar(); } else desplegar(d.id); }
  else if (d.estado) await cambiarEstado(tid, d.estado);
  else if (d.confirmar) await cambiarPaso(tid, d.confirmar, { hecho: true });
  else if (d.rechazar) { await cambiarPaso(tid, d.rechazar, { rechazar: true }); avisar("Sigue pendiente", () => cambiarPaso(tid, d.rechazar, { rechazar: false })); }
  else if (d.editarPaso) { s.editando = d.editarPaso; repintar(); document.querySelector(`[data-foco="editar-${d.editarPaso}"]`).select(); }
  else if (d.quitarPaso) { await cambiarPaso(tid, d.quitarPaso, { quitado: true }); avisar("Paso quitado", () => cambiarPaso(tid, d.quitarPaso, { quitado: false })); }
  else if (d.outlook) { await api("/api/abrir", { tipo: "outlook", valor: d.outlook }); avisar("Abriendo en Outlook…"); }
  else if (d.carpeta) { await api("/api/abrir", { tipo: "carpeta", valor: d.carpeta }); avisar("Abriendo en el Explorador…"); }
  else if (d.ompLocal) { s.ompLocal = d.ompLocal; setTimeout(repintar); }  // después de que el navegador siga el enlace
  else if (d.exportar || d.enviar) {
    b.disabled = true;  // Tern tarda un momento: evita enviar dos veces
    try { await (d.exportar ? resolverConOmp(d.exportar) : enviarAOmp(d.enviar)); } finally { b.disabled = false; }
  }
  else if (d.copiar) { await navigator.clipboard.writeText(s.exportes[b.closest("[data-caja]").dataset.caja][d.copiar]); avisar(d.copiar === "prompt" ? "Prompt copiado: pégalo donde quieras" : "Comando copiado"); }
  else if (d.copiarTexto) { await navigator.clipboard.writeText(d.copiarTexto); $("#pagina [role=status]").textContent = "Copiado."; }
  else if (d.pagina) await cambiarPagina(d.pagina);
  else if (d.privada) {
    const t = porId(d.privada), marcar = !t.privada;
    await api(`/api/tarea/${t.id}`, { privada: marcar });
    await cargar();
    avisar(`${folio(t)} ${marcar ? "es privada: no saldrá en la página web" : "ya no es privada"}`);
  }
  else if (d.verMd) await api("/api/abrir", { tipo: "archivo_md", valor: s.exportes[d.verMd].ruta });
  else if (b.id === "actualizar") await actualizar();
  else if (d.acc) await ACCIONES[d.acc](b);
}));

document.addEventListener("change", conAviso(async ({ target: el }) => {
  const tid = s.abierto;
  if (el.dataset.paso) await cambiarPaso(tid, el.dataset.paso, { hecho: el.checked });
  else if (el.dataset.revisada) await cambiarEstado(el.dataset.revisada, "resuelto");
  else if (el.dataset.destino) s.exportes[el.dataset.destino].destino = el.value;
  else if (el.id === "posponer" && el.value) {
    await api(`/api/tarea/${tid}`, { posponer_hasta: el.value });
    s.abierto = null;
    await cargar();
    avisar(`Pospuesta hasta el ${fechaCorta(el.value)}`, async () => { await api(`/api/tarea/${tid}`, { posponer_hasta: "" }); await cargar(); });
  }
}));

document.addEventListener("submit", conAviso(async (e) => {
  e.preventDefault();
  if ("llave" in e.target.dataset) {
    try { await window.edicion.activar(e.target.querySelector("input").value.trim()); } catch (err) { pintarLlave(err.message); return; }
    $("#llave").close();
    await cargar();
    avisar("Edición activada en este navegador");
    return;
  }
  if ("cargos" in e.target.dataset) {
    const cargos = Object.fromEntries([...e.target.querySelectorAll("input")].filter((i) => i.value.trim()).map((i) => [i.dataset.nombre, i.value.trim()]));
    s.cargosAbiertos = true;
    s.pagina = await api("/api/publicacion", { accion: "cargos", cargos });
    pintarPagina(s.pagina, "Cargos guardados. Se verán al publicar.");
    return;
  }
  const { agregar, editar, nota } = e.target.dataset, tid = s.abierto;
  const campo = e.target.querySelector("input, textarea"), clave = campo.dataset.foco, texto = campo.value.trim();
  if (nota && PUBLICA) {
    if (!texto) return;
    delete s.borradores[clave];
    await api(`/api/tarea/${nota}`, { agregar_nota: texto });
    await cargar();
  } else if (nota) {
    await api(`/api/tarea/${nota}`, { nota: texto });
    porId(nota).nota_usuario = texto;
    delete s.borradores[clave];
    avisar("Nota guardada");
  } else if (texto) {
    delete s.borradores[clave];
    s.editando = null;
    if (agregar) { campo.value = ""; await cambiarPaso(tid, null, { texto }); }
    else { await cambiarPaso(tid, editar, { texto }); document.querySelector(`[data-foco="paso-${editar}"]`)?.focus(); }
  }
}));

function mostrarErrores(boton, h3, cuerpo) {
  const estaba = boton.getAttribute("aria-expanded") === "true";
  cerrarErrores();
  if (estaba) return;
  boton.setAttribute("aria-expanded", "true");
  $(".barra").insertAdjacentHTML("beforeend", `<div class="errores"><h3>${h3}</h3><dl>${cuerpo}</dl></div>`);
}
function cerrarErrores() {
  document.querySelector(".errores")?.remove();
  document.querySelectorAll(".aviso[aria-expanded]").forEach((b) => b.setAttribute("aria-expanded", "false"));
}

document.addEventListener("input", ({ target: el }) => {
  if (el.id === "buscar") {
    if (el.value && s.vista !== "pendientes") return irA("pendientes", { busqueda: el.value });
    s.busqueda = el.value; s.abierto = null;
    repintar();
  } else if (el.dataset.foco && el.type !== "checkbox") s.borradores[el.dataset.foco] = el.value;
});
document.addEventListener("toggle", ({ target: el }) => {
  if (!el.dataset?.seccion) return;
  s.plegados[el.open ? "delete" : "add"](el.dataset.seccion);
  localStorage.setItem("plegados", JSON.stringify([...s.plegados]));
}, true);

document.addEventListener("keydown", (e) => {
  if ($("dialog[open]")) return;  // el diálogo maneja sus teclas
  const a = document.activeElement, escribiendo = a?.matches?.("input:not([type=checkbox]), textarea");
  if (e.key === "Escape") {
    cerrarErrores();
    if (s.editando) { const id = s.editando; ACCIONES["cancelar-edicion"](); document.querySelector(`[data-foco="paso-${id}"]`)?.focus(); }
    else if (escribiendo) a.blur();
    else if (s.abierto) { const id = s.abierto; s.abierto = null; repintar(); document.querySelector(`.fila[data-id="${id}"]`)?.focus(); }
    return;
  }
  if (escribiendo || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "/") { e.preventDefault(); $("#buscar").focus(); }
  if (e.key === "j" || e.key === "k") {
    const filas = [...document.querySelectorAll(".fila")];
    const i = filas.indexOf(a?.closest?.(".item")?.querySelector(".fila"));
    filas[i === -1 ? 0 : Math.min(filas.length - 1, Math.max(0, i + (e.key === "j" ? 1 : -1)))]?.focus();
  }
});

window.addEventListener("hashchange", () => {
  const v = location.hash.slice(1);
  if (VISTAS.some((x) => x.id === v) && v !== s.vista) irA(v);
});
document.addEventListener("visibilitychange", async () => {
  if (document.hidden || !s.datos || s.datos.actualizacion?.corriendo) return;
  try { if (PUBLICA) await window.edicion.refrescar(); await cargar(); } catch { /* sin conexión: queda lo que ya se ve */ }
});

const inicial = location.hash.slice(1);
if (VISTAS.some((x) => x.id === inicial)) s.vista = inicial;
cargar(true).then(() => llegarDeLaPagina().catch((err) => avisar(err.message)), (err) => { $("#principal").innerHTML = vacio("No se pudo cargar", `${esc(err.message)}. Cierra y vuelve a abrir el dashboard.`); });
