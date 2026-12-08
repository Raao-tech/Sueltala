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


# ---------------------------------------------------------------- ajustes y relojes

def test_ajustes_validos_e_invalidos():
    j, _ = juego_con(1)
    j.cambiar_ajustes({"tiempo_voto": "30", "rondas": 5, "picante": 3, "preguntas_ia": 1})
    assert (j.ajustes.tiempo_voto, j.ajustes.rondas, j.ajustes.picante, j.ajustes.preguntas_ia) == (30, 5, 3, True)
    j.cambiar_ajustes({"tiempo_voto": 7, "rondas": "mucho", "inventado": 1})
    assert j.ajustes.tiempo_voto == 30 and j.ajustes.rondas == 5


def test_reloj_de_voto_avanza_solo():
    j, ids = juego_con(3)
    j.cambiar_ajustes({"tiempo_voto": 20})
    j.avanzar(ahora=1000)
    assert j.fase == Fase.VOTO1 and j.fin_fase == 1020
    assert j.tick(ahora=1010) is None
    assert j.tick(ahora=1020) == "cambio"
    assert j.fase == Fase.REVELACION


def test_sin_limite_no_avanza_solo():
    j, ids = juego_con(3)
    j.cambiar_ajustes({"tiempo_voto": 0, "tiempo_debate": 0})
    j.avanzar(ahora=0)
    assert j.fin_fase is None
    assert j.tick(ahora=10_000) is None and j.fase == Fase.VOTO1


def test_si_votan_todos_avanza_tras_la_gracia():
    j, ids = juego_con(3)
    j.cambiar_ajustes({"tiempo_voto": 0})          # incluso sin límite de tiempo
    j.avanzar(ahora=0)
    for jid in ids:
        j.votar(jid, 0)
    assert j.tick(ahora=5) == "cambio"            # empieza la cuenta atrás corta
    assert j.fin_fase == 5 + g.GRACIA_TODOS_VOTARON
    assert j.tick(ahora=5 + g.GRACIA_TODOS_VOTARON) == "cambio"
    assert j.fase == Fase.REVELACION


def test_reloj_de_debate():
    j, ids = juego_con(3)
    j.cambiar_ajustes({"tiempo_voto": 0, "tiempo_debate": 60})
    j.avanzar(ahora=0)
    j.avanzar(ahora=0)                            # -> REVELACION
    assert j.fin_fase == 60
    j.tick(ahora=60)
    assert j.fase == Fase.VOTO2


def test_partida_con_rondas_y_podio():
    j, ids = juego_con(3)
    j.cambiar_ajustes({"rondas": 5, "tiempo_voto": 0})
    for _ in range(100):
        if j.fase == Fase.FINAL:
            break
        j.avanzar()
    assert j.fase == Fase.FINAL and j.numero_ronda == 5
    v = j.vista_pantalla()
    assert len(v["final"]["podio"]) == 3
    assert "final" in j.vista_jugador(ids[0])
    j.avanzar()                                    # FINAL -> LOBBY con puntos a cero
    assert j.fase == Fase.LOBBY and all(x.puntos == 0 for x in j.jugadores.values())


def test_picante_filtra_preguntas():
    preguntas = [
        {"categoria": "hipotetica", "pregunta": "suave", "opciones": ["a", "b"], "picante": 1},
        {"categoria": "incomoda", "pregunta": "fuerte", "opciones": ["a", "b"], "picante": 3},
    ]
    j, ids = juego_con(2, preguntas=preguntas)
    j.cambiar_ajustes({"picante": 1})
    vistas = set()
    for _ in range(10):
        j.fase = Fase.LOBBY
        j.avanzar()
        vistas.add(j.ronda.pregunta)
    assert vistas == {"suave"}


def test_no_repite_preguntas_hasta_agotarlas():
    preguntas = [{"categoria": "hipotetica", "pregunta": f"p{i}", "opciones": ["a", "b"]} for i in range(5)]
    j, ids = juego_con(2, preguntas=preguntas)
    vistas = []
    for _ in range(5):
        j.fase = Fase.LOBBY
        j.avanzar()
        vistas.append(j.ronda.pregunta)
    assert len(set(vistas)) == 5


def test_preguntas_de_la_ia_se_usan():
    j, ids = juego_con(2)
    j.cambiar_ajustes({"preguntas_ia": True})
    g.PROB_PREGUNTA_IA = 1.0
    j.cola_ia.append({"categoria": "polemica", "pregunta": "¿IA?", "opciones": ["x", "y"], "origen": "ia"})
    j.avanzar()
    assert j.ronda.pregunta == "¿IA?" and j.ronda.origen == "ia"
    g.PROB_PREGUNTA_IA = 0.4


def test_titulos_veleta():
    j, ids = juego_con(3)
    llegar_a_voto2(j, {ids[0]: 0, ids[1]: 0, ids[2]: 1})
    j.votar(ids[2], 0)                              # cambia de opinión
    j.avanzar()
    titulos = {t["titulo"]: t["nombre"] for t in j.titulos()}
    assert titulos["🌪️ La veleta"] == j.nombre(ids[2])


def test_dilemas_con_mismo_texto_no_se_confunden():
    preguntas = [{"categoria": "dilema", "pregunta": "¿Qué prefieres?", "opciones": [f"a{i}", f"b{i}"]} for i in range(4)]
    j, ids = juego_con(2, preguntas=preguntas)
    vistas = []
    for _ in range(4):
        j.fase = Fase.LOBBY
        j.avanzar()
        vistas.append(tuple(j.ronda.opciones))
    assert len(set(vistas)) == 4


def test_bateria_real_es_valida():
    import json, pathlib
    preguntas = json.loads((pathlib.Path(__file__).parent.parent / "preguntas.json").read_text(encoding="utf-8"))
    assert len(preguntas) >= 100
    claves = set()
    for p in preguntas:
        assert p["categoria"] in {"hipotetica", "dilema", "incomoda", "polemica", "existencial", "uni", "quien", "amor", "examen"}
        if p["categoria"] == "examen":
            assert p["asignatura"] and 0 <= p["correcta"] < len(p["opciones"])
        assert p["picante"] in (1, 2, 3)
        if p["categoria"] != "quien":
            assert 2 <= len(p["opciones"]) <= 4
        assert Juego.clave(p) not in claves
        claves.add(Juego.clave(p))


# ---------------------------------------------------------------- preguntas de clase

CLASE = [{"categoria": "examen", "asignatura": "FBDD", "picante": 1, "pregunta": "¿σ es…?",
          "opciones": ["Selección", "Proyección", "Unión"], "correcta": 0}]


def test_pregunta_de_clase_baraja_y_puntua():
    j, ids = juego_con(3, preguntas=PREGUNTAS + CLASE)
    j.cambiar_ajustes({"clase": 50})
    for _ in range(30):                       # buscamos una ronda de clase
        j.fase = Fase.LOBBY
        j.avanzar()
        if j.ronda.correcta is not None:
            break
    r = j.ronda
    assert r.correcta is not None and r.opciones[r.correcta] == "Selección"
    j.votar(ids[0], r.correcta); j.votar(ids[1], r.correcta); j.votar(ids[2], (r.correcta + 1) % 3)
    j.avanzar(); j.avanzar(); j.avanzar()     # -> RESULTADO
    assert r.regla == "examen" and set(r.acertantes) == set(ids[:2])
    assert j.jugadores[ids[0]].puntos == g.PUNTOS_ACIERTO and j.jugadores[ids[2]].puntos == 0
    assert j.vista_jugador(ids[0])["ronda"]["acerte"] is True
    assert j.vista_pantalla()["ronda"]["correcta"] == r.correcta


def test_no_revela_la_correcta_antes_de_tiempo():
    j, ids = juego_con(3, preguntas=CLASE)
    j.cambiar_ajustes({"clase": 50})
    j.avanzar()
    assert "correcta" not in j.vista_pantalla()["ronda"]
    assert "correcta" not in j.vista_jugador(ids[0])["ronda"]
    j.avanzar()                               # REVELACION
    assert "correcta" not in j.vista_pantalla()["ronda"]


def test_clase_desactivada_no_salen():
    j, ids = juego_con(2, preguntas=PREGUNTAS + CLASE)
    j.cambiar_ajustes({"clase": 0})
    for _ in range(20):
        j.fase = Fase.LOBBY
        j.avanzar()
        assert j.ronda.correcta is None
