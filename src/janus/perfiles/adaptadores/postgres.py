"""Copia de las interacciones en PostgreSQL. No guarda versiones: ninguna historia las necesita."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import astuple

import asyncpg

from ..dominio import Interaccion

_TABLA = """
CREATE TABLE IF NOT EXISTS interacciones (
    id bigint PRIMARY KEY,
    cliente bigint NOT NULL,
    cotizacion text NOT NULL,
    fecha timestamptz NOT NULL,
    autor text NOT NULL,
    texto text NOT NULL
)
"""


class InteraccionesEnPostgres:
    def __init__(self, url: str):
        self._url = url

    @asynccontextmanager
    async def abierto(self) -> AsyncIterator[None]:
        self._base = await asyncpg.connect(self._url, timeout=10, command_timeout=30)
        try:
            await self._base.execute(_TABLA)
            yield
        finally:
            await self._base.close()

    async def todas(self) -> list[Interaccion]:
        filas = await self._base.fetch(
            "SELECT id, cliente, cotizacion, fecha, autor, texto FROM interacciones ORDER BY fecha, id"
        )
        return [Interaccion(**f) for f in filas]

    async def reemplazar(self, interacciones: Sequence[Interaccion]) -> None:
        async with self._base.transaction():
            await self._base.execute("DELETE FROM interacciones")
            await self._base.executemany(
                "INSERT INTO interacciones (id, cliente, cotizacion, fecha, autor, texto) VALUES ($1, $2, $3, $4, $5, $6)",
                [astuple(i) for i in interacciones],
            )
