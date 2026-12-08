// Pantalla del portátil: muestra el estado, controla el avance y los ajustes de la partida.

const URL_UNIRSE = `${location.origin}/jugar`;
const QR = `/qr.svg?data=${encodeURIComponent(URL_UNIRSE)}`;
document.getElementById("qr-lateral").src = QR;
document.getElementById("url-unirse").textContent = URL_UNIRSE;

let estado = null;
const conexion = conectar("/ws/pantalla", null, (datos) => {
  if (datos.tipo === "estado") { estado = datos; actualizarReloj(datos.reloj); pintar(); }
}, (ok) => document.getElementById("conexion").classList.toggle("ok", ok));

const siguiente = () => conexion.enviar({ accion: "siguiente" });
document.getElementById("btn-saltar").onclick = () => conexion.enviar({ accion: "saltar" });
document.getElementById("btn-reiniciar").onclick = () => {
  if (confirm("¿Reiniciar la partida? Los puntos vuelven a cero.")) conexion.enviar({ accion: "reiniciar" });
};
document.getElementById("btn-ajustes").onclick = () => abrirModal();
document.addEventListener("keydown", (e) => {
  if (!document.getElementById("modal").hidden) { if (e.code === "Escape") cerrarModal(); return; }
  if (e.code === "Space" || e.code === "ArrowRight") { e.preventDefault(); siguiente(); }
});

// ---------------------------------------------------------------- ajustes
const ETIQUETAS = {
  tiempo_voto: { titulo: "⏱ Tiempo para votar", valor: (v) => (v ? `${v} s` : "Sin límite") },
  tiempo_debate: { titulo: "🗣️ Tiempo de debate", valor: (v) => (!v ? "Sin límite" : v % 60 ? `${Math.floor(v / 60)}:${v % 60}` : `${v / 60} min`) },
  rondas: { titulo: "🔁 Rondas", valor: (v) => (v ? `${v}` : "∞ Infinitas") },
  picante: { titulo: "🌶️ Picante", valor: (v) => ["", "🌶️ Suave", "🌶️🌶️ Medio", "🌶️🌶️🌶️ Sin filtro"][v] },
  preguntas_ia: { titulo: "✨ Preguntas de la IA", valor: (v) => (v ? "Sí" : "No") },
  clase: { titulo: "📚 Preguntas de clase", valor: (v) => ({ 0: "Nunca", 15: "A veces", 30: "Bastantes", 50: "Muchas" })[v] },
};

function panelAjustes() {
  const a = estado.ajustes;
  const filas = Object.entries(estado.opciones_ajustes).map(([clave, opciones]) => `
    <div class="ajuste">
      <span>${ETIQUETAS[clave].titulo}</span>
      <div class="grupo">${opciones.map((op) => `
        <button class="${a[clave] === op ? "activo" : ""}" data-clave="${clave}" data-valor='${JSON.stringify(op)}'>
          ${esc(ETIQUETAS[clave].valor(op))}</button>`).join("")}
      </div>
    </div>`).join("");
  return `<div class="ajustes"><h3>⚙️ Ajustes de la partida</h3>${filas}
    <p class="suave" style="margin:0;font-size:.85em">Si todos votan antes de tiempo, se pasa sola a la siguiente fase.
    Las preguntas de la IA necesitan la clave de Groq en el .env.</p></div>`;
}

function engancharAjustes(raiz) {
  raiz.querySelectorAll("[data-clave]").forEach((b) => {
    b.onclick = () => conexion.enviar({ accion: "ajustes", valores: { [b.dataset.clave]: JSON.parse(b.dataset.valor) } });
  });
}

function abrirModal() {
  const m = document.getElementById("modal");
  m.hidden = false;
  pintarModal();
  m.onclick = (e) => { if (e.target === m) cerrarModal(); };
}
function cerrarModal() { document.getElementById("modal").hidden = true; }
function pintarModal() {
  const m = document.getElementById("modal");
  if (m.hidden || !estado) return;
  m.innerHTML = panelAjustes();
  m.querySelector(".ajustes").insertAdjacentHTML("beforeend",
    `<div class="controles"><button id="btn-cerrar-modal">Listo</button></div>`);
  document.getElementById("btn-cerrar-modal").onclick = cerrarModal;
  engancharAjustes(m);
}

// ---------------------------------------------------------------- pintar
const BOTON = {
  lobby: "Empezar ▶", voto1: "Revelar votos ▶", revelacion: "Segundo voto ▶",
  voto2: "Ver resultado ▶", resultado: "Continuar ▶", caza: "Desenmascarar ▶",
  desenmascarado: "Siguiente ronda ▶", final: "Nueva partida ▶",
};

function cabecera(r) {
  const total = estado.rondas.total;
  return `<div class="cabecera-escenario">${chipCategoria(r.categoria, r.origen, r.asignatura)}
            <span class="suave">Ronda ${r.numero}${total ? ` de ${total}` : ""}</span>
            <span class="reloj" data-reloj hidden></span></div>`;
}

function pintar() {
  pintarJugadores();
  pintarModal();
  document.getElementById("gato").src = `/static/img/gato_${gatoPara(estado)}.svg`;
  const e = document.getElementById("escenario");
  const r = estado.ronda;
  const f = estado.fase;
  document.getElementById("btn-saltar").disabled = f !== "voto1";

  let html = "";
  if (f === "lobby") {
    html = `
      <h1 class="titulo">¡Suéltala!</h1>
      <div class="lobby">
        <img class="qr-grande" src="${QR}" alt="QR">
        <div>
          <p class="pregunta">Escanead el QR para uniros</p>
          <p class="suave">${esc(URL_UNIRSE)}</p>
          <p class="contador">${estado.jugadores.length} jugador(es) dentro</p>
        </div>
      </div>
      ${panelAjustes()}`;
  } else if (f === "final") {
    html = pintarFinal(estado.final);
  } else if (r) {
    html = `${cabecera(r)}<p class="pregunta">${esc(r.pregunta)}</p>`;

    if (f === "voto1" || f === "voto2") {
      html += opcionesSimples(r.opciones);
      html += `<p class="contador">${f === "voto2" ? "Segundo voto: ¿alguien cambia de opinión?" : "Votad en el móvil"}
               · ${r.votados}/${r.total}</p>`;
    } else if (f === "revelacion") {
      html += opcionesConVotos(r.resultados1);
      html += `<div class="caja">🗣️ ¡Debatid! Empieza hablando la minoría.</div>`;
    } else if (f === "resultado") {
      html += opcionesConVotos(r.resultados2, r.opcion_mayoritaria, r.correcta);
      if (r.cambios && r.cambios.length) {
        html += `<div class="caja">🔄 Cambiaron de opinión: ${r.cambios.map((c) =>
          `<b>${esc(c.nombre)}</b> (${esc(c.de)} → ${esc(c.a)})`).join(", ")}</div>`;
      }
      html += cajaRegla(r);
    } else if (f === "caza") {
      html = `<div class="cabecera-escenario"><span class="reloj" data-reloj hidden></span></div>
              <p class="revelacion-grande">🕵️ ¡Había un infiltrado!</p>
              <p class="pregunta">Alguien defendía algo que no pensaba.<br>Votad en el móvil quién era.</p>
              <p class="contador">${r.sospechas_hechas}/${r.total} han votado</p>`;
    } else if (f === "desenmascarado") {
      html = `<p class="revelacion-grande">Era… <b>${esc(r.infiltrado)}</b></p>
              <p class="pregunta">Tenía que defender «${esc(r.opcion_infiltrado)}».</p>
              <div class="caja">${r.pillado ? "✅ ¡Pillado! Puntos para quien lo señaló."
                                            : "😈 Se ha librado. Puntos para el infiltrado."}</div>
              ${r.sospechas.length ? `<p class="suave">Votos: ${r.sospechas.map((s) =>
                `${esc(s.nombre)} (${s.votos})`).join(" · ")}</p>` : ""}`;
    }
  }
  html += `<div class="controles"><button id="btn-siguiente">${BOTON[f] || "Siguiente ▶"}</button></div>`;
  e.innerHTML = html;
  document.getElementById("btn-siguiente").onclick = siguiente;
  engancharAjustes(e);
  pintarReloj();
}

function pintarFinal(fin) {
  const top = fin.podio.slice(0, 3);
  const orden = [top[1], top[0], top[2]].filter(Boolean);           // 2º · 1º · 3º
  const alturas = { 1: 170, 2: 120, 3: 90 };
  const colores = { 1: "#ffd166", 2: "#cfd6e4", 3: "#e3a36b" };
  const medalla = { 1: "🥇", 2: "🥈", 3: "🥉" };
  const podio = orden.map((p) => `
    <div class="puesto">
      <div class="nombre">${esc(p.nombre)}</div>
      <div class="suave">${p.puntos} pts</div>
      <div class="bloque" style="height:${alturas[p.puesto] || 70}px;background:${colores[p.puesto] || "#555"}">${medalla[p.puesto] || p.puesto}</div>
    </div>`).join("");
  const resto = fin.podio.slice(3).map((p) => `${p.puesto}º ${esc(p.nombre)} (${p.puntos})`).join(" · ");
  const titulos = fin.titulos.map((t) => `
    <div class="titulo-premio"><b>${esc(t.titulo)}</b>${esc(t.nombre)} <span class="suave">· ${esc(t.detalle)}</span></div>`).join("");
  return `<h1 class="titulo">🏆 Fin de la partida</h1>
          <div class="podio">${podio || "<p class='suave'>Nadie ha puntuado</p>"}</div>
          ${resto ? `<p class="suave">${resto}</p>` : ""}
          ${titulos ? `<h3 style="margin:0">Premios especiales</h3><div class="titulos">${titulos}</div>` : ""}`;
}

function opcionesSimples(opciones) {
  return `<div class="opciones">${opciones.map((o, i) => `
    <div class="opcion"><div class="contenido"><span class="letra">${LETRAS[i]}</span>${esc(o)}</div></div>`).join("")}</div>`;
}

function opcionesConVotos(resultados, ganadora = null, correcta = null) {
  const total = resultados.reduce((s, x) => s + x.votos.length, 0) || 1;
  const clase = (x) => (correcta !== null && correcta !== undefined
    ? (x.opcion === correcta ? "correcta" : "")
    : (x.opcion === ganadora ? "ganadora" : ""));
  return `<div class="opciones">${resultados.map((x) => `
    <div class="opcion ${clase(x)}">
      <div class="barra" style="width:${(100 * x.votos.length) / total}%"></div>
      <div class="contenido">
        <span class="letra">${LETRAS[x.opcion]}</span>${esc(x.texto)}
        <span class="nombres">${x.votos.length} · ${x.votos.map(esc).join(", ")}</span>
      </div>
    </div>`).join("")}</div>`;
}

function cajaRegla(r) {
  if (r.regla === "examen") {
    const n = r.acertantes.length;
    return `<div class="caja ia">✅ La correcta era <b>${LETRAS[r.correcta]} · ${esc(r.opciones[r.correcta])}</b><br>
            ${n ? `+1 para: <b>${r.acertantes.map(esc).join(", ")}</b>` : "😬 Nadie ha acertado… ¿estudiamos o qué?"}</div>`;
  }
  if (r.regla === "ia") {
    if (r.ia_pensando) return `<div class="caja ia">🤖 Casi todos pensáis igual… la IA está preparando un contraataque.</div>`;
    const quien = r.defensores && r.defensores.length ? `<br><br>🎤 <b>${r.defensores.map(esc).join(", ")}</b>, te toca.` : "";
    return `<div class="caja ia">🤖 <b>La IA contraataca:</b><br>${esc(r.contraargumento)}${quien}</div>`;
  }
  if (r.regla === "minoria") {
    return `<div class="caja minoria">🎤 Minoría, os toca defenderos: <b>${r.defensores.map(esc).join(", ")}</b></div>`;
  }
  if (r.regla === "dividido") {
    return `<div class="caja">⚔️ Votación muy dividida: que cada grupo defienda su opción.</div>`;
  }
  return `<div class="caja suave">Nadie ha votado.</div>`;
}

function pintarJugadores() {
  const ul = document.getElementById("jugadores");
  ul.innerHTML = estado.jugadores.map((j) => `
    <li data-id="${esc(j.id)}" class="${j.conectado ? "" : "desconectado"}">
      <span>${esc(j.nombre)}</span><span>${j.puntos} pts</span></li>`).join("")
    || `<li class="suave">Nadie todavía</li>`;
  ul.querySelectorAll("li[data-id]").forEach((li) => {
    li.onclick = () => {
      const nombre = li.querySelector("span").textContent;
      if (confirm(`¿Expulsar a ${nombre}?`)) conexion.enviar({ accion: "expulsar", id: li.dataset.id });
    };
  });
}
