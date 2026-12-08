// Página del móvil: unirse, votar y señalar al infiltrado.

const app = document.getElementById("app");
let miId = localStorage.getItem("sueltala_id");
let miNombre = localStorage.getItem("sueltala_nombre");
let estado = null;
let conexion = null;

if (miNombre) entrar(); else pintarEntrada();

function pintarEntrada() {
  app.innerHTML = `
    <h1>¡Suéltala!</h1>
    <p class="suave">Escribe tu nombre para entrar en la partida.</p>
    <input id="nombre" maxlength="20" placeholder="Tu nombre" value="${esc(miNombre || "")}" autofocus>
    <button id="btn-entrar">Entrar</button>`;
  const input = document.getElementById("nombre");
  const ir = () => {
    if (!input.value.trim()) return;
    miNombre = input.value.trim();
    localStorage.setItem("sueltala_nombre", miNombre);
    entrar();
  };
  document.getElementById("btn-entrar").onclick = ir;
  input.onkeydown = (e) => e.key === "Enter" && ir();
}

function entrar() {
  app.innerHTML = `<p class="suave">Conectando…</p>`;
  conexion = conectar("/ws/jugador",
    (ws) => ws.send(JSON.stringify({ tipo: "unirse", nombre: miNombre, id: miId })),
    alMensaje,
    (ok) => document.getElementById("conexion").classList.toggle("ok", ok));
}

function alMensaje(datos) {
  if (datos.tipo === "bienvenida") {
    miId = datos.id;
    localStorage.setItem("sueltala_id", miId);
  } else if (datos.tipo === "expulsado") {
    localStorage.removeItem("sueltala_id");
    app.innerHTML = `<h1>👋</h1><p class="aviso">Te han sacado de la partida. Recarga la página para volver a entrar.</p>`;
    conexion = null;
  } else if (datos.tipo === "estado") {
    estado = datos;
    actualizarReloj(datos.reloj);
    pintar();
  }
}

const enviar = (obj) => conexion && conexion.enviar(obj);

function pintar() {
  const f = estado.fase;
  const r = estado.ronda;
  const cab = `<div class="cabecera-movil"><span>${esc(estado.yo.nombre)}</span>
                <span class="reloj" data-reloj hidden style="font-size:1.1em"></span><span>${estado.yo.puntos} pts</span></div>
               <img class="gato-movil" src="/static/img/gato_${gatoPara(estado)}.svg" alt="">`;
  let html = cab;

  if (f === "final" && estado.final) {
    const fin = estado.final;
    const medalla = { 1: "🥇", 2: "🥈", 3: "🥉" }[fin.puesto] || "🏁";
    html += `<h1>${medalla} Has quedado ${fin.puesto}º de ${fin.total}</h1>
             ${fin.titulos.map((t) => `<p class="aviso"><b>${esc(t.titulo)}</b><br>${esc(t.detalle)}</p>`).join("")}
             <p class="suave">Mira el podio en la pantalla.</p>`;
    app.innerHTML = html;
    pintarReloj();
    return;
  }

  if (f === "lobby" || !r) {
    html += `<h1>Estás dentro 🙌</h1><p class="aviso">Espera a que empiece la partida en la pantalla.</p>`;
    app.innerHTML = html;
    pintarReloj();
    return;
  }

  html += `<div>${chipCategoria(r.categoria, null, r.asignatura)}</div><p class="pregunta">${esc(r.pregunta)}</p>`;

  if (r.secreto) {
    html += `<div class="secreto">🕵️ <b>Eres el infiltrado.</b> Vota y defiende
             «<b>${esc(r.secreto.texto)}</b>» como si lo pensaras de verdad. Que no te pillen.</div>`;
  }

  if (f === "voto1" || f === "voto2") {
    if (f === "voto2") {
      html += `<p class="suave">${r.voto_confirmado ? "Voto confirmado ✓ (puedes cambiarlo)"
                                                  : "¿Mantienes tu voto o cambias? Toca una opción para confirmar."}</p>`;
    }
    html += r.opciones.map((o, i) => `
      <button class="boton-opcion ${r.mi_voto === i && (f === "voto1" || r.voto_confirmado) ? "elegida" : ""}"
              data-op="${i}"><b>${LETRAS[i]}</b> · ${esc(o)}</button>`).join("");
  } else if (f === "revelacion") {
    html += `<p class="aviso">👀 Mira la pantalla y ¡debatid!</p>`;
  } else if (f === "resultado" && r.regla === "examen") {
    html += r.acerte
      ? `<p class="aviso fuerte" style="border-color:var(--ok)">✅ ¡Acertaste! +1</p>`
      : `<p class="aviso fuerte">❌ Era: ${esc(r.correcta)}</p>`;
  } else if (f === "resultado") {
    html += r.defiendo
      ? `<p class="aviso fuerte">🎤 ¡Te toca defenderte!</p>`
      : `<p class="aviso">Mira la pantalla.</p>`;
  } else if (f === "caza") {
    html = `${cab}
            <h1>🕵️ ¿Quién era el infiltrado?</h1>
            ${r.soy_infiltrado ? `<p class="secreto">Eras tú 😈. Disimula y vota a otro.</p>` : ""}`;
    html += r.candidatos.map((c) => `
      <button class="boton-opcion ${r.mi_sospecha === c.id ? "elegida" : ""}" data-sospecha="${esc(c.id)}">
        ${esc(c.nombre)}</button>`).join("");
  } else if (f === "desenmascarado") {
    let msg;
    if (r.soy_infiltrado) msg = r.pillado ? "Te han pillado 😅" : "¡Te has librado! +puntos 😈";
    else msg = r.pillado ? `¡Pillado! Era ${esc(r.infiltrado)}.` : `Se os escapó: era ${esc(r.infiltrado)}.`;
    html += `<p class="aviso fuerte">${msg}</p>`;
  }

  app.innerHTML = html;
  pintarReloj();
  app.querySelectorAll("[data-op]").forEach((b) => {
    b.onclick = () => enviar({ tipo: "votar", opcion: Number(b.dataset.op) });
  });
  app.querySelectorAll("[data-sospecha]").forEach((b) => {
    b.onclick = () => enviar({ tipo: "sospechar", objetivo: b.dataset.sospecha });
  });
}
