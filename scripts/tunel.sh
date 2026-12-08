#!/usr/bin/env bash
# Abre un túnel público de Cloudflare hacia el servidor local.
# Abre la PANTALLA desde la URL https://...trycloudflare.com que aparezca.
if ! command -v cloudflared >/dev/null; then
  echo "Falta cloudflared. Instálalo con:"
  echo "  sudo dnf install https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-x86_64.rpm"
  exit 1
fi
exec cloudflared tunnel --url "http://localhost:${PUERTO:-8000}"
