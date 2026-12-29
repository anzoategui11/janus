"""Las tablas de la historia #2: documentos, un renglón por versión, y los agregados de reglas y ofertas."""

from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Self

import asyncpg
from pydantic import TypeAdapter

from ..dominio.mensajes import Evento
from ..dominio.ofertas import OfertaRevisada
from ..dominio.politica import Cambio, DocumentoDePolitica, Politica, Tipo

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


# json y no jsonb, que cambia el orden de los valores de una alerta.
_TABLAS_DE_CONTROL = """
CREATE TABLE IF NOT EXISTS politicas (documento text PRIMARY KEY, datos json NOT NULL);
CREATE TABLE IF NOT EXISTS ofertas_revisadas (oferta bigint PRIMARY KEY, datos json NOT NULL);
CREATE TABLE IF NOT EXISTS ultima_revision (unica boolean PRIMARY KEY DEFAULT true CHECK (unica), momento timestamptz NOT NULL);
"""


# Se arman una sola vez: si un tipo no se puede guardar, falla al arrancar y no con una conexión tomada.
_POLITICA, _OFERTA = TypeAdapter(Politica), TypeAdapter(OfertaRevisada)


class _Agregados[T]:
    """Un agregado por renglón, entero en JSON: siempre se lee y se guarda completo."""

    def __init__(self, base: asyncpg.Connection, tabla: str, clave: str, tipo: TypeAdapter[T], id: Callable[[T], object]):
        self._base, self._tabla, self._clave, self._tipo, self._id = base, tabla, clave, tipo, id
        self.guardados: list[T] = []

    async def obtener(self, id) -> T | None:
        # El bloqueo hace esperar a otra transacción que quiera cambiar el mismo.
        datos = await self._base.fetchval(f"SELECT datos FROM {self._tabla} WHERE {self._clave} = $1 FOR UPDATE", id)
        return datos and self._tipo.validate_json(datos)

    async def todas(self) -> list[T]:
        filas = await self._base.fetch(f"SELECT datos FROM {self._tabla} ORDER BY {self._clave}")
        return [self._tipo.validate_json(f["datos"]) for f in filas]

    async def guardar(self, agregado: T) -> None:
        await self._base.execute(
            f"INSERT INTO {self._tabla} ({self._clave}, datos) VALUES ($1, $2)"
            f" ON CONFLICT ({self._clave}) DO UPDATE SET datos = excluded.datos",
            self._id(agregado), self._tipo.dump_json(agregado, exclude={"eventos"}).decode(),
        )
        self.guardados.append(agregado)


class UnidadEnPostgres:
    def __init__(self, conexiones: asyncpg.Pool):
        self._conexiones = conexiones
        self.eventos: list[Evento] = []

    async def __aenter__(self) -> Self:
        self._base = await self._conexiones.acquire()
        self._abierta = True
        self._transaccion = self._base.transaction()
        self.politicas = _Agregados(self._base, "politicas", "documento", _POLITICA, lambda p: p.documento)
        self.ofertas = _Agregados(self._base, "ofertas_revisadas", "oferta", _OFERTA, lambda r: r.oferta.id)
        try:
            await self._transaccion.start()
        except BaseException:
            await self._conexiones.release(self._base)
            raise
        return self

    async def __aexit__(self, *error) -> None:
        try:
            if self._abierta:
                await self._transaccion.rollback()
        finally:
            await self._conexiones.release(self._base)

    async def confirmar(self) -> None:
        await self._transaccion.commit()
        self._abierta = False
        for revisada in self.ofertas.guardados:
            self.eventos += revisada.eventos
            revisada.eventos.clear()

    async def ultima_revision(self) -> datetime | None:
        return await self._base.fetchval("SELECT momento FROM ultima_revision")

    async def anotar_revision(self, momento: datetime) -> None:
        await self._base.execute(
            "INSERT INTO ultima_revision (momento) VALUES ($1) ON CONFLICT (unica) DO UPDATE SET momento = excluded.momento",
            momento,
        )


@asynccontextmanager
async def unidades(url: str) -> AsyncIterator[Callable[[], UnidadEnPostgres]]:
    async with asyncpg.create_pool(url, min_size=1, max_size=5, timeout=10, command_timeout=30) as conexiones:
        await conexiones.execute(_TABLAS_DE_CONTROL)
        yield lambda: UnidadEnPostgres(conexiones)
