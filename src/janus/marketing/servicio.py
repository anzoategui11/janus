"""Casos de uso del reporte de marketing."""

import asyncio
import logging
from collections.abc import Callable
from datetime import date, datetime

from .dominio import Datos, Reporte, SinDatos, armar_reporte
from .presentacion import cifras_ajenas, totales
from .puertos import Fuente, Redactor, Repositorio

log = logging.getLogger(__name__)

_INTENTOS = 2


class FuenteVacia(Exception):
    """La fuente no devolvió ninguna consulta: parece un problema de acceso."""


class ResumenNoDisponible(Exception):
    pass


class Marketing:
    def __init__(self, fuente: Callable[[], Fuente], repositorio: Repositorio, redactor: Redactor | None):
        self._fuente, self._repositorio, self._redactor = fuente, repositorio, redactor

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

    async def resumen(self, mes: date) -> str:
        """Lo que propone el modelo, si todas sus cifras están en los datos. La persona lo revisa antes de usarlo."""
        if not self._redactor:
            raise ResumenNoDisponible("Falta la clave del modelo de lenguaje.")
        _, reporte = await self.reporte(mes)
        datos = totales(reporte)
        for _ in range(_INTENTOS):
            texto = " ".join((await self._redactor.redactar(datos)).split())
            if texto and not (ajenas := cifras_ajenas(texto, datos)):
                return texto
            log.warning("El resumen no sirve: %s", ajenas if texto else "vino vacío")
        raise ResumenNoDisponible("El modelo escribió cifras que no están en los datos.")
