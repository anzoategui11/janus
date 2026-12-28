"""Lo que el caso de uso necesita de afuera."""

from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from .dominio import Articulo, Etiqueta, Filtro


class FuenteNormativa(Protocol):
    """Un documento legal. Cada fuente nueva es otra clase con estos dos miembros."""

    norma: str

    def leer(self) -> list[Articulo]: ...


class Buscador(Protocol):
    async def buscar(self, consulta: str, filtro: Filtro) -> list[Articulo]: ...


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
