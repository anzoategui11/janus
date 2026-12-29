"""Copia de los documentos en PostgreSQL, un renglón por versión."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

import asyncpg

from ..dominio import Cambio, DocumentoDePolitica, Tipo

_TABLA = """
CREATE TABLE IF NOT EXISTS documentos_de_politicas (
    version bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    documento text NOT NULL,
    titulo text NOT NULL,
    texto text NOT NULL,
    modificado timestamptz NOT NULL,
    enlace text NOT NULL,
    desde timestamptz NOT NULL DEFAULT now(),
    hasta timestamptz  -- vacío en la versión vigente
);
CREATE UNIQUE INDEX IF NOT EXISTS una_version_vigente ON documentos_de_politicas (documento) WHERE hasta IS NULL;
"""


class DocumentosEnPostgres:
    def __init__(self, url: str):
        self._url = url

    @asynccontextmanager
    async def abierto(self) -> AsyncIterator[None]:
        self._base = await asyncpg.connect(self._url, timeout=10, command_timeout=10)
        try:
            await self._base.execute(_TABLA)
            yield
        finally:
            await self._base.close()

    async def vigentes(self) -> list[DocumentoDePolitica]:
        filas = await self._base.fetch(
            "SELECT documento AS id, titulo, texto, modificado, enlace"
            " FROM documentos_de_politicas WHERE hasta IS NULL ORDER BY titulo"
        )
        return [DocumentoDePolitica(**f) for f in filas]

    async def guardar(self, cambios: Sequence[Cambio]) -> None:
        async with self._base.transaction():
            for cambio in cambios:
                d = cambio.documento
                if cambio.tipo is not Tipo.NUEVO:
                    await self._base.execute(
                        "UPDATE documentos_de_politicas SET hasta = now() WHERE documento = $1 AND hasta IS NULL", d.id
                    )
                if cambio.tipo is not Tipo.RETIRADO:
                    await self._base.execute(
                        "INSERT INTO documentos_de_politicas (documento, titulo, texto, modificado, enlace)"
                        " VALUES ($1, $2, $3, $4, $5)",
                        d.id, d.titulo, d.texto, d.modificado, d.enlace,
                    )
