"""La copia de los datos de marketing en PostgreSQL. Guarda solo la última, y un registro de cuándo se hizo cada una."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

import asyncpg

from ..dominio import Consulta, Datos, Estado

_TABLAS = """
CREATE TABLE IF NOT EXISTS copias_de_marketing (
    cuando timestamptz PRIMARY KEY,
    consultas integer NOT NULL,
    avisos text[] NOT NULL
);
CREATE TABLE IF NOT EXISTS consultas_de_marketing (
    id text PRIMARY KEY,
    llego date NOT NULL,
    operacion text NOT NULL,
    origen text NOT NULL,
    campaña text,
    cotizada boolean NOT NULL,
    estado text NOT NULL,
    cerro date
);
CREATE TABLE IF NOT EXISTS pauta_de_wonder (
    mes date PRIMARY KEY,
    importe numeric NOT NULL
)
"""


class DatosEnPostgres:
    def __init__(self, url: str):
        self._url = url

    async def preparar(self) -> None:
        async with self._conexion() as base:
            await base.execute(_TABLAS)

    async def ultima(self) -> datetime | None:
        async with self._conexion() as base:
            return await base.fetchval("SELECT max(cuando) FROM copias_de_marketing")

    async def leer(self) -> tuple[datetime, Datos] | None:
        # Las tres lecturas ven la misma copia, aunque en el medio se guarde otra.
        async with self._conexion() as base, base.transaction(isolation="repeatable_read", readonly=True):
            copia = await base.fetchrow("SELECT cuando, avisos FROM copias_de_marketing ORDER BY cuando DESC LIMIT 1")
            if not copia:
                return None
            consultas = await base.fetch("SELECT id, llego, operacion, origen, campaña, cotizada, estado, cerro FROM consultas_de_marketing")
            pauta = await base.fetch("SELECT mes, importe FROM pauta_de_wonder")
        return copia["cuando"], Datos(
            tuple(Consulta(**{**c, "estado": Estado(c["estado"])}) for c in consultas),
            {p["mes"]: p["importe"] for p in pauta},
            tuple(copia["avisos"]),
        )

    async def guardar(self, datos: Datos, cuando: datetime) -> None:
        async with self._conexion() as base, base.transaction():
            await base.execute("DELETE FROM consultas_de_marketing; DELETE FROM pauta_de_wonder")
            await base.executemany(
                "INSERT INTO consultas_de_marketing (id, llego, operacion, origen, campaña, cotizada, estado, cerro)"
                " VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
                [(c.id, c.llego, c.operacion, c.origen, c.campaña, c.cotizada, c.estado, c.cerro) for c in datos.consultas],
            )
            await base.executemany("INSERT INTO pauta_de_wonder (mes, importe) VALUES ($1, $2)", list(datos.pauta.items()))
            await base.execute("INSERT INTO copias_de_marketing VALUES ($1, $2, $3)", cuando, len(datos.consultas), list(datos.avisos))

    @asynccontextmanager
    async def _conexion(self) -> AsyncIterator[asyncpg.Connection]:
        base = await asyncpg.connect(self._url, timeout=10, command_timeout=30)
        try:
            yield base
        finally:
            await base.close()
