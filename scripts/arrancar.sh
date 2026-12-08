#!/usr/bin/env bash
# Crea el entorno virtual (la primera vez), instala dependencias y arranca el servidor.
set -e
cd "$(dirname "$0")/.."
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt
echo "▶ Pantalla en http://localhost:${PUERTO:-8000}  (Ctrl+C para parar)"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PUERTO:-8000}"
