"""
Contraargumentos con IA (Groq).

Si no hay GROQ_API_KEY o Groq falla, devuelve None y el servidor usa el plan B
(`Juego.fallback_sin_ia`): alguien al azar hace de abogado del diablo.
"""
from __future__ import annotations

import os

import httpx

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELO_POR_DEFECTO = "openai/gpt-oss-120b"

SISTEMA = (
    "Eres el moderador provocador de ¡Suéltala!, un juego de debate entre amigos "
    "universitarios en Madrid. Casi todo el grupo ha elegido la misma opción. Tu trabajo "
    "es reabrir el debate con UN contraargumento potente, ingenioso y concreto contra la "
    "opción ganadora. Máximo 60 palabras. Español de España, tono desenfadado y con chispa, "
    "sin insultos. Termina con una pregunta directa al grupo. No uses listas ni markdown."
)


async def contraargumento(pregunta: str, opciones: list[str], mayoritaria: int) -> str | None:
    clave = os.getenv("GROQ_API_KEY")
    if not clave:
        return None
    ganadora = opciones[mayoritaria]
    usuario = (f"Pregunta: {pregunta}\n"
               f"Opciones: {', '.join(opciones)}\n"
               f"Casi todos han elegido: {ganadora}\n"
               "Dales un contraargumento para que duden.")
    cuerpo = {
        "model": os.getenv("GROQ_MODEL", MODELO_POR_DEFECTO),
        "messages": [{"role": "system", "content": SISTEMA},
                     {"role": "user", "content": usuario}],
        "temperature": 0.9,
        # holgado: los modelos que razonan (gpt-oss, qwen) gastan tokens pensando antes de responder
        "max_tokens": 1000,
    }
    if "gpt-oss" in cuerpo["model"]:
        cuerpo["reasoning_effort"] = "low"   # que piense poco: queremos rapidez
    try:
        async with httpx.AsyncClient(timeout=15) as cliente:
            resp = await cliente.post(URL, json=cuerpo,
                                      headers={"Authorization": f"Bearer {clave}"})
            resp.raise_for_status()
            texto = resp.json()["choices"][0]["message"]["content"].strip()
            return texto or None
    except httpx.HTTPStatusError as e:
        # 401 = clave mala · 404 = el modelo no existe o se retiró · 429 = límite de uso
        print(f"[ia] Groq respondió {e.response.status_code} con el modelo "
              f"'{cuerpo['model']}': {e.response.text[:300]}")
        return None
    except Exception as e:  # red caída, timeout...
        print(f"[ia] Groq falló: {e!r}")
        return None
