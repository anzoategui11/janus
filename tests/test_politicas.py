"""Importar políticas, sin Drive ni PostgreSQL."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from janus.politicas.dominio.politica import Cambio, DocumentoDePolitica, Tipo
from janus.politicas.servicio.casos_de_uso import FuenteVacia, importar

GASTOS = DocumentoDePolitica("1", "gastos.txt", "Estamos gastando mucho.", datetime(2026, 12, 1, tzinfo=UTC), "https://a")
HORARIOS = replace(GASTOS, id="2", titulo="Horarios.txt", texto="Respetemos el descanso.")


class FuenteFalsa:
    def __init__(self, *documentos):
        self.documentos = documentos

    def leer(self):
        return list(self.documentos)


class RepositorioFalso:
    def __init__(self, *vigentes):
        self.documentos = {d.id: d for d in vigentes}

    async def vigentes(self):
        return list(self.documentos.values())

    async def guardar(self, cambios):
        for c in cambios:
            if c.tipo is Tipo.RETIRADO:
                del self.documentos[c.documento.id]
            else:
                self.documentos[c.documento.id] = c.documento


def correr(leidos, vigentes):
    repositorio = RepositorioFalso(*vigentes)
    return asyncio.run(importar(FuenteFalsa(*leidos), repositorio)), list(repositorio.documentos.values())


def test_la_primera_vez_todo_es_nuevo():
    assert correr([GASTOS, HORARIOS], []) == (
        [Cambio(Tipo.NUEVO, GASTOS), Cambio(Tipo.NUEVO, HORARIOS)],
        [GASTOS, HORARIOS],
    )


@pytest.mark.parametrize("campo", ["texto", "titulo"])
def test_nota_un_cambio(campo):
    otro = replace(GASTOS, **{campo: "Otra cosa"})
    assert correr([otro], [GASTOS]) == ([Cambio(Tipo.MODIFICADO, otro)], [otro])


def test_si_cambia_solo_la_fecha_no_hay_cambios():
    otra_fecha = replace(GASTOS, modificado=datetime(2026, 12, 9, tzinfo=UTC))
    assert correr([otra_fecha], [GASTOS]) == ([], [GASTOS])


def test_lo_que_ya_no_esta_se_retira():
    assert correr([GASTOS], [GASTOS, HORARIOS]) == ([Cambio(Tipo.RETIRADO, HORARIOS)], [GASTOS])


def test_una_fuente_vacia_no_borra_nada():
    with pytest.raises(FuenteVacia):
        correr([], [GASTOS])
