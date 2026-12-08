# ¡Suéltala! 🗣️

Juego de debate para jugar en grupo: el **portátil** hace de pantalla común y cada
jugador entra desde su **móvil** escaneando un QR (estilo Jackbox/Kahoot).

Sale una pregunta (hipotética, incómoda, polémica, existencial o *¿quién es más
probable que…?*), todos votan en secreto, se revela quién votó qué y… a debatir.

> Estado: v0.1 — modo debate completo. El Pictionary con webcam está pendiente
> (ver [Ideas futuras](#ideas-futuras)).

---

## Cómo se juega

1. **Voto secreto** en el móvil.
2. **Revelación**: la pantalla muestra quién votó qué. ¡Debatid! Empieza la minoría.
3. **Segundo voto**: ¿alguien ha cambiado de opinión? La pantalla lo enseña.
4. **Resultado**, según cómo quede la votación:
   | Situación | Qué pasa |
   |---|---|
   | Una opción tiene **≥ 80 %** | 🤖 La IA lanza un contraargumento contra la ganadora |
   | Una opción tiene **50–79 %** | 🎤 La minoría tiene que defenderse |
   | Empate o muy repartido | ⚔️ Cada grupo defiende su opción |
5. **🕵️ El infiltrado** (aprox. 1 de cada 2 rondas, nunca dos seguidas, mínimo 3
   jugadores): a alguien le llega en secreto *"defiende la opción C aunque no la
   pienses"*. Al final de esa ronda todos votan quién era.
   - Si le pilláis (es el más votado, sin empate): **+1** a cada uno que acertó.
   - Si se libra: **+3** para el infiltrado.

Los umbrales y puntos se cambian arriba del todo en [`app/game.py`](app/game.py).

---

## Puesta en marcha (Fedora / Linux)

```bash
git clone https://github.com/Raao-tech/Sueltala.git
cd Sueltala
./scripts/arrancar.sh          # crea el entorno virtual, instala y arranca en :8000
```

Abre **http://localhost:8000** en el portátil: esa es la pantalla del juego.

### IA (opcional)

Para los contraargumentos copia `.env.example` a `.env` y pon tu clave de Groq:

```bash
cp .env.example .env
nano .env        # GROQ_API_KEY=gsk_...
```

Sin clave el juego funciona igual: cuando tocaría la IA, el juego elige a alguien
al azar para hacer de abogado del diablo.

### Jugar desde los móviles (túnel)

En la red de la universidad (eduroam) los dispositivos **no se ven entre sí**, así
que los móviles no pueden entrar a `192.168.x.x:8000`. Solución: un túnel gratis
de Cloudflare que da una dirección pública.

```bash
# una sola vez:
sudo dnf install https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-x86_64.rpm

# cada vez que juguéis (en otra terminal, con el servidor ya arrancado):
./scripts/tunel.sh
```

Te dará algo como `https://palabras-raras.trycloudflare.com`. **Abre la pantalla
desde esa dirección** (no desde localhost): así el QR apuntará a ella y los móviles
podrán entrar desde cualquier red, incluidos los datos móviles.

Plan B si el túnel falla: alguien comparte datos desde su móvil, todos (portátil
incluido) se conectan a esa red y abrís `http://IP-DEL-PORTÁTIL:8000`
(la IP sale con `hostname -I`).

---

## Estructura del proyecto

```
Sueltala/
├── app/
│   ├── game.py        ← EL CEREBRO: estado, fases y reglas. Sin red. Con tests.
│   ├── main.py        ← Servidor: rutas HTTP, WebSockets y difusión del estado.
│   └── ai.py          ← Llamada a Groq para el contraargumento (con plan B).
├── static/
│   ├── pantalla.html/.js   ← Lo que se ve en el portátil.
│   ├── jugar.html/.js      ← Lo que se ve en el móvil.
│   ├── comun.js            ← Utilidades compartidas (conexión, categorías).
│   └── estilo.css
├── preguntas.json     ← Las preguntas. Añade aquí las vuestras.
├── tests/test_game.py ← Tests de las reglas:  python -m pytest -q
├── scripts/           ← arrancar.sh y tunel.sh
└── docs/ARQUITECTURA.md  ← Cómo encaja todo y qué tocar si algo se rompe.
```

La idea central: **todo el estado vive en `game.py`**. El servidor solo recibe
acciones, se las pasa al juego y manda a cada pantalla/móvil su vista actualizada.
Si algo falla, lee [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

### Añadir preguntas

En `preguntas.json`, cada pregunta es:

```json
{"categoria": "polemica", "pregunta": "¿…?", "opciones": ["A", "B", "C"]}
```

Categorías: `hipotetica`, `incomoda`, `polemica`, `existencial`, `quien`.
En `quien` pon `"opciones": null`: las opciones serán los nombres de los jugadores.

---

## Controles de la pantalla

- **Espacio / →**: siguiente fase.
- **Saltar pregunta**: solo durante el primer voto.
- **Reiniciar**: vuelve al inicio con puntos a cero (los jugadores siguen dentro).
- **Tocar un jugador** de la lista: expulsarlo.

---

## Ideas futuras

- Modo **Pictionary** con la webcam (dibujar con el dedo, MediaPipe Hands).
- **Consenso**: el grupo tiene X minutos para ponerse de acuerdo en una opción.
- Preguntas generadas por IA a partir de un tema.
- Termómetro de picante (suave / medio / sin filtro).
- Títulos al final de la partida ("el más polémico", "el que siempre va con la mayoría"…).
