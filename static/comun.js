// Utilidades compartidas por pantalla.js y jugar.js

const CATEGORIAS = {
  hipotetica: { emoji: "🌀", nombre: "Hipotética", color: "#7c5cff" },
  incomoda: { emoji: "🔥", nombre: "Incómoda", color: "#ff5c5c" },
  polemica: { emoji: "⚖️", nombre: "Polémica", color: "#ffb020" },
  existencial: { emoji: "🧠", nombre: "Existencial", color: "#2ec4b6" },
  quien: { emoji: "👉", nombre: "¿Quién es más probable?", color: "#ff7ac6" },
  general: { emoji: "💬", nombre: "Pregunta", color: "#8a8a8a" },
};

const LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

function esc(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function chipCategoria(cat) {
  const c = CATEGORIAS[cat] || CATEGORIAS.general;
  return `<span class="chip" style="background:${c.color}">${c.emoji} ${esc(c.nombre)}</span>`;
}

/**
 * Abre un WebSocket que se reconecta solo si se cae.
 * alAbrir(ws) se llama en cada (re)conexión; alMensaje(datos) con cada mensaje.
 */
function conectar(ruta, alAbrir, alMensaje, alEstado) {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  let ws;
  function abrir() {
    ws = new WebSocket(`${proto}://${location.host}${ruta}`);
    ws.onopen = () => { alEstado && alEstado(true); alAbrir && alAbrir(ws); };
    ws.onmessage = (e) => alMensaje(JSON.parse(e.data));
    ws.onclose = () => { alEstado && alEstado(false); setTimeout(abrir, 1500); };
  }
  abrir();
  return { enviar: (obj) => ws && ws.readyState === 1 && ws.send(JSON.stringify(obj)) };
}
