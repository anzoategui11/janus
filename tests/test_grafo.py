import asyncio

from dobles import BuscadorFalso, RedactorFalso, articulo

from janus.consultas_legales.dominio import Etiqueta, Filtro
from janus.consultas_legales.grafo import SIN_DATOS_SUFICIENTES, armar_grafo


def turno(grafo, pregunta, filtro=Filtro()):
    async def correr():
        return [
            e
            async for e in grafo.astream(
                {"pregunta": pregunta, "filtro": filtro}, {"configurable": {"thread_id": "1"}}, stream_mode="custom"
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
    assert redactor.reformuladas == []  # Sin llamada extra al modelo.

    # En la pregunta siguiente vuelve a estar disponible, y se reformula por ser de seguimiento.
    assert turno(grafo, "¿Y el depósito?")["etiqueta"] is Etiqueta.FALTA_DATO
    assert Etiqueta.FALTA_DATO in redactor.pedidos[2][1]
    assert buscador.consultas[2][0] == "reformulada: ¿Y el depósito? (depósito en garantía)"


def test_si_insiste_en_preguntar_no_se_muestra_la_segunda_pregunta():
    redactor = RedactorFalso("FALTA_DATO\n¿Uno?", "FALTA_DATO\n¿Dos?", "FALTA_DATO\n¿Tres?")
    grafo = armar_grafo(BuscadorFalso(articulo("1")), redactor)
    turno(grafo, "a")
    r = turno(grafo, "b")
    assert r["texto"] == SIN_DATOS_SUFICIENTES
    assert r["fuentes"] == ["1"]


def test_no_cubierta_usa_texto_fijo_y_nombra_el_filtro():
    def armar():
        return armar_grafo(BuscadorFalso(articulo("1")), RedactorFalso("NO_CUBIERTA\nPero supongo que sí."))

    r = turno(armar(), "¿Qué dice la ordenanza?")
    assert r["etiqueta"] is Etiqueta.NO_CUBIERTA
    assert "supongo" not in r["texto"] and "Código" in r["texto"]
    assert "filtro activo (libro 3)" in turno(armar(), "¿Y?", Filtro(libro="3"))["texto"]


def test_filtro_sin_resultados_no_llama_al_modelo():
    redactor = RedactorFalso()
    r = turno(armar_grafo(BuscadorFalso(), redactor), "¿Plazo?", Filtro(articulo="99999"))
    assert redactor.pedidos == []
    assert "filtro activo (artículo 99999)" in r["texto"]
