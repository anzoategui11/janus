"""Lo que las políticas necesitan de afuera."""

from collections.abc import Sequence
from typing import Protocol

from .dominio import Cambio, DocumentoDePolitica


class FuenteDePoliticas(Protocol):
    """Los documentos de InmoPlus. Solo se leen."""

    def leer(self) -> list[DocumentoDePolitica]:
        """Todos, o un error. Si faltara uno, la importación lo daría por retirado."""
        ...


class RepositorioDeDocumentos(Protocol):
    """La copia de Janus. Conserva las versiones anteriores."""

    async def vigentes(self) -> list[DocumentoDePolitica]: ...

    async def guardar(self, cambios: Sequence[Cambio]) -> None:
        """Todos los cambios o ninguno."""
        ...
