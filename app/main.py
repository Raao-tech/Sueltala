"""
Servidor de ¡Suéltala! (FastAPI + WebSockets).

Rutas:
    GET  /            -> pantalla del portátil (static/pantalla.html)
    GET  /jugar       -> página del móvil (static/jugar.html)
    GET  /qr.svg      -> QR para que los móviles entren
    WS   /ws/pantalla -> la pantalla manda acciones ("siguiente", "ajustes"...)
    WS   /ws/jugador  -> cada móvil se une, vota y sospecha

Idea clave: el estado vive en UN objeto `Juego` (app/game.py). Cada vez que
algo cambia, `difundir()` manda a cada conexión su vista actualizada.

Además corre un bucle en segundo plano (`bucle_reloj`) que cada medio segundo:
  - llama a `juego.tick()` para que las fases con tiempo avancen solas
  - si las preguntas de IA están activadas, mantiene una pequeña reserva

Arranque:  uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
import io
import json
import random
from contextlib import asynccontextmanager
from pathlib import Path

import segno
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import ai
from .game import Fase, Juego

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

with open(RAIZ / "preguntas.json", encoding="utf-8") as f:
    PREGUNTAS = json.load(f)

RESERVA_IA = 2   # preguntas de IA que intentamos tener preparadas

juego = Juego(PREGUNTAS)
pantallas: set[WebSocket] = set()
conexiones: dict[str, WebSocket] = {}   # id_jugador -> su WebSocket
_generando_pregunta = False


# ---------------------------------------------------------------- bucle de fondo
async def bucle_reloj() -> None:
    while True:
        await asyncio.sleep(0.5)
        try:
            evento = juego.tick()
            if evento == "pedir_ia":
                asyncio.create_task(pedir_contraargumento())
            if evento:
                await difundir()
            rellenar_reserva_ia()
        except Exception as e:   # que un fallo puntual no mate el reloj
            print(f"[reloj] error: {e!r}")


def rellenar_reserva_ia() -> None:
    global _generando_pregunta
    if juego.ajustes.preguntas_ia and len(juego.cola_ia) < RESERVA_IA and not _generando_pregunta:
        _generando_pregunta = True
        asyncio.create_task(generar_pregunta_ia())


async def generar_pregunta_ia() -> None:
    global _generando_pregunta
    try:
        picante = juego.ajustes.picante
        categoria = random.choice(list(ai.CATEGORIAS))
        evitar = [Juego.clave(p) for p in juego.cola_ia] + list(juego._usadas)
        p = await ai.generar_pregunta(picante, categoria, evitar)
        if p and juego.ajustes.picante == picante:   # por si cambiaron el picante mientras
            juego.cola_ia.append(p)
        elif not p:
            await asyncio.sleep(10)   # Groq falló: no lo bombardeamos
    finally:
        _generando_pregunta = False


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    tarea = asyncio.create_task(bucle_reloj())
    yield
    tarea.cancel()


app = FastAPI(title="¡Suéltala!", lifespan=ciclo_de_vida)
app.mount("/static", StaticFiles(directory=RAIZ / "static"), name="static")


# ---------------------------------------------------------------- páginas
@app.get("/")
async def pagina_pantalla():
    return FileResponse(RAIZ / "static" / "pantalla.html")


@app.get("/jugar")
async def pagina_jugador():
    return FileResponse(RAIZ / "static" / "jugar.html")


@app.get("/favicon.ico")
async def favicon():
    return FileResponse(RAIZ / "static" / "img" / "favicon.svg", media_type="image/svg+xml")


@app.get("/qr.svg")
async def qr(data: str):
    buf = io.BytesIO()
    segno.make(data, error="m").save(buf, kind="svg", scale=8, border=2,
                                     dark="#111111", light="#ffffff")
    return Response(buf.getvalue(), media_type="image/svg+xml")


@app.get("/salud")
async def salud():
    return {"ok": True, "jugadores": len(juego.jugadores), "fase": juego.fase.value,
            "reserva_ia": len(juego.cola_ia)}


# ---------------------------------------------------------------- difusión
async def _enviar(ws: WebSocket, datos: dict) -> bool:
    try:
        await ws.send_json(datos)
        return True
    except Exception:
        return False


async def difundir() -> None:
    """Manda a cada pantalla y a cada móvil su vista del estado actual."""
    vista = juego.vista_pantalla()
    for ws in list(pantallas):
        if not await _enviar(ws, vista):
            pantallas.discard(ws)
    for jid, ws in list(conexiones.items()):
        await _enviar(ws, juego.vista_jugador(jid))


async def pedir_contraargumento() -> None:
    ronda = juego.ronda
    if not ronda or ronda.opcion_mayoritaria is None:
        return
    texto = await ai.contraargumento(ronda.pregunta, ronda.opciones, ronda.opcion_mayoritaria)
    if juego.ronda is not ronda or juego.fase != Fase.RESULTADO:   # ya se pasó de ronda
        return
    if texto:
        juego.poner_contraargumento(texto)
    else:
        juego.fallback_sin_ia()
    await difundir()


# ---------------------------------------------------------------- WebSockets
@app.websocket("/ws/pantalla")
async def ws_pantalla(ws: WebSocket):
    await ws.accept()
    pantallas.add(ws)
    await _enviar(ws, juego.vista_pantalla())
    try:
        while True:
            msg = await ws.receive_json()
            accion = msg.get("accion")
            if accion == "siguiente":
                if juego.avanzar() == "pedir_ia":
                    asyncio.create_task(pedir_contraargumento())
            elif accion == "saltar":
                juego.saltar_pregunta()
            elif accion == "reiniciar":
                juego.reiniciar()
            elif accion == "ajustes":
                juego.cambiar_ajustes(msg.get("valores") or {})
            elif accion == "expulsar":
                jid = str(msg.get("id", ""))
                juego.expulsar(jid)
                ws_j = conexiones.pop(jid, None)
                if ws_j:
                    await _enviar(ws_j, {"tipo": "expulsado"})
                    await ws_j.close()
            await difundir()
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        pantallas.discard(ws)


@app.websocket("/ws/jugador")
async def ws_jugador(ws: WebSocket):
    await ws.accept()
    jid: str | None = None
    try:
        hola = await ws.receive_json()            # {"tipo": "unirse", "nombre": ..., "id": ...}
        jugador = juego.unir(str(hola.get("nombre", "")), hola.get("id"))
        jid = jugador.id
        anterior = conexiones.get(jid)
        if anterior and anterior is not ws:       # mismo jugador desde otra pestaña
            try:
                await anterior.close()
            except Exception:
                pass
        conexiones[jid] = ws
        await _enviar(ws, {"tipo": "bienvenida", "id": jid, "nombre": jugador.nombre})
        await difundir()

        while True:
            msg = await ws.receive_json()
            tipo = msg.get("tipo")
            try:
                if tipo == "votar":
                    juego.votar(jid, int(msg["opcion"]))
                elif tipo == "sospechar":
                    juego.sospechar(jid, str(msg["objetivo"]))
                else:
                    continue
            except (KeyError, ValueError, TypeError):
                continue                          # mensaje malformado: lo ignoramos
            await difundir()
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        if jid and conexiones.get(jid) is ws:
            del conexiones[jid]
            juego.desconectar(jid)
            await difundir()
