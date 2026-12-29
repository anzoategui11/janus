import json

from dobles import BuscadorFalso, ConversacionesFalsas, RedactorFalso, articulo
from fastapi.testclient import TestClient

from janus.consultas_legales.api import crear_api
from janus.consultas_legales.cli import cambiar_filtro, eventos, preguntar
from janus.consultas_legales.grafo import armar_grafo


def test_api_y_linea_de_comandos_de_punta_a_punta(capsys):
    buscador = BuscadorFalso(articulo("1198", "Plazo. Dos años."))
    guardadas = ConversacionesFalsas()
    grafo = armar_grafo(buscador, RedactorFalso("RESPUESTA\nDos años [art. 1198]."), guardadas)
    with TestClient(crear_api(grafo, guardadas)) as cliente:
        conversacion = preguntar(cliente, "¿Plazo?", "", {"libro": "3"})
        lista = cliente.get("/conversaciones").json()
        turnos = cliente.get(f"/conversaciones/{conversacion}").json()
        assert cliente.get("/conversaciones/otra").status_code == 404
    assert [(c["id"], c["titulo"]) for c in lista] == [(conversacion, "¿Plazo?")]
    assert (turnos[0]["respuesta"], turnos[0]["articulos"][0]["numero"]) == ("Dos años [art. 1198].", "1198")
    salida = capsys.readouterr().out
    assert conversacion
    assert "Dos años [art. 1198]." in salida and "Fuentes:" in salida
    assert buscador.consultas[0][1].libro == "3"


def test_un_error_no_muestra_detalles_internos():
    class BuscadorRoto:
        async def buscar(self, consulta, filtro):
            raise RuntimeError("clave secreta")

    guardadas = ConversacionesFalsas()
    with TestClient(crear_api(armar_grafo(BuscadorRoto(), RedactorFalso(), guardadas), guardadas)) as cliente:
        respuesta = cliente.post("/consultas", json={"pregunta": "hola"})
    assert "clave secreta" not in respuesta.text
    assert [tipo for tipo, _ in eventos(iter(respuesta.text.splitlines()))] == ["inicio", "error"]


def test_filtro_de_la_linea_de_comandos():
    filtro = {}
    assert "artículo 1198" in cambiar_filtro(filtro, " articulo 1198")
    cambiar_filtro(filtro, "capítulo Locación")
    assert filtro == {"articulo": "1198", "capitulo": "Locación"}
    cambiar_filtro(filtro, "cualquiera 3")
    assert len(filtro) == 2
    cambiar_filtro(filtro, "borrar")
    assert json.dumps(filtro) == "{}"
