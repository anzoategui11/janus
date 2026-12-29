"""Lo que el caso de uso necesita de afuera."""

from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from .dominio import Articulo, Conversacion, Etiqueta, Filtro, Turno


class FuenteNormativa(Protocol):
    """Un documento legal. Cada fuente nueva es otra clase con estos dos miembros."""

    norma: str

    def leer(self) -> list[Articulo]: ...


class Buscador(Protocol):
    async def buscar(self, consulta: str, filtro: Filtro) -> list[Articulo]: ...


class Conversaciones(Protocol):
    async def turnos(self, conversacion: str) -> list[Turno]:
        """Del más viejo al más nuevo. Vacía si la conversación no existe."""
        ...

    async def agregar(self, conversacion: str, turno: Turno) -> None: ...

    async def listar(self) -> list[Conversacion]:
        """Primero la que se usó hace menos."""
        ...


class Redactor(Protocol):
    async def reformular(self, historial: Sequence[tuple[str, str]], pregunta: str) -> str:
        """Convierte una pregunta de seguimiento en una que se entiende sola."""
        ...

    def redactar(
        self,
        historial: Sequence[tuple[str, str]],
        pregunta: str,
        articulos: Sequence[Articulo],
        etiquetas: Sequence[Etiqueta],
    ) -> AsyncIterator[str]:
        """La primera línea es la etiqueta; después va el texto."""
        ...
