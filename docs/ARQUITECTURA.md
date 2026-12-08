# Arquitectura de ¡Suéltala!

Este documento explica cómo encajan las piezas, para que puedas entender y
arreglar el juego si algo se rompe.

## 1. Las tres piezas

```
 ┌──────────────┐   WebSocket /ws/pantalla   ┌───────────────────────────┐
 │  PORTÁTIL    │ ─── "siguiente" ─────────► │  SERVIDOR  (app/main.py)  │
 │ pantalla.js  │ ◄── vista_pantalla() ───── │                           │
 └──────────────┘                            │   ┌───────────────────┐   │
                                             │   │  Juego            │   │
 ┌──────────────┐   WebSocket /ws/jugador    │   │  (app/game.py)    │   │
 │  MÓVILES     │ ─── "votar"/"sospechar" ─► │   │  estado + reglas  │   │
 │  jugar.js    │ ◄── vista_jugador(id) ──── │   └───────────────────┘   │
 └──────────────┘                            │            │ "pedir_ia"   │
                                             │            ▼              │
                                             │   app/ai.py ──► Groq      │
                                             └───────────────────────────┘
```

- **`game.py`** no sabe nada de redes. Solo guarda el estado y aplica reglas.
- **`main.py`** traduce mensajes de red a llamadas al juego y, después de
  CADA cambio, llama a `difundir()`, que manda a todo el mundo su vista nueva.
- El **navegador no guarda estado del juego**: solo pinta lo que le llega.
  Por eso, si un móvil recarga la página, vuelve a ver lo correcto.

## 2. Fases (máquina de estados)

```
LOBBY ─► VOTO1 ─► REVELACION ─► VOTO2 ─► RESULTADO ─┬─────────────────────────► VOTO1 (nueva ronda)
                                                    └─(si hay infiltrado)─► CAZA ─► DESENMASCARADO ─► VOTO1
                       al llegar al número de rondas elegido ─► FINAL (podio) ─► LOBBY
```

Las fases avanzan de dos formas:
- **La pantalla** pulsa "Siguiente" → `Juego.avanzar()`.
- **El reloj**: `bucle_reloj()` en `main.py` llama cada 0,5 s a `Juego.tick()`. Si la fase
  tiene tiempo (`fin_fase`) y se acaba, avanza. En las votaciones, si ya han votado todos,
  `tick()` recorta el tiempo a 2 s (`GRACIA_TODOS_VOTARON`).

Los relojes se configuran con `Ajustes` (`tiempo_voto`, `tiempo_debate`). El servidor
manda en cada estado `reloj.fin_ms` y `reloj.ahora_ms`; el navegador solo pinta la cuenta
atrás (`comun.js` → `pintarReloj`), corrigiendo la diferencia de hora entre dispositivos.

Además, si las preguntas de IA están activadas, `bucle_reloj()` mantiene una reserva de
2 preguntas en `juego.cola_ia` (generadas con `ai.generar_pregunta`).

Las fases las controla el juego. Los móviles solo
pueden votar en VOTO1/VOTO2 y sospechar en CAZA; si mandan algo fuera de su fase,
el juego lo ignora (`votar()` devuelve `False`).

Las reglas del resultado están en `Juego._aplicar_regla()`, y los umbrales,
arriba del todo del fichero (`UMBRAL_IA`, `UMBRAL_MINORIA`, `PROB_INFILTRADO`…).

## 3. Mensajes (protocolo)

**Pantalla → servidor** (`/ws/pantalla`):
```json
{"accion": "siguiente"} | {"accion": "saltar"} | {"accion": "reiniciar"} | {"accion": "expulsar", "id": "ab12cd34"}
{"accion": "ajustes", "valores": {"tiempo_voto": 20, "rondas": 10, "picante": 3, "preguntas_ia": true}}
```

**Móvil → servidor** (`/ws/jugador`):
```json
{"tipo": "unirse", "nombre": "Rafa", "id": null}     // primer mensaje (id guardado para reconectar)
{"tipo": "votar", "opcion": 2}
{"tipo": "sospechar", "objetivo": "ab12cd34"}
```

**Servidor → clientes**:
- `{"tipo": "bienvenida", "id": "...", "nombre": "..."}`: el móvil guarda el id en `localStorage`.
- `{"tipo": "estado", ...}`: la vista completa. Mira `vista_pantalla()` y
  `vista_jugador()` en `game.py` para ver todos los campos.
- `{"tipo": "expulsado"}`

**Seguridad del infiltrado:** el secreto solo aparece en `vista_jugador()` del
propio infiltrado. `vista_pantalla()` nunca lo incluye hasta DESENMASCARADO
(hay un test que lo comprueba).

## 4. Reconexión

- Cada móvil guarda su `id` en `localStorage`. Si se corta la conexión, `comun.js`
  reintenta cada 1,5 s y vuelve a mandar `unirse` con ese id → recupera su sitio.
- Si **reinicias el servidor**, el estado se pierde (vive en memoria). Los móviles
  se reconectan solos como jugadores nuevos. Es lo esperado en la v0.1.

## 5. Si algo se rompe

| Síntoma | Dónde mirar |
|---|---|
| Los móviles no cargan la página | ¿Estás usando el túnel? En eduroam no funciona la IP local. ¿Abriste la pantalla desde la URL del túnel? |
| La pantalla dice "Sin conexión…" | El servidor se ha caído: mira la terminal donde corre `uvicorn`. |
| La IA nunca contesta | En la terminal aparecerá `[ia] Groq falló: ...`. Revisa `GROQ_API_KEY` en `.env`, o cambia `GROQ_MODEL` si el modelo se retiró (lista en console.groq.com/docs/models). |
| Una regla no hace lo esperado | `app/game.py` → `_aplicar_regla()`. Añade un test en `tests/test_game.py` que reproduzca el caso y ejecuta `python -m pytest -q`. |
| Algo se ve mal en el móvil | `static/jugar.js` → función `pintar()`. Abre las DevTools del navegador (F12) para ver errores de JavaScript. |
| Algo se ve mal en la pantalla | `static/pantalla.js` → función `pintar()`. |
| La fase pasa sola y no queréis | Pon "Sin límite" en los ajustes de tiempo (botón ⚙️). Ojo: si votan todos, avanza igualmente a los 2 s. |
| No salen preguntas de la IA | Mira `/salud` → `reserva_ia`. Si es 0, la terminal dirá por qué con líneas `[ia] ...` |
| No se puede pulsar nada en la pantalla | Algo tapa la página: revisa en F12 si hay un elemento encima (pasó con el modal de ajustes). |
| "Address already in use" al arrancar | Ya hay otro servidor en el puerto 8000: `pkill -f uvicorn` o usa otro puerto. |

### Cómo depurar paso a paso

1. Ejecuta los tests: `python -m pytest -q`. Si fallan, el problema está en las reglas.
2. Mira `http://localhost:8000/salud`: te dice la fase y cuántos jugadores hay.
3. En el navegador, F12 → pestaña *Network* → *WS*: ves cada mensaje que entra y sale.

## 6. Dónde añadir cosas nuevas

- **Una regla nueva** → `game.py` (y su test).
- **Una fase nueva** (p. ej. Pictionary) → añádela al `Enum Fase`, enlázala en
  `avanzar()`, añade sus campos a las vistas y píntala en los dos `.js`.
- **Un mensaje nuevo del móvil** → un `elif tipo == ...` en `ws_jugador()` de `main.py`.
