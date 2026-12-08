"""
IA del juego (Groq): contraargumentos y preguntas nuevas.

Si no hay GROQ_API_KEY o Groq falla, las funciones devuelven None y el juego
sigue sin IA (plan B: alguien al azar hace de abogado del diablo, y las
preguntas salen solo de preguntas.json).
"""
from __future__ import annotations

import json
import os
import re

import httpx

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELO_POR_DEFECTO = "openai/gpt-oss-120b"

CONTEXTO = ("¡Suéltala! es un juego de debate entre amigos universitarios (unos 19-21 años, "
            "estudiantes de Ingeniería Informática en Madrid). Español de España, tono desenfadado.")

SISTEMA_CONTRA = (
    CONTEXTO + " Casi todo el grupo ha elegido la misma opción. Tu trabajo es reabrir el debate "
    "con UN contraargumento potente, ingenioso y concreto contra la opción ganadora. Máximo 60 "
    "palabras, con chispa y sin insultos. Termina con una pregunta directa al grupo. "
    "No uses listas ni markdown."
)

NIVELES = {
    1: "SUAVE: para cualquier grupo, divertida, sin temas íntimos ni delicados.",
    2: "MEDIO: puede incomodar un poco (relaciones, secretos leves, opiniones que mojan), sin sexo explícito.",
    3: "SIN FILTRO: incómoda de verdad, polémica o políticamente incorrecta, que obligue a mojarse. "
       "Nada de odio hacia colectivos, ni sexo explícito, ni nada que pueda humillar a alguien.",
}

CATEGORIAS = {
    "hipotetica": "situación hipotética",
    "dilema": "dilema '¿qué prefieres?' donde todas las opciones duelen",
    "incomoda": "pregunta incómoda sobre la vida personal, amigos o relaciones",
    "amor": "amor, ligues, crushes, exes y celos (picante pero sin contenido sexual explícito)",
    "polemica": "tema polémico donde la gente se moja",
    "existencial": "pregunta existencial o filosófica",
    "uni": "vida universitaria, la carrera y el futuro laboral",
}


def _modelo() -> str:
    return os.getenv("GROQ_MODEL", MODELO_POR_DEFECTO)


async def _chat(sistema: str, usuario: str, temperatura: float = 0.9) -> str | None:
    clave = os.getenv("GROQ_API_KEY")
    if not clave:
        return None
    cuerpo = {
        "model": _modelo(),
        "messages": [{"role": "system", "content": sistema},
                     {"role": "user", "content": usuario}],
        "temperature": temperatura,
        # holgado: los modelos que razonan (gpt-oss, qwen) gastan tokens pensando antes de responder
        "max_tokens": 1000,
    }
    if "gpt-oss" in cuerpo["model"]:
        cuerpo["reasoning_effort"] = "low"   # que piense poco: queremos rapidez
    try:
        async with httpx.AsyncClient(timeout=20) as cliente:
            resp = await cliente.post(URL, json=cuerpo,
                                      headers={"Authorization": f"Bearer {clave}"})
            resp.raise_for_status()
            texto = (resp.json()["choices"][0]["message"].get("content") or "").strip()
            return texto or None
    except httpx.HTTPStatusError as e:
        # 401 = clave mala · 404 = el modelo no existe o se retiró · 429 = límite de uso
        print(f"[ia] Groq respondió {e.response.status_code} con el modelo "
              f"'{cuerpo['model']}': {e.response.text[:300]}")
        return None
    except Exception as e:  # red caída, timeout...
        print(f"[ia] Groq falló: {e!r}")
        return None


async def contraargumento(pregunta: str, opciones: list[str], mayoritaria: int) -> str | None:
    usuario = (f"Pregunta: {pregunta}\n"
               f"Opciones: {', '.join(opciones)}\n"
               f"Casi todos han elegido: {opciones[mayoritaria]}\n"
               "Dales un contraargumento para que duden.")
    return await _chat(SISTEMA_CONTRA, usuario)


async def generar_pregunta(picante: int, categoria: str, evitar: list[str]) -> dict | None:
    """Pide a la IA una pregunta nueva. Devuelve un dict como los de preguntas.json, o None."""
    sistema = (
        CONTEXTO + " Inventas preguntas para el juego. Cada pregunta tiene entre 2 y 4 opciones "
        "cortas (máx. 8 palabras cada una), y las opciones deben estar equilibradas para que el "
        "grupo se divida y debata. Responde SOLO con un JSON así: "
        '{"pregunta": "...", "opciones": ["...", "..."]}'
    )
    usuario = (f"Tipo: {CATEGORIAS.get(categoria, categoria)}.\n"
               f"Nivel de picante: {NIVELES.get(picante, NIVELES[2])}\n"
               "Que sea original. No repitas ninguna de estas:\n- " + "\n- ".join(evitar[-15:]))
    texto = await _chat(sistema, usuario, temperatura=1.0)
    if not texto:
        return None
    m = re.search(r"\{.*\}", texto, re.S)
    try:
        datos = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        datos = None
    if not datos:
        print(f"[ia] pregunta no válida: {texto[:200]}")
        return None
    pregunta = str(datos.get("pregunta", "")).strip()
    opciones = [str(o).strip()[:60] for o in datos.get("opciones", []) if str(o).strip()]
    if not pregunta or not (2 <= len(opciones) <= 4):
        return None
    return {"categoria": categoria, "pregunta": pregunta[:200], "opciones": opciones,
            "picante": picante, "origen": "ia"}
