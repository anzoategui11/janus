import asyncio

import pytest
from dobles import BuscadorFalso, ConversacionesFalsas, RedactorFalso, articulo

from janus.consultas_legales.dominio import Etiqueta, Filtro
from janus.consultas_legales.grafo import SIN_DATOS_SUFICIENTES
from janus.consultas_legales.grafo import armar_grafo as armar


def armar_grafo(buscador, redactor, conversaciones=None):
    return armar(buscador, redactor, conversaciones or ConversacionesFalsas())


def turno(grafo, pregunta, filtro=Filtro()):
    async def correr():
        return [
            e
            async for e in grafo.astream(
                {"conversacion": "1", "pregunta": pregunta, "filtro": filtro}, stream_mode="custom"
            )
        ]

    eventos = asyncio.run(correr())
    return {
        "etiqueta": [e["etiqueta"] for e in eventos if e["tipo"] == "etiqueta"][-1],
        "texto": "".join(e["texto"] for e in eventos if e["tipo"] == "texto"),
        "fuentes": [a.numero for e in eventos if e["tipo"] == "fuentes" for a in e["articulos"]],
        "partes": sum(e["tipo"] == "texto" for e in eventos),
    }


def test_responde_en_partes_y_muestra_solo_lo_citado():
    grafo = armar_grafo(
        BuscadorFalso(articulo("1197"), articulo("1198")), RedactorFalso("RESPUESTA\nSon dos años [art. 1198].")
    )
    r = turno(grafo, "¿Cuánto dura?")
    assert r["etiqueta"] is Etiqueta.RESPUESTA
    assert r["texto"] == "Son dos años [art. 1198]."
    assert r["fuentes"] == ["1198"]
    assert r["partes"] > 1


def test_una_cita_inventada_no_se_muestra_y_se_avisa():
    r = turno(armar_grafo(BuscadorFalso(articulo("1198")), RedactorFalso("RESPUESTA\nSí [art. 5000].")), "¿Puede?")
    assert "5000" not in r["texto"]
    assert "quité una cita" in r["texto"]
    assert "no cita ningún artículo" in r["texto"]


def test_repregunta_une_el_dato_y_vuelve_a_elegir_sin_preguntar_de_nuevo():
    buscador = BuscadorFalso(articulo("1222"))
    redactor = RedactorFalso(
        "FALTA_DATO\n¿Es vivienda o comercio?", "LEY_ABIERTA\nNo lo define [art. 1222].", "FALTA_DATO\n¿Cuál contrato?"
    )
    grafo = armar_grafo(buscador, redactor)
    r = turno(grafo, "¿Pueden desalojar?")
    assert (r["etiqueta"], r["fuentes"]) == (Etiqueta.FALTA_DATO, [])

    assert turno(grafo, "Vivienda")["etiqueta"] is Etiqueta.LEY_ABIERTA
    assert buscador.consultas[1][0] == "¿Pueden desalojar? Vivienda (desalojo)"
    assert Etiqueta.FALTA_DATO not in redactor.pedidos[1][1]

    # En la pregunta siguiente vuelve a estar disponible, y se busca sola y unida a las anteriores.
    assert turno(grafo, "¿Y el depósito?")["etiqueta"] is Etiqueta.FALTA_DATO
    assert Etiqueta.FALTA_DATO in redactor.pedidos[2][1]
    assert [c for c, _ in buscador.consultas[2:]] == [
        "¿Y el depósito? (depósito en garantía)",
        "¿Pueden desalojar? Vivienda ¿Y el depósito? (depósito en garantía, desalojo)",
    ]


def test_si_insiste_en_preguntar_no_se_muestra_la_segunda_pregunta():
    redactor = RedactorFalso("FALTA_DATO\n¿Uno?", "FALTA_DATO\n¿Dos?", "FALTA_DATO\n¿Tres?")
    grafo = armar_grafo(BuscadorFalso(articulo("1")), redactor)
    turno(grafo, "a")
    r = turno(grafo, "b")
    assert r["texto"] == SIN_DATOS_SUFICIENTES
    assert r["fuentes"] == ["1"]


def test_no_cubierta_usa_texto_fijo_y_nombra_el_filtro():
    def nuevo():
        return armar_grafo(BuscadorFalso(articulo("1")), RedactorFalso("NO_CUBIERTA\nPero supongo que sí."))

    r = turno(nuevo(), "¿Qué dice la ordenanza?")
    assert r["etiqueta"] is Etiqueta.NO_CUBIERTA
    assert "supongo" not in r["texto"] and "Código" in r["texto"]
    assert "filtro activo (libro 3)" in turno(nuevo(), "¿Y?", Filtro(libro="3"))["texto"]


def test_filtro_sin_resultados_no_llama_al_modelo():
    redactor = RedactorFalso()
    r = turno(armar_grafo(BuscadorFalso(), redactor), "¿Plazo?", Filtro(articulo="99999"))
    assert redactor.pedidos == []
    assert "filtro activo (artículo 99999)" in r["texto"]


def test_guarda_el_turno_y_otro_grafo_retoma_la_repregunta():
    guardadas = ConversacionesFalsas()
    turno(armar_grafo(BuscadorFalso(), RedactorFalso(), guardadas), "¿Plazo?", Filtro(libro="3"))
    guardado = guardadas.guardadas["1"][0]
    assert (guardado.pregunta, guardado.filtro.libro, guardado.etiqueta) == ("¿Plazo?", "3", Etiqueta.NO_CUBIERTA)

    turno(armar_grafo(BuscadorFalso(articulo("1")), RedactorFalso("FALTA_DATO\n¿Vivienda?"), guardadas), "¿Y si no?")
    buscador = BuscadorFalso(articulo("1"))
    turno(armar_grafo(buscador, RedactorFalso("RESPUESTA\nSí [art. 1]."), guardadas), "Sí")
    assert buscador.consultas[0][0] == "¿Y si no? Sí"
    assert guardadas.guardadas["1"][-1].citadas


def test_un_turno_que_falla_no_se_guarda():
    guardadas = ConversacionesFalsas()
    with pytest.raises(IndexError):  # El redactor no tiene qué responder.
        turno(armar_grafo(BuscadorFalso(articulo("1")), RedactorFalso(), guardadas), "¿Plazo?")
    assert guardadas.guardadas == {}


def test_el_historial_conserva_la_etiqueta_para_que_el_modelo_la_repita():
    redactor = RedactorFalso("RESPUESTA\nSí [art. 1].", "RESPUESTA\nNo [art. 1].")
    grafo = armar_grafo(BuscadorFalso(articulo("1")), redactor)
    turno(grafo, "¿Puede?")
    turno(grafo, "¿Y si no?")
    assert redactor.historiales == [[], [("persona", "¿Puede?"), ("janus", "RESPUESTA\nSí [art. 1].")]]
