// Utilidades compartidas por pantalla.js y jugar.js

const CATEGORIAS = {
  hipotetica: { emoji: "🌀", nombre: "Hipotética", color: "#7c5cff" },
  dilema: { emoji: "🤔", nombre: "¿Qué prefieres?", color: "#4ea8ff" },
  incomoda: { emoji: "🔥", nombre: "Incómoda", color: "#ff5c5c" },
  amor: { emoji: "💘", nombre: "Amor y ligues", color: "#ff9ec7" },
  polemica: { emoji: "⚖️", nombre: "Polémica", color: "#ffb020" },
  existencial: { emoji: "🧠", nombre: "Existencial", color: "#2ec4b6" },
  uni: { emoji: "🎓", nombre: "Vida uni", color: "#9be564" },
  quien: { emoji: "👉", nombre: "¿Quién es más probable?", color: "#ff7ac6" },
  examen: { emoji: "📚", nombre: "Pregunta de clase", color: "#c3a6ff" },
  general: { emoji: "💬", nombre: "Pregunta", color: "#8a8a8a" },
};

const LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

function esc(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function chipCategoria(cat, origen, asignatura) {
  const c = CATEGORIAS[cat] || CATEGORIAS.general;
  const ia = origen === "ia" ? ` <span class="chip" style="background:#e9e4ff">✨ IA</span>` : "";
  const nombre = asignatura ? `${c.nombre} · ${asignatura}` : c.nombre;
  return `<span class="chip" style="background:${c.color}">${c.emoji} ${esc(nombre)}</span>${ia}`;
}

// Qué gato sale en cada momento (static/img/gato_*.svg)
function gatoPara(estado) {
  const f = estado.fase;
  const r = estado.ronda || {};
  if (f === "lobby") return "hola";
  if (f === "voto1" || f === "voto2") return "pensando";
  if (f === "revelacion") return "sorpresa";
  if (f === "resultado") return { ia: "robot", minoria: "micro", examen: "corona" }[r.regla] || "sorpresa";
  if (f === "caza" || f === "desenmascarado") return "espia";
  if (f === "final") return "corona";
  return "dormido";
}

// ---------- Reloj: el servidor manda cuándo acaba la fase; aquí solo se pinta la cuenta atrás.
let _relojFin = null;
let _relojDesfase = 0;   // diferencia entre el reloj del servidor y el del dispositivo

function actualizarReloj(reloj) {
  _relojFin = reloj && reloj.fin_ms ? reloj.fin_ms : null;
  _relojDesfase = reloj ? reloj.ahora_ms - Date.now() : 0;
  pintarReloj();
}

function segundosRestantes() {
  if (!_relojFin) return null;
  return Math.max(0, Math.ceil((_relojFin - (Date.now() + _relojDesfase)) / 1000));
}

function pintarReloj() {
  const s = segundosRestantes();
  document.querySelectorAll("[data-reloj]").forEach((el) => {
    if (s === null) { el.hidden = true; return; }
    el.hidden = false;
    el.textContent = `⏱ ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    el.classList.toggle("urgente", s <= 5);
  });
}
setInterval(pintarReloj, 250);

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
