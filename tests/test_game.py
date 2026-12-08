"""Tests de la lógica del juego. Ejecuta:  python -m pytest -q"""
import random

import pytest

from app import game as g
from app.game import Fase, Juego

PREGUNTAS = [
    {"categoria": "hipotetica", "pregunta": "¿A o B?", "opciones": ["A", "B", "C"]},
]


def juego_con(n, prob_infiltrado=0.0, preguntas=PREGUNTAS, semilla=1):
    g.PROB_INFILTRADO = prob_infiltrado
    j = Juego(preguntas, rng=random.Random(semilla))
    ids = [j.unir(f"J{i}").id for i in range(n)]
    return j, ids


def llegar_a_voto2(j, votos1):
    j.avanzar()                      # LOBBY -> VOTO1
    for jid, op in votos1.items():
        assert j.votar(jid, op)
    j.avanzar()                      # -> REVELACION
    j.avanzar()                      # -> VOTO2


def test_flujo_basico_sin_infiltrado():
    j, ids = juego_con(3)
    assert j.fase == Fase.LOBBY
    j.avanzar()
    assert j.fase == Fase.VOTO1 and j.ronda.infiltrado is None
    j.avanzar(); j.avanzar(); j.avanzar()
    assert j.fase == Fase.RESULTADO
    j.avanzar()
    assert j.fase == Fase.VOTO1 and j.ronda.numero == 2


def test_no_empieza_sin_jugadores():
    j = Juego(PREGUNTAS)
    assert j.avanzar() == "sin_jugadores"
    assert j.fase == Fase.LOBBY


def test_regla_ia_con_80_por_ciento():
    j, ids = juego_con(10)
    llegar_a_voto2(j, {jid: 0 for jid in ids})
    for jid in ids[:8]:
        j.votar(jid, 0)
    for jid in ids[8:]:
        j.votar(jid, 1)
    assert j.avanzar() == "pedir_ia"
    assert j.ronda.regla == "ia" and j.ronda.opcion_mayoritaria == 0


def test_regla_minoria_6_contra_4():
    j, ids = juego_con(10)
    llegar_a_voto2(j, {})
    for jid in ids[:6]:
        j.votar(jid, 0)
    for jid in ids[6:]:
        j.votar(jid, 2)
    assert j.avanzar() is None
    assert j.ronda.regla == "minoria"
    assert set(j.ronda.defensores) == set(ids[6:])


def test_empate_es_dividido():
    j, ids = juego_con(4)
    llegar_a_voto2(j, {})
    j.votar(ids[0], 0); j.votar(ids[1], 0); j.votar(ids[2], 1); j.votar(ids[3], 1)
    j.avanzar()
    assert j.ronda.regla == "dividido"


def test_sin_segundo_voto_usa_el_primero():
    j, ids = juego_con(5)
    llegar_a_voto2(j, {jid: 1 for jid in ids})
    assert j.avanzar() == "pedir_ia"
    assert j.ronda.opcion_mayoritaria == 1


def test_votos_invalidos():
    j, ids = juego_con(2)
    assert not j.votar(ids[0], 0)          # en LOBBY no se vota
    j.avanzar()
    assert not j.votar(ids[0], 99)         # opción fuera de rango
    assert not j.votar("fantasma", 0)      # jugador inexistente


def test_infiltrado_y_caza_pillado():
    j, ids = juego_con(4, prob_infiltrado=1.0)
    j.avanzar()
    inf = j.ronda.infiltrado
    assert inf in ids
    # solo el infiltrado ve el secreto
    assert "secreto" in j.vista_jugador(inf)["ronda"]
    otros = [x for x in ids if x != inf]
    assert "secreto" not in j.vista_jugador(otros[0])["ronda"]
    assert "infiltrado" not in j.vista_pantalla()["ronda"]
    j.avanzar(); j.avanzar(); j.avanzar()  # -> RESULTADO
    j.avanzar()
    assert j.fase == Fase.CAZA
    for x in otros:
        assert j.sospechar(x, inf)
    assert not j.sospechar(inf, inf)       # no puedes votarte a ti mismo
    j.avanzar()
    assert j.fase == Fase.DESENMASCARADO and j.ronda.pillado is True
    assert all(j.jugadores[x].puntos == g.PUNTOS_CAZADOR for x in otros)
    assert j.vista_pantalla()["ronda"]["infiltrado"] == j.nombre(inf)


def test_infiltrado_libre_gana_puntos():
    j, ids = juego_con(4, prob_infiltrado=1.0)
    j.avanzar()
    inf = j.ronda.infiltrado
    j.avanzar(); j.avanzar(); j.avanzar(); j.avanzar()  # -> CAZA, nadie sospecha
    j.avanzar()
    assert j.ronda.pillado is False
    assert j.jugadores[inf].puntos == g.PUNTOS_INFILTRADO_LIBRE


def test_nunca_dos_infiltrados_seguidos():
    j, ids = juego_con(5, prob_infiltrado=1.0)
    historial = []
    numero_visto = 0
    for _ in range(40):                     # avanzamos muchas fases seguidas
        j.avanzar()
        if j.ronda and j.ronda.numero != numero_visto:
            numero_visto = j.ronda.numero
            historial.append(j.ronda.infiltrado is not None)
    assert len(historial) >= 5
    assert not any(a and b for a, b in zip(historial, historial[1:]))
    assert any(historial)                   # con prob 1.0 alguna ronda sí lo tiene


def test_sin_infiltrado_con_menos_de_3():
    j, ids = juego_con(2, prob_infiltrado=1.0)
    j.avanzar()
    assert j.ronda.infiltrado is None


def test_pregunta_quien_usa_nombres():
    preguntas = [{"categoria": "quien", "pregunta": "¿Quién…?", "opciones": None}]
    j, ids = juego_con(3, preguntas=preguntas)
    j.avanzar()
    assert sorted(j.ronda.opciones) == sorted(x.nombre for x in j.jugadores.values())


def test_nombres_repetidos_y_reconexion():
    j = Juego(PREGUNTAS)
    a = j.unir("Rafa")
    b = j.unir("rafa")
    assert b.nombre == "rafa 2"
    j.desconectar(a.id)
    assert j.unir("otro", a.id) is a and a.conectado


def test_fallback_sin_ia():
    j, ids = juego_con(3)
    llegar_a_voto2(j, {jid: 0 for jid in ids})
    j.avanzar()
    j.fallback_sin_ia()
    assert len(j.ronda.defensores) == 1 and not j.ronda.ia_pensando


def test_saltar_pregunta_solo_en_voto1():
    j, ids = juego_con(3)
    j.avanzar()
    j.saltar_pregunta()
    assert j.ronda.numero == 1 and j.fase == Fase.VOTO1
