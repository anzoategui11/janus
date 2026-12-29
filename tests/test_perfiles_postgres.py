"""Corre solo si está el PostgreSQL del programa principal."""

from dataclasses import replace
from datetime import UTC, datetime

import asyncpg
import pytest
from test_politicas_postgres import con_base

from janus.principal.perfiles.adaptadores.postgres import InteraccionesEnPostgres
from janus.principal.perfiles.dominio import Interaccion

UNA = Interaccion(1, 406, "H00003", datetime(2024, 12, 2, 18, 54, tzinfo=UTC), "Daniela Cufré", "Va al grano.\nCortés.")
OTRA = replace(UNA, id=2, fecha=datetime(2024, 11, 1, tzinfo=UTC))


def test_reemplaza_todo_o_nada():
    async def prueba(url, base):
        repositorio = InteraccionesEnPostgres(url)
        async with repositorio.abierto():
            await repositorio.reemplazar([UNA])
            await repositorio.reemplazar([UNA, OTRA])
            assert await repositorio.todas() == [OTRA, UNA]
            with pytest.raises(asyncpg.UniqueViolationError):
                await repositorio.reemplazar([OTRA, OTRA])
            assert await repositorio.todas() == [OTRA, UNA]

    con_base(prueba)
