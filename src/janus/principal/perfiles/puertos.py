"""Lo que los perfiles necesitan de afuera."""

from collections.abc import Sequence
from typing import Protocol

from .dominio import Interaccion


class FuenteDeInteracciones(Protocol):
    """Los comentarios de InmoPlus. Solo se leen."""

    def leer(self) -> list[Interaccion]:
        """Todas, o un error."""
        ...


class RepositorioDeInteracciones(Protocol):
    """La copia de Janus."""

    async def todas(self) -> list[Interaccion]:
        """De la más vieja a la más nueva."""
        ...

    async def reemplazar(self, interacciones: Sequence[Interaccion]) -> None:
        """Deja solo estas. Si falla, queda lo que había."""
        ...
