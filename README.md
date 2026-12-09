# ¡Suéltala! 🗣️

Juego de debate para jugar en grupo: el **portátil** hace de pantalla común y cada
jugador entra desde su **móvil** escaneando un QR (estilo Jackbox/Kahoot).

Sale una pregunta (hipotética, incómoda, polémica, existencial o *¿quién es más
probable que…?*), todos votan en secreto, se revela quién votó qué y… a debatir.

> Estado: v0.2 — modo debate con ajustes, relojes, partidas con podio, 245 preguntas
> clasificadas y gatos 🐱. El Pictionary con webcam está pendiente (ver [Ideas futuras](#ideas-futuras)).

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

### Ajustes (se eligen en la pantalla, en el lobby o con el botón ⚙️)

| Ajuste | Opciones | Qué hace |
|---|---|---|
| ⏱ Tiempo para votar | sin límite, 15–60 s | Al acabarse pasa sola de fase. Si votan todos antes, pasa a los 2 s |
| 🗣️ Tiempo de debate | sin límite, 1–5 min | Cuenta atrás en la revelación y en el resultado |
| 🔁 Rondas | ∞, 5, 10, 15, 20 | Al llegar al número elegido sale el **podio** con premios especiales |
| 🌶️ Picante | suave, medio, sin filtro | Filtra qué preguntas pueden salir |
| ✨ Preguntas de la IA | no / sí | Mezcla preguntas inventadas por la IA (~40 % de las rondas) |
| 📚 Preguntas de clase | nunca, a veces, bastantes, muchas | Preguntas de FBDD y Análisis de Algoritmos (0/15/30/50 % de las rondas). Se debate igual, pero al final se revela la correcta y **+1 a quien acierte** |

Premios del final: 🌪️ La veleta, 🦄 A contracorriente, 🐑 Del rebaño, 🕵️ Infiltrado perfecto, 🔎 Detective, 🤓 Empollón.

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
│   ├── comun.js            ← Utilidades compartidas (conexión, categorías, reloj, gatos).
│   ├── img/                ← Los gatos (SVG) y el favicon.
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

En `preguntas.json` (245 preguntas de serie), cada pregunta es:

```json
{"categoria": "polemica", "picante": 2, "pregunta": "¿…?", "opciones": ["A", "B", "C"]}
```

- Categorías: `hipotetica`, `dilema`, `incomoda`, `amor`, `polemica`, `existencial`, `uni`, `quien`, `examen`.
- Preguntas de clase (`examen`): añade `"asignatura"` y `"correcta"` (índice de la respuesta buena). Las opciones se barajan solas en cada partida.
- `picante`: 1 suave · 2 medio · 3 sin filtro.
- En `quien` pon `"opciones": null`: las opciones serán los nombres de los jugadores.
- Entre 2 y 4 opciones. Ejecuta `python -m pytest -q` después: hay un test que valida el fichero.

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
- Que los jugadores escriban preguntas desde el móvil antes de empezar.
- Puntos por convencer (si alguien se pasa a tu opción en el segundo voto).
- Sonidos opcionales.

### Mejoras tras la partida en ORGEM (9 dic 2026)

**Tiempos del infiltrado**
- Fases separadas con su propio contador: pistas/defensa → debate → votación del infiltrado.
- Tiempo del infiltrado configurable aparte en ⚙️ (p. ej. 30 / 60 / 90 s), según cuánta gente juegue.
- Aviso visual o sonoro cuando quedan 10 s.

**Explicar las reglas más rápido**
- Pantalla de reglas en 3 pasos (una frase + un icono cada uno) antes de la primera ronda.
- Ronda de práctica guiada, sin puntos.
- Botón «¿Cómo se juega?» siempre visible durante la partida.
- Recordatorio en cada fase: una línea arriba que diga qué toca hacer ahora.
