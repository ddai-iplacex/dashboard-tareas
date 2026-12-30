// Página publicada: pide la contraseña, descifra los datos en el navegador y abre la misma interfaz en solo lectura.
const LLAVE = "pendientes_llave";  // llave ya derivada; dura hasta cerrar la pestaña
const bytes = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
const form = document.querySelector("#entrar"), clave = form.querySelector("input"), boton = form.querySelector("button"), error = form.querySelector("#error");

async function publicado() {
  const r = await fetch("datos.json", { cache: "no-store" });
  if (r.status === 404) throw new Error("Por ahora no hay nada publicado.");
  if (!r.ok) throw new Error("No se pudo leer la página. Inténtalo de nuevo.");
  return r.json();
}
async function derivar(texto, p) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(texto), "PBKDF2", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: bytes(p.sal), iterations: p.iteraciones }, base, 256));
}
/** Falla si la llave no corresponde: AES-GCM comprueba la integridad de los datos. */
async function descifrar(llave, p) {
  const k = await crypto.subtle.importKey("raw", llave, "AES-GCM", false, ["decrypt"]);
  return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes(p.iv) }, k, bytes(p.datos))));
}

async function abrir(llave, p) {
  let datos = await descifrar(llave, p);
  sessionStorage.setItem(LLAVE, btoa(String.fromCharCode(...llave)));
  window.leerPublicado = async () => {  // la usa app.js en lugar de la API local
    if (datos) { const d = datos; datos = null; return d; }
    return descifrar(llave, await publicado());
  };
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
