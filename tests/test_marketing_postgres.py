"""Corre solo si está el PostgreSQL del programa principal."""

from dataclasses import replace
from datetime import timedelta

import asyncpg
import pytest
from test_marketing import AHORA, DATOS
from test_politicas_postgres import con_base

from janus.marketing.adaptadores.postgres import DatosEnPostgres


def test_reemplaza_la_copia_o_deja_la_anterior():
    async def prueba(url, base):
        repositorio = DatosEnPostgres(url)
        await repositorio.preparar()
        assert await repositorio.leer() is None and await repositorio.ultima() is None
        await repositorio.guardar(DATOS, AHORA)
        nueva = replace(DATOS, consultas=DATOS.consultas[:2], avisos=())
        manana = AHORA + timedelta(days=1)
        await repositorio.guardar(nueva, manana)
        await repositorio.preparar()  # al reiniciar no se pierde nada
        cuando, datos = await repositorio.leer()
        assert cuando == manana == await repositorio.ultima()
        assert (set(datos.consultas), datos.pauta, datos.avisos) == (set(nueva.consultas), nueva.pauta, ())
        repetida = replace(DATOS, consultas=(DATOS.consultas[0],) * 2)
        with pytest.raises(asyncpg.UniqueViolationError):
            await repositorio.guardar(repetida, manana + timedelta(days=1))
        assert (await repositorio.leer())[0] == manana

    con_base(prueba)
