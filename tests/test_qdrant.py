import asyncio
from dataclasses import replace

import pytest
from dobles import ModeloFalso, articulo
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from janus.consultas_legales.adaptadores.embeddings import (
    EmbeddingsDePalabras,
    EmbeddingsDeSignificado,
)
from janus.consultas_legales.adaptadores.qdrant import COLECCION, NormasEnQdrant
from janus.consultas_legales.dominio import Filtro
from janus.embeddings.servicio import crear_servicio, modelo_palabras

ARTICULOS = [
    articulo("1198", "Plazo. El plazo de las locaciones será el establecido.", libro="3", capitulo="Locación"),
    articulo("1222", "Intimación de pago y desalojo de viviendas.", libro="3", capitulo="Locación"),
    articulo("2277", "Apertura de la sucesión por muerte.", libro="5", capitulo="Disposiciones generales."),
]


class FuenteFalsa:
    norma = "Código Civil y Comercial"

    def __init__(self, articulos):
        self.articulos = articulos

    def leer(self):
        return self.articulos


@pytest.fixture
def normas():
    # Pasa por el motor de embeddings real; solo el modelo de significado es falso.
    motor = TestClient(crear_servicio(ModeloFalso(), modelo_palabras()))
    normas = NormasEnQdrant(QdrantClient(":memory:"), EmbeddingsDeSignificado(motor), EmbeddingsDePalabras(motor))
    normas.cargar(FuenteFalsa(ARTICULOS))
    return normas


def buscar(normas, consulta, filtro=Filtro()):
    return asyncio.run(normas.buscar(consulta, filtro))


def test_encuentra_por_palabras_exactas_y_devuelve_el_articulo_completo(normas):
    assert ARTICULOS[1] in buscar(normas, "desalojos")[:2]


@pytest.mark.parametrize(
    ("filtro", "numeros"),
    [
        (Filtro(articulo="1198"), {"1198"}),
        (Filtro(capitulo="locacion"), {"1198", "1222"}),
        (Filtro(capitulo="Disposiciones Generales"), {"2277"}),
        (Filtro(libro="5"), {"2277"}),
        (Filtro(libro="5", capitulo="Locación"), set()),
    ],
)
def test_filtro_manual(normas, filtro, numeros):
    assert {a.numero for a in buscar(normas, "plazo", filtro)} == numeros


def test_mencionar_un_articulo_no_filtra(normas):
    assert len(buscar(normas, "¿qué dice el artículo 1198?")) == 3


def test_recargar_actualiza_y_borra_lo_derogado(normas):
    normas.cargar(FuenteFalsa([replace(ARTICULOS[0], texto="Plazo. Texto nuevo.")]))
    assert [a.texto for a in buscar(normas, "plazo")] == ["Plazo. Texto nuevo."]
    assert normas._cliente.count(COLECCION).count == 1
