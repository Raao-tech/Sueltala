"""
Lógica pura del juego ¡Suéltala!

Aquí NO hay red, ni WebSockets, ni IA: solo el estado de la partida y las
reglas. Por eso se puede probar con tests sin levantar el servidor
(ver tests/test_game.py).

Flujo de una partida:

    LOBBY ──► VOTO1 ──► REVELACION ──► VOTO2 ──► RESULTADO ──┬──► (nueva ronda) VOTO1
                                                             │
                                          si hay infiltrado  └──► CAZA ──► DESENMASCARADO ──► VOTO1

    …y cuando se llega al número de rondas elegido ──► FINAL (podio) ──► LOBBY

Quién hace avanzar las fases:
  - La pantalla, pulsando "Siguiente"  → `avanzar()`
  - El reloj: el servidor llama a `tick()` cada medio segundo. Si se acaba el
    tiempo de la fase, o si en una votación ya han votado todos, avanza solo.

Los tiempos, las rondas y el picante se eligen desde la pantalla (`Ajustes`).
"""
from __future__ import annotations

import random
import time
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field
from enum import Enum

# ---------------------------------------------------------------------------
# Reglas (cámbialas aquí si al jugar no os convencen)
# ---------------------------------------------------------------------------
UMBRAL_IA = 0.8          # opción ganadora con >= 80 % de votos -> contraargumento de la IA
UMBRAL_MINORIA = 0.5     # con >= 50 % (y < 80 %) -> la minoría tiene que defenderse
PROB_INFILTRADO = 0.7    # probabilidad de infiltrado si la ronda anterior NO lo tuvo
MIN_JUGADORES_INFILTRADO = 3
PUNTOS_INFILTRADO_LIBRE = 3   # el infiltrado no fue pillado
PUNTOS_CAZADOR = 1            # por cada jugador que señaló bien al infiltrado
PUNTOS_ACIERTO = 1            # preguntas de clase: por acertar la respuesta correcta
PROB_PREGUNTA_IA = 0.4        # con preguntas IA activadas, % de rondas que usan una
GRACIA_TODOS_VOTARON = 2.0    # segundos de margen cuando ya han votado todos
TIEMPO_DESENMASCARADO = 10    # segundos que se ve quién era el infiltrado (si hay reloj de voto)

# Valores que se pueden elegir desde la pantalla (0 = sin límite / infinitas)
OPCIONES_AJUSTES = {
    "tiempo_voto": [0, 15, 20, 30, 45, 60],
    "tiempo_debate": [0, 60, 90, 120, 180, 300],
    "rondas": [0, 5, 10, 15, 20],
    "picante": [1, 2, 3],            # 1 suave · 2 medio · 3 sin filtro
    "preguntas_ia": [False, True],
    "clase": [0, 15, 30, 50],        # % de rondas con pregunta de clase (con respuesta correcta)
}


@dataclass
class Ajustes:
    tiempo_voto: int = 20
    tiempo_debate: int = 0
    rondas: int = 0
    picante: int = 2
    preguntas_ia: bool = False
    clase: int = 15


class Fase(str, Enum):
    LOBBY = "lobby"
    VOTO1 = "voto1"
    REVELACION = "revelacion"
    VOTO2 = "voto2"
    RESULTADO = "resultado"
    CAZA = "caza"
    DESENMASCARADO = "desenmascarado"
    FINAL = "final"


ORDEN = list(Fase)
FASES_VOTO = {Fase.VOTO1, Fase.VOTO2, Fase.CAZA}
FASES_DEBATE = {Fase.REVELACION, Fase.RESULTADO}


def fase_alcanzada(actual: Fase, objetivo: Fase) -> bool:
    """True si `actual` está en `objetivo` o después dentro de una ronda."""
    return ORDEN.index(actual) >= ORDEN.index(objetivo)


@dataclass
class Jugador:
    id: str
    nombre: str
    puntos: int = 0
    conectado: bool = True
    # estadísticas para los títulos del final
    cambios: int = 0         # veces que cambió de opinión en el segundo voto
    con_mayoria: int = 0
    con_minoria: int = 0
    escapes: int = 0         # veces que fue infiltrado y no le pillaron
    cazas: int = 0           # veces que señaló bien al infiltrado
    aciertos: int = 0        # preguntas de clase acertadas

    def reset_estadisticas(self) -> None:
        self.puntos = self.cambios = self.con_mayoria = self.con_minoria = 0
        self.escapes = self.cazas = self.aciertos = 0


@dataclass
class Ronda:
    numero: int
    categoria: str
    pregunta: str
    opciones: list[str]
    origen: str = "bateria"                                   # "bateria" | "ia"
    asignatura: str | None = None                             # preguntas de clase
    correcta: int | None = None                               # índice de la respuesta correcta (clase)
    acertantes: list[str] = field(default_factory=list)
    voto1: dict[str, int] = field(default_factory=dict)      # id_jugador -> índice de opción
    voto2: dict[str, int] = field(default_factory=dict)
    infiltrado: str | None = None
    opcion_infiltrado: int | None = None
    sospechas: dict[str, str] = field(default_factory=dict)   # quien_vota -> id_sospechoso
    regla: str | None = None              # "ia" | "minoria" | "dividido" | "examen"
    opcion_mayoritaria: int | None = None
    defensores: list[str] = field(default_factory=list)
    contraargumento: str | None = None
    ia_pensando: bool = False
    pillado: bool | None = None


class Juego:
    def __init__(self, preguntas: list[dict], rng: random.Random | None = None):
        if not preguntas:
            raise ValueError("No hay preguntas cargadas")
        self.preguntas = preguntas
        self.rng = rng or random.Random()
        self.ajustes = Ajustes()
        self.jugadores: dict[str, Jugador] = {}
        self.fase = Fase.LOBBY
        self.ronda: Ronda | None = None
        self.numero_ronda = 0
        self.fin_fase: float | None = None    # instante (time.time()) en que acaba la fase
        self.cola_ia: list[dict] = []         # preguntas generadas por la IA esperando turno
        self._cerrando = False                # ya votaron todos: cuenta atrás corta en marcha
        self._usadas: set[str] = set()
        self._ultima_tuvo_infiltrado = False
        self._antes_de_esta_ronda = False

    # ------------------------------------------------------------------ jugadores
    def unir(self, nombre: str, jid: str | None = None) -> Jugador:
        """Une a un jugador nuevo o reconecta a uno existente (mismo id)."""
        if jid and jid in self.jugadores:
            j = self.jugadores[jid]
            j.conectado = True
            return j
        nombre = (nombre or "").strip()[:20] or "Anónimo"
        usados = {j.nombre.lower() for j in self.jugadores.values()}
        base, n = nombre, 2
        while nombre.lower() in usados:
            nombre = f"{base} {n}"
            n += 1
        j = Jugador(id=uuid.uuid4().hex[:8], nombre=nombre)
        self.jugadores[j.id] = j
        return j

    def desconectar(self, jid: str) -> None:
        if jid in self.jugadores:
            self.jugadores[jid].conectado = False

    def expulsar(self, jid: str) -> None:
        self.jugadores.pop(jid, None)

    def activos(self) -> list[Jugador]:
        return [j for j in self.jugadores.values() if j.conectado]

    def nombre(self, jid: str | None) -> str:
        j = self.jugadores.get(jid or "")
        return j.nombre if j else "(se fue)"

    # ------------------------------------------------------------------ ajustes
    def cambiar_ajustes(self, cambios: dict) -> None:
        for clave, valor in cambios.items():
            permitidos = OPCIONES_AJUSTES.get(clave)
            if permitidos is None:
                continue
            if clave == "preguntas_ia":
                valor = bool(valor)
            else:
                try:
                    valor = int(valor)
                except (TypeError, ValueError):
                    continue
            if valor in permitidos:
                if clave == "picante" and valor != self.ajustes.picante:
                    self.cola_ia.clear()   # las generadas eran para otro nivel
                setattr(self.ajustes, clave, valor)

    # ------------------------------------------------------------------ flujo
    def _entrar(self, fase: Fase, ahora: float) -> None:
        """Cambia de fase y pone en marcha su reloj (si lo tiene)."""
        self.fase = fase
        self._cerrando = False
        if fase in FASES_VOTO:
            dur = self.ajustes.tiempo_voto
        elif fase in FASES_DEBATE:
            dur = self.ajustes.tiempo_debate
        elif fase == Fase.DESENMASCARADO and self.ajustes.tiempo_voto:
            dur = TIEMPO_DESENMASCARADO
        else:
            dur = 0
        self.fin_fase = ahora + dur if dur else None

    def avanzar(self, ahora: float | None = None) -> str | None:
        """
        Pasa a la siguiente fase. Devuelve un "evento" para el servidor:
          - "pedir_ia": hay que pedir un contraargumento a la IA
          - "sin_jugadores": no se puede empezar
          - None: nada especial
        """
        ahora = time.time() if ahora is None else ahora
        f = self.fase
        if f in (Fase.LOBBY, Fase.DESENMASCARADO):
            return self._siguiente_ronda(ahora)
        if f == Fase.VOTO1:
            self._entrar(Fase.REVELACION, ahora)
        elif f == Fase.REVELACION:
            self._entrar(Fase.VOTO2, ahora)
        elif f == Fase.VOTO2:
            self._entrar(Fase.RESULTADO, ahora)
            self._aplicar_regla()
            if self.ronda and self.ronda.regla == "ia":
                return "pedir_ia"
        elif f == Fase.RESULTADO:
            if self.ronda and self.ronda.infiltrado:
                self._entrar(Fase.CAZA, ahora)
            else:
                return self._siguiente_ronda(ahora)
        elif f == Fase.CAZA:
            self._resolver_caza()
            self._entrar(Fase.DESENMASCARADO, ahora)
        elif f == Fase.FINAL:
            self.reiniciar()
        return None

    def tick(self, ahora: float | None = None) -> str | None:
        """
        Lo llama el servidor cada medio segundo. Devuelve:
          None (nada cambió), "cambio" (hay que redibujar) o "pedir_ia".
        """
        ahora = time.time() if ahora is None else ahora
        if self.fase in FASES_VOTO and not self._cerrando and self._todos_han_votado():
            self._cerrando = True
            limite = ahora + GRACIA_TODOS_VOTARON
            if self.fin_fase is None or self.fin_fase > limite:
                self.fin_fase = limite
            return "cambio"
        if self.fin_fase is not None and ahora >= self.fin_fase:
            return self.avanzar(ahora) or "cambio"
        return None

    def _todos_han_votado(self) -> bool:
        r = self.ronda
        activos = self.activos()
        if not r or not activos:
            return False
        votos = {Fase.VOTO1: r.voto1, Fase.VOTO2: r.voto2, Fase.CAZA: r.sospechas}[self.fase]
        return all(j.id in votos for j in activos)

    def _siguiente_ronda(self, ahora: float) -> str | None:
        if not self.activos():
            self.fin_fase = None
            return "sin_jugadores"
        if self.ajustes.rondas and self.numero_ronda >= self.ajustes.rondas:
            self._entrar(Fase.FINAL, ahora)
            return None
        self._nueva_ronda()
        self._entrar(Fase.VOTO1, ahora)
        return None

    def saltar_pregunta(self, ahora: float | None = None) -> None:
        """Cambia la pregunta actual (solo durante el primer voto)."""
        if self.fase == Fase.VOTO1 and self.ronda:
            self.numero_ronda -= 1
            self._ultima_tuvo_infiltrado = self._antes_de_esta_ronda
            self._nueva_ronda()
            self._entrar(Fase.VOTO1, time.time() if ahora is None else ahora)

    def reiniciar(self) -> None:
        """Vuelve al lobby manteniendo a los jugadores, con puntos a cero."""
        for j in self.jugadores.values():
            j.reset_estadisticas()
        self.fase = Fase.LOBBY
        self.ronda = None
        self.numero_ronda = 0
        self.fin_fase = None
        self._cerrando = False
        self._ultima_tuvo_infiltrado = False

    # ------------------------------------------------------------------ preguntas
    @staticmethod
    def clave(p: dict) -> str:
        """Identifica una pregunta (los dilemas comparten texto, así que usamos también las opciones)."""
        return p["pregunta"] + " | " + " / ".join(p.get("opciones") or [])

    def _candidatas(self, clase: bool = False) -> list[dict]:
        n = len(self.activos())
        if clase:
            return [p for p in self.preguntas if p.get("correcta") is not None]
        return [p for p in self.preguntas
                if p.get("correcta") is None
                and p.get("picante", 2) <= self.ajustes.picante
                and not (p.get("categoria") == "quien" and n < 2)]

    def _robar_pregunta(self) -> dict:
        if self.ajustes.preguntas_ia and self.cola_ia and self.rng.random() < PROB_PREGUNTA_IA:
            p = self.cola_ia.pop(0)
            if not (p.get("categoria") == "quien" and len(self.activos()) < 2):
                return p
        clase = bool(self.ajustes.clase) and self.rng.random() < self.ajustes.clase / 100
        if clase and not self._candidatas(clase=True):
            clase = False
        candidatas = [p for p in self._candidatas(clase) if self.clave(p) not in self._usadas]
        if not candidatas:                 # se acabaron: empezamos de nuevo el mazo
            self._usadas -= {self.clave(p) for p in self._candidatas(clase)}
            candidatas = self._candidatas(clase)
        if not candidatas:
            candidatas = [p for p in self.preguntas if p.get("categoria") != "quien"]
        p = self.rng.choice(candidatas)
        self._usadas.add(self.clave(p))
        return p

    def _nueva_ronda(self) -> None:
        p = self._robar_pregunta()
        correcta = None
        if p.get("categoria") == "quien":
            opciones = [j.nombre for j in self.activos()]
        elif p.get("correcta") is not None:
            # preguntas de clase: barajamos para que no se memorice la posición
            texto_ok = p["opciones"][p["correcta"]]
            opciones = list(p["opciones"])
            self.rng.shuffle(opciones)
            correcta = opciones.index(texto_ok)
        else:
            opciones = list(p["opciones"])
        self.numero_ronda += 1
        r = Ronda(numero=self.numero_ronda, categoria=p.get("categoria", "general"),
                  pregunta=p["pregunta"], opciones=opciones, origen=p.get("origen", "bateria"),
                  asignatura=p.get("asignatura"), correcta=correcta)

        self._antes_de_esta_ronda = self._ultima_tuvo_infiltrado
        activos = self.activos()
        puede = len(activos) >= MIN_JUGADORES_INFILTRADO and not self._ultima_tuvo_infiltrado
        if puede and self.rng.random() < PROB_INFILTRADO:
            r.infiltrado = self.rng.choice(activos).id
            r.opcion_infiltrado = self.rng.randrange(len(opciones))
        self._ultima_tuvo_infiltrado = r.infiltrado is not None
        self.ronda = r

    # ------------------------------------------------------------------ acciones de jugadores
    def votar(self, jid: str, opcion: int) -> bool:
        r = self.ronda
        if not r or jid not in self.jugadores or not (0 <= opcion < len(r.opciones)):
            return False
        if self.fase == Fase.VOTO1:
            r.voto1[jid] = opcion
        elif self.fase == Fase.VOTO2:
            r.voto2[jid] = opcion
        else:
            return False
        return True

    def sospechar(self, jid: str, objetivo: str) -> bool:
        r = self.ronda
        if (not r or self.fase != Fase.CAZA or jid not in self.jugadores
                or objetivo not in self.jugadores or objetivo == jid):
            return False
        r.sospechas[jid] = objetivo
        return True

    # ------------------------------------------------------------------ reglas
    def _aplicar_regla(self) -> None:
        r = self.ronda
        if not r:
            return
        # estadística "la veleta": quién cambió de opinión
        for jid, op in r.voto2.items():
            if jid in r.voto1 and r.voto1[jid] != op and jid in self.jugadores:
                self.jugadores[jid].cambios += 1

        votos = {**r.voto1, **r.voto2}   # el segundo voto manda; si no votó otra vez, vale el primero
        if r.correcta is not None:
            # pregunta de clase: aquí no hay debate que forzar, hay respuesta correcta
            r.regla = "examen"
            r.acertantes = [jid for jid, op in votos.items() if op == r.correcta]
            for jid in r.acertantes:
                if jid in self.jugadores:
                    self.jugadores[jid].puntos += PUNTOS_ACIERTO
                    self.jugadores[jid].aciertos += 1
            return
        if not votos:
            r.regla = None
            return
        conteo = Counter(votos.values()).most_common()
        top_opcion, top_n = conteo[0]
        empate = len(conteo) > 1 and conteo[1][1] == top_n
        cuota = top_n / len(votos)
        r.opcion_mayoritaria = top_opcion

        if not empate:
            for jid, op in votos.items():
                if jid in self.jugadores:
                    if op == top_opcion:
                        self.jugadores[jid].con_mayoria += 1
                    else:
                        self.jugadores[jid].con_minoria += 1

        if cuota >= UMBRAL_IA and not empate:
            r.regla = "ia"
            r.ia_pensando = True
        elif cuota >= UMBRAL_MINORIA and not empate:
            r.regla = "minoria"
            r.defensores = [jid for jid, op in votos.items() if op != top_opcion]
        else:
            r.regla = "dividido"
            r.opcion_mayoritaria = None

    def poner_contraargumento(self, texto: str) -> None:
        if self.ronda:
            self.ronda.contraargumento = texto
            self.ronda.ia_pensando = False

    def fallback_sin_ia(self) -> None:
        """Si la IA falla: alguien al azar defiende lo contrario de la mayoría."""
        r = self.ronda
        if not r:
            return
        r.ia_pensando = False
        activos = self.activos()
        if activos:
            elegido = self.rng.choice(activos)
            r.defensores = [elegido.id]
            r.contraargumento = (f"La IA no responde, así que {elegido.nombre} hará de "
                                 "abogado del diablo: defiende cualquier opción que NO sea la ganadora.")

    def _resolver_caza(self) -> None:
        r = self.ronda
        if not r or not r.infiltrado:
            return
        conteo = Counter(r.sospechas.values()).most_common()
        pillado = bool(conteo) and conteo[0][0] == r.infiltrado and (
            len(conteo) == 1 or conteo[1][1] < conteo[0][1])
        r.pillado = pillado
        if pillado:
            for quien, sospechoso in r.sospechas.items():
                if sospechoso == r.infiltrado and quien in self.jugadores:
                    self.jugadores[quien].puntos += PUNTOS_CAZADOR
                    self.jugadores[quien].cazas += 1
        elif r.infiltrado in self.jugadores:
            self.jugadores[r.infiltrado].puntos += PUNTOS_INFILTRADO_LIBRE
            self.jugadores[r.infiltrado].escapes += 1

    # ------------------------------------------------------------------ final
    def titulos(self) -> list[dict]:
        """Títulos divertidos para el final. Solo se dan si alguien los merece (> 0)."""
        defs = [
            ("cambios", "🌪️ La veleta", "cambió de opinión {n} veces"),
            ("con_minoria", "🦄 A contracorriente", "votó con la minoría {n} veces"),
            ("con_mayoria", "🐑 Del rebaño", "votó con la mayoría {n} veces"),
            ("escapes", "🕵️ Infiltrado perfecto", "se libró {n} veces"),
            ("cazas", "🔎 Detective", "pilló al infiltrado {n} veces"),
            ("aciertos", "🤓 Empollón", "acertó {n} preguntas de clase"),
        ]
        res = []
        for attr, titulo, detalle in defs:
            mejor = max(self.jugadores.values(), key=lambda j: getattr(j, attr), default=None)
            if mejor and getattr(mejor, attr) > 0:
                res.append({"titulo": titulo, "nombre": mejor.nombre, "id": mejor.id,
                            "detalle": detalle.format(n=getattr(mejor, attr))})
        return res

    def podio(self) -> list[dict]:
        orden = sorted(self.jugadores.values(), key=lambda j: -j.puntos)
        res, puesto, anterior = [], 0, None
        for i, j in enumerate(orden):
            if j.puntos != anterior:
                puesto, anterior = i + 1, j.puntos
            res.append({"id": j.id, "nombre": j.nombre, "puntos": j.puntos, "puesto": puesto})
        return res

    # ------------------------------------------------------------------ vistas (lo que se envía)
    def _comun(self) -> dict:
        return {
            "tipo": "estado", "fase": self.fase.value,
            "ajustes": asdict(self.ajustes),
            "reloj": {"fin_ms": int(self.fin_fase * 1000) if self.fin_fase else None,
                      "ahora_ms": int(time.time() * 1000)},
            "rondas": {"actual": self.numero_ronda, "total": self.ajustes.rondas},
        }

    def _resultados(self, votos: dict[str, int]) -> list[dict]:
        r = self.ronda
        assert r
        return [{"opcion": i, "texto": t,
                 "votos": [self.nombre(jid) for jid, op in votos.items() if op == i]}
                for i, t in enumerate(r.opciones)]

    def _jugadores_publico(self) -> list[dict]:
        return sorted(({"id": j.id, "nombre": j.nombre, "puntos": j.puntos, "conectado": j.conectado}
                       for j in self.jugadores.values()), key=lambda d: -d["puntos"])

    def vista_pantalla(self) -> dict:
        """Lo que ve el portátil. Nunca revela al infiltrado antes de tiempo."""
        v = {**self._comun(), "vista": "pantalla", "opciones_ajustes": OPCIONES_AJUSTES,
             "jugadores": self._jugadores_publico(), "ronda": None}
        if self.fase == Fase.FINAL:
            v["final"] = {"podio": self.podio(), "titulos": self.titulos()}
            return v
        r = self.ronda
        if not r or self.fase == Fase.LOBBY:
            return v
        f = self.fase
        votos_fase = r.voto2 if f == Fase.VOTO2 else r.voto1
        d = {"numero": r.numero, "categoria": r.categoria, "pregunta": r.pregunta,
             "opciones": r.opciones, "origen": r.origen, "asignatura": r.asignatura,
             "votados": len(votos_fase), "total": len(self.activos())}
        if fase_alcanzada(f, Fase.REVELACION):
            d["resultados1"] = self._resultados(r.voto1)
        if fase_alcanzada(f, Fase.RESULTADO):
            d["resultados2"] = self._resultados({**r.voto1, **r.voto2})
            d["cambios"] = [{"nombre": self.nombre(jid), "de": r.opciones[r.voto1[jid]],
                             "a": r.opciones[op]}
                            for jid, op in r.voto2.items() if jid in r.voto1 and r.voto1[jid] != op]
            d.update(regla=r.regla, opcion_mayoritaria=r.opcion_mayoritaria,
                     defensores=[self.nombre(x) for x in r.defensores],
                     contraargumento=r.contraargumento, ia_pensando=r.ia_pensando)
            if r.correcta is not None:
                d.update(correcta=r.correcta, acertantes=[self.nombre(x) for x in r.acertantes])
        if f == Fase.CAZA:
            d["sospechas_hechas"] = len(r.sospechas)
        if f == Fase.DESENMASCARADO:
            conteo = Counter(r.sospechas.values())
            d.update(infiltrado=self.nombre(r.infiltrado),
                     opcion_infiltrado=r.opciones[r.opcion_infiltrado] if r.opcion_infiltrado is not None else None,
                     pillado=r.pillado,
                     sospechas=[{"nombre": self.nombre(k), "votos": n} for k, n in conteo.most_common()])
        v["ronda"] = d
        return v

    def vista_jugador(self, jid: str) -> dict:
        """Lo que ve un móvil: lo público + sus secretos (si es el infiltrado)."""
        j = self.jugadores.get(jid)
        if not j:
            return {"tipo": "expulsado"}
        v = {**self._comun(), "vista": "jugador",
             "yo": {"id": j.id, "nombre": j.nombre, "puntos": j.puntos}, "ronda": None}
        if self.fase == Fase.FINAL:
            podio = self.podio()
            mio = next((p for p in podio if p["id"] == jid), None)
            v["final"] = {"puesto": mio["puesto"] if mio else None, "total": len(podio),
                          "titulos": [t for t in self.titulos() if t["id"] == jid]}
            return v
        r = self.ronda
        if not r or self.fase == Fase.LOBBY:
            return v
        f = self.fase
        d = {"numero": r.numero, "categoria": r.categoria, "pregunta": r.pregunta,
             "opciones": r.opciones, "asignatura": r.asignatura}
        if f == Fase.VOTO1:
            d["mi_voto"] = r.voto1.get(jid)
        elif f == Fase.VOTO2:
            d["mi_voto"] = r.voto2.get(jid, r.voto1.get(jid))
            d["voto_confirmado"] = jid in r.voto2
        soy_infiltrado = r.infiltrado == jid
        if soy_infiltrado and f in (Fase.VOTO1, Fase.REVELACION, Fase.VOTO2, Fase.RESULTADO):
            d["secreto"] = {"opcion": r.opcion_infiltrado,
                            "texto": r.opciones[r.opcion_infiltrado]}
        if f == Fase.RESULTADO:
            d["regla"] = r.regla
            d["defiendo"] = jid in r.defensores
            if r.correcta is not None:
                d["correcta"] = r.opciones[r.correcta]
                d["acerte"] = jid in r.acertantes
        if f == Fase.CAZA:
            d["candidatos"] = [{"id": x.id, "nombre": x.nombre}
                               for x in self.jugadores.values() if x.id != jid]
            d["mi_sospecha"] = r.sospechas.get(jid)
            d["soy_infiltrado"] = soy_infiltrado
        if f == Fase.DESENMASCARADO:
            d.update(infiltrado=self.nombre(r.infiltrado), pillado=r.pillado,
                     soy_infiltrado=soy_infiltrado)
        v["ronda"] = d
        return v
