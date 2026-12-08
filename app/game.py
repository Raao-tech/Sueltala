"""
Lógica pura del juego ¡Suéltala!

Aquí NO hay red, ni WebSockets, ni IA: solo el estado de la partida y las
reglas. Por eso se puede probar con tests sin levantar el servidor
(ver tests/test_game.py).

Flujo de una ronda:

    LOBBY ──► VOTO1 ──► REVELACION ──► VOTO2 ──► RESULTADO ──┬──► (nueva ronda) VOTO1
                                                             │
                                          si hay infiltrado  └──► CAZA ──► DESENMASCARADO ──► VOTO1

La pantalla (el portátil) es quien pulsa "Siguiente" y llama a `avanzar()`.
Los móviles solo votan (`votar`) y, en la fase CAZA, señalan sospechosos
(`sospechar`).
"""
from __future__ import annotations

import random
import uuid
from collections import Counter
from dataclasses import dataclass, field
from enum import Enum

# ---------------------------------------------------------------------------
# Ajustes de las reglas (cámbialos aquí si al jugar no os convencen)
# ---------------------------------------------------------------------------
UMBRAL_IA = 0.8          # si la opción ganadora tiene >= 80 % de votos -> contraargumento de la IA
UMBRAL_MINORIA = 0.5     # si tiene >= 50 % (y < 80 %) -> la minoría tiene que defenderse
PROB_INFILTRADO = 0.7    # probabilidad de infiltrado si la ronda anterior NO lo tuvo
MIN_JUGADORES_INFILTRADO = 3
PUNTOS_INFILTRADO_LIBRE = 3   # el infiltrado no fue pillado
PUNTOS_CAZADOR = 1            # por cada jugador que señaló bien al infiltrado


class Fase(str, Enum):
    LOBBY = "lobby"
    VOTO1 = "voto1"
    REVELACION = "revelacion"
    VOTO2 = "voto2"
    RESULTADO = "resultado"
    CAZA = "caza"
    DESENMASCARADO = "desenmascarado"


ORDEN = list(Fase)


def fase_alcanzada(actual: Fase, objetivo: Fase) -> bool:
    """True si `actual` está en `objetivo` o después dentro del flujo."""
    return ORDEN.index(actual) >= ORDEN.index(objetivo)


@dataclass
class Jugador:
    id: str
    nombre: str
    puntos: int = 0
    conectado: bool = True


@dataclass
class Ronda:
    numero: int
    categoria: str
    pregunta: str
    opciones: list[str]
    voto1: dict[str, int] = field(default_factory=dict)      # id_jugador -> índice de opción
    voto2: dict[str, int] = field(default_factory=dict)
    infiltrado: str | None = None                             # id del infiltrado (si lo hay)
    opcion_infiltrado: int | None = None                      # opción que debe defender
    sospechas: dict[str, str] = field(default_factory=dict)   # quien_vota -> id_sospechoso
    regla: str | None = None              # "ia" | "minoria" | "dividido"
    opcion_mayoritaria: int | None = None
    defensores: list[str] = field(default_factory=list)       # ids que deben defenderse
    contraargumento: str | None = None
    ia_pensando: bool = False
    pillado: bool | None = None


class Juego:
    def __init__(self, preguntas: list[dict], rng: random.Random | None = None):
        if not preguntas:
            raise ValueError("No hay preguntas cargadas")
        self.preguntas = preguntas
        self.rng = rng or random.Random()
        self.jugadores: dict[str, Jugador] = {}
        self.fase = Fase.LOBBY
        self.ronda: Ronda | None = None
        self.numero_ronda = 0
        self._mazo: list[dict] = []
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

    # ------------------------------------------------------------------ flujo
    def avanzar(self) -> str | None:
        """
        Pasa a la siguiente fase. Devuelve un "evento" para el servidor:
          - "pedir_ia": hay que pedir un contraargumento a la IA
          - "sin_jugadores": no se puede empezar
          - None: nada especial
        """
        f = self.fase
        if f in (Fase.LOBBY, Fase.DESENMASCARADO):
            if not self.activos():
                return "sin_jugadores"
            self._nueva_ronda()
            self.fase = Fase.VOTO1
        elif f == Fase.VOTO1:
            self.fase = Fase.REVELACION
        elif f == Fase.REVELACION:
            self.fase = Fase.VOTO2
        elif f == Fase.VOTO2:
            self.fase = Fase.RESULTADO
            self._aplicar_regla()
            if self.ronda and self.ronda.regla == "ia":
                return "pedir_ia"
        elif f == Fase.RESULTADO:
            if self.ronda and self.ronda.infiltrado:
                self.fase = Fase.CAZA
            else:
                if not self.activos():
                    return "sin_jugadores"
                self._nueva_ronda()
                self.fase = Fase.VOTO1
        elif f == Fase.CAZA:
            self._resolver_caza()
            self.fase = Fase.DESENMASCARADO
        return None

    def saltar_pregunta(self) -> None:
        """Cambia la pregunta actual (solo durante el primer voto)."""
        if self.fase == Fase.VOTO1 and self.ronda:
            self.numero_ronda -= 1
            self._ultima_tuvo_infiltrado = self._antes_de_esta_ronda
            self._nueva_ronda()

    def reiniciar(self) -> None:
        """Vuelve al lobby manteniendo a los jugadores, con puntos a cero."""
        for j in self.jugadores.values():
            j.puntos = 0
        self.fase = Fase.LOBBY
        self.ronda = None
        self.numero_ronda = 0
        self._ultima_tuvo_infiltrado = False

    def _robar_pregunta(self) -> dict:
        n_activos = len(self.activos())
        for _ in range(len(self.preguntas) * 2):
            if not self._mazo:
                self._mazo = self.preguntas[:]
                self.rng.shuffle(self._mazo)
            p = self._mazo.pop()
            # "¿Quién es más probable…?" necesita al menos 2 jugadores
            if p.get("categoria") == "quien" and n_activos < 2:
                continue
            return p
        return next(p for p in self.preguntas if p.get("categoria") != "quien")

    def _nueva_ronda(self) -> None:
        p = self._robar_pregunta()
        if p.get("categoria") == "quien":
            opciones = [j.nombre for j in self.activos()]
        else:
            opciones = list(p["opciones"])
        self.numero_ronda += 1
        r = Ronda(numero=self.numero_ronda, categoria=p.get("categoria", "general"),
                  pregunta=p["pregunta"], opciones=opciones)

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
        votos = r.voto2 or r.voto1   # si nadie votó otra vez, usamos el primer voto
        if not votos:
            r.regla = None
            return
        conteo = Counter(votos.values()).most_common()
        top_opcion, top_n = conteo[0]
        empate = len(conteo) > 1 and conteo[1][1] == top_n
        cuota = top_n / len(votos)
        r.opcion_mayoritaria = top_opcion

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
        elif r.infiltrado in self.jugadores:
            self.jugadores[r.infiltrado].puntos += PUNTOS_INFILTRADO_LIBRE

    # ------------------------------------------------------------------ vistas (lo que se envía)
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
        v = {"tipo": "estado", "vista": "pantalla", "fase": self.fase.value,
             "jugadores": self._jugadores_publico(), "ronda": None}
        r = self.ronda
        if not r or self.fase == Fase.LOBBY:
            return v
        f = self.fase
        votos_fase = r.voto2 if f == Fase.VOTO2 else r.voto1
        d = {"numero": r.numero, "categoria": r.categoria, "pregunta": r.pregunta,
             "opciones": r.opciones, "votados": len(votos_fase), "total": len(self.activos())}
        if fase_alcanzada(f, Fase.REVELACION):
            d["resultados1"] = self._resultados(r.voto1)
        if fase_alcanzada(f, Fase.RESULTADO):
            d["resultados2"] = self._resultados(r.voto2 or r.voto1)
            d["cambios"] = [{"nombre": self.nombre(jid), "de": r.opciones[r.voto1[jid]],
                             "a": r.opciones[op]}
                            for jid, op in r.voto2.items() if jid in r.voto1 and r.voto1[jid] != op]
            d.update(regla=r.regla, opcion_mayoritaria=r.opcion_mayoritaria,
                     defensores=[self.nombre(x) for x in r.defensores],
                     contraargumento=r.contraargumento, ia_pensando=r.ia_pensando)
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
        v = {"tipo": "estado", "vista": "jugador", "fase": self.fase.value,
             "yo": {"id": j.id, "nombre": j.nombre, "puntos": j.puntos}, "ronda": None}
        r = self.ronda
        if not r or self.fase == Fase.LOBBY:
            return v
        f = self.fase
        d = {"numero": r.numero, "categoria": r.categoria, "pregunta": r.pregunta,
             "opciones": r.opciones}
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
