"""Casos de uso del reporte de marketing."""

import asyncio
from collections.abc import Callable
from datetime import date, datetime

from .dominio import Datos, Reporte, SinDatos, armar_reporte
from .puertos import Fuente, Repositorio


class FuenteVacia(Exception):
    """La fuente no devolvió ninguna consulta: parece un problema de acceso."""


class Marketing:
    def __init__(self, fuente: Callable[[], Fuente], repositorio: Repositorio):
        self._fuente, self._repositorio = fuente, repositorio

    async def ultima_copia(self) -> datetime | None:
        return await self._repositorio.ultima()

    async def copiar(self, ahora: datetime) -> Datos:
        datos = await asyncio.to_thread(lambda: self._fuente().leer())
        if not datos.consultas:
            raise FuenteVacia("Odoo no devolvió ninguna consulta. No se cambió nada: revisá los permisos del usuario janus.")
        await self._repositorio.guardar(datos, ahora)
        return datos

    async def copia(self) -> tuple[datetime, Datos]:
        copia = await self._repositorio.leer()
        if not copia:
            raise SinDatos("Janus todavía no copió los datos de Odoo.")
        return copia

    async def reporte(self, mes: date) -> tuple[datetime, Reporte]:
        cuando, datos = await self.copia()
        return cuando, armar_reporte(datos, mes)
