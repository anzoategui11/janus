"""Lo que el reporte de marketing necesita de afuera."""

from datetime import datetime
from typing import Protocol

from .dominio import Datos


class Fuente(Protocol):
    """Las consultas y la pauta de InmoPlus. Solo se leen."""

    def leer(self) -> Datos:
        """Todo, o un error. Lo que devuelve ya es anónimo."""
        ...


class Repositorio(Protocol):
    """La copia de Janus."""

    async def leer(self) -> tuple[datetime, Datos] | None:
        """La última copia y cuándo se hizo. None si todavía no hay."""
        ...

    async def ultima(self) -> datetime | None: ...

    async def guardar(self, datos: Datos, cuando: datetime) -> None:
        """Reemplaza la anterior. Si falla, queda la que había."""
        ...


class Redactor(Protocol):
    async def redactar(self, totales: str) -> str:
        """Un párrafo sobre esos totales. Puede equivocarse: hay que revisarlo."""
        ...
