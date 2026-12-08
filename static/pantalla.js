// Pantalla del portátil: muestra el estado y controla el avance de la partida.

const URL_UNIRSE = `${location.origin}/jugar`;
const QR = `/qr.svg?data=${encodeURIComponent(URL_UNIRSE)}`;
document.getElementById("qr-lateral").src = QR;
document.getElementById("url-unirse").textContent = URL_UNIRSE;

let estado = null;
const conexion = conectar("/ws/pantalla", null, (datos) => {
  if (datos.tipo === "estado") { estado = datos; pintar(); }
}, (ok) => document.getElementById("conexion").classList.toggle("ok", ok));

const siguiente = () => conexion.enviar({ accion: "siguiente" });
document.getElementById("btn-saltar").onclick = () => conexion.enviar({ accion: "saltar" });
document.getElementById("btn-reiniciar").onclick = () => {
  if (confirm("¿Reiniciar la partida? Los puntos vuelven a cero.")) conexion.enviar({ accion: "reiniciar" });
};
document.addEventListener("keydown", (e) => {
  if (e.code === "Space" || e.code === "ArrowRight") { e.preventDefault(); siguiente(); }
});

// Texto del botón principal según la fase
const BOTON = {
  lobby: "Empezar ▶", voto1: "Revelar votos ▶", revelacion: "Segundo voto ▶",
  voto2: "Ver resultado ▶", resultado: "Continuar ▶", caza: "Desenmascarar ▶",
  desenmascarado: "Siguiente ronda ▶",
};

function pintar() {
  pintarJugadores();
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
      </div>`;
  } else if (r) {
    html = `<div>${chipCategoria(r.categoria)} <span class="suave">Ronda ${r.numero}</span></div>
            <p class="pregunta">${esc(r.pregunta)}</p>`;

    if (f === "voto1" || f === "voto2") {
      html += opcionesSimples(r.opciones);
      html += `<p class="contador">${f === "voto2" ? "Segundo voto: ¿alguien cambia de opinión?" : "Votad en el móvil"}
               · ${r.votados}/${r.total}</p>`;
    } else if (f === "revelacion") {
      html += opcionesConVotos(r.resultados1);
      html += `<div class="caja">🗣️ ¡Debatid! Empieza hablando la minoría.</div>`;
    } else if (f === "resultado") {
      html += opcionesConVotos(r.resultados2, r.opcion_mayoritaria);
      if (r.cambios && r.cambios.length) {
        html += `<div class="caja">🔄 Cambiaron de opinión: ${r.cambios.map((c) =>
          `<b>${esc(c.nombre)}</b> (${esc(c.de)} → ${esc(c.a)})`).join(", ")}</div>`;
      }
      html += cajaRegla(r);
    } else if (f === "caza") {
      html = `<p class="revelacion-grande">🕵️ ¡Había un infiltrado!</p>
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
}

function opcionesSimples(opciones) {
  return `<div class="opciones">${opciones.map((o, i) => `
    <div class="opcion"><div class="contenido"><span class="letra">${LETRAS[i]}</span>${esc(o)}</div></div>`).join("")}</div>`;
}

function opcionesConVotos(resultados, ganadora = null) {
  const total = resultados.reduce((s, x) => s + x.votos.length, 0) || 1;
  return `<div class="opciones">${resultados.map((x) => `
    <div class="opcion ${x.opcion === ganadora ? "ganadora" : ""}">
      <div class="barra" style="width:${(100 * x.votos.length) / total}%"></div>
      <div class="contenido">
        <span class="letra">${LETRAS[x.opcion]}</span>${esc(x.texto)}
        <span class="nombres">${x.votos.length} · ${x.votos.map(esc).join(", ")}</span>
      </div>
    </div>`).join("")}</div>`;
}

function cajaRegla(r) {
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
