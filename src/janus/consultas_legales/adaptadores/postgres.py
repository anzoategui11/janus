"""Conversaciones guardadas en PostgreSQL, un renglón por turno."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict

import asyncpg

from ..dominio import Articulo, Conversacion, Etiqueta, Filtro, Turno

_TABLA = """
CREATE TABLE IF NOT EXISTS turnos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversacion text NOT NULL,
    fecha timestamptz NOT NULL DEFAULT now(),
    pregunta text NOT NULL,
    filtro jsonb NOT NULL,
    etiqueta text NOT NULL,
    respuesta text NOT NULL,
    citadas boolean NOT NULL,
    articulos jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS turnos_por_conversacion ON turnos (conversacion, id);
"""


class ConversacionesEnPostgres:
    def __init__(self, url: str):
        self._url = url

    @asynccontextmanager
    async def abiertas(self) -> AsyncIterator[None]:
        """Mantiene la conexión mientras la API está en marcha."""
        async with asyncpg.create_pool(self._url, min_size=1, command_timeout=10, init=_leer_json) as self._base:
            await self._base.execute(_TABLA)
            yield

    async def turnos(self, conversacion: str) -> list[Turno]:
        filas = await self._base.fetch(
            "SELECT pregunta, filtro, etiqueta, respuesta, citadas, articulos"
            " FROM turnos WHERE conversacion = $1 ORDER BY id",
            conversacion,
        )
        return [_a_turno(f) for f in filas]

    async def agregar(self, conversacion: str, turno: Turno) -> None:
        await self._base.execute(
            "INSERT INTO turnos (conversacion, pregunta, filtro, etiqueta, respuesta, citadas, articulos)"
            " VALUES ($1, $2, $3, $4, $5, $6, $7)",
            conversacion,
            turno.pregunta,
            asdict(turno.filtro),
            turno.etiqueta,
            turno.respuesta,
            turno.citadas,
            [asdict(a) for a in turno.articulos],
        )

    async def listar(self) -> list[Conversacion]:
        filas = await self._base.fetch(
            "SELECT c.conversacion AS id, t.pregunta AS titulo, c.fecha FROM"
            " (SELECT conversacion, min(id) AS primero, max(fecha) AS fecha FROM turnos GROUP BY conversacion) c"
            " JOIN turnos t ON t.id = c.primero ORDER BY c.fecha DESC"
        )
        return [Conversacion(**f) for f in filas]


async def _leer_json(conexion: asyncpg.Connection) -> None:
    await conexion.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


def _a_turno(fila: asyncpg.Record) -> Turno:
    return Turno(
        pregunta=fila["pregunta"],
        filtro=Filtro(**fila["filtro"]),
        etiqueta=Etiqueta(fila["etiqueta"]),
        respuesta=fila["respuesta"],
        citadas=fila["citadas"],
        articulos=tuple(Articulo(**a | {"ubicacion": tuple(a["ubicacion"])}) for a in fila["articulos"]),
    )
