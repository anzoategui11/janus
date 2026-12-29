"""Lo que las políticas necesitan de afuera."""

from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime
from typing import Protocol, Self

from .dominio.mensajes import Evento
from .dominio.ofertas import Nota, OfertaRevisada
from .dominio.personas import Persona
from .dominio.politica import Cambio, DocumentoDePolitica, NoAutomatizable, Politica
from .dominio.reglas import Oferta, Regla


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


class InterpreteDePoliticas(Protocol):
    async def leer(self, documento: DocumentoDePolitica) -> tuple[list[Regla], list[NoAutomatizable]]:
        """Las reglas que se pueden comprobar y lo que no se puede automatizar, con su motivo."""
        ...


class Ventas(Protocol):
    """Las cotizaciones y las personas de InmoPlus. Solo se leen."""

    def ofertas(
        self, seguidas: Collection[int], envios: Mapping[int, date], desde: datetime | None
    ) -> list[Oferta]:
        """Las enviadas, las seguidas en cualquier estado y las que se confirmaron desde la última revisión.

        `envios` son las fechas de envío que Janus ya conoce: esas no se vuelven a calcular.
        """
        ...

    def personas(self) -> list[Persona]: ...


class Notas(Protocol):
    def publicar(self, oferta: Oferta, nota: Nota) -> None:
        """Deja una nota interna en la cotización, que el cliente no ve."""
        ...


class RepositorioDePoliticas(Protocol):
    async def obtener(self, documento: str) -> Politica | None: ...

    async def todas(self) -> list[Politica]: ...

    async def guardar(self, politica: Politica) -> None: ...


class RepositorioDeOfertas(Protocol):
    async def obtener(self, id: int) -> OfertaRevisada | None: ...

    async def todas(self) -> list[OfertaRevisada]: ...

    async def guardar(self, revisada: OfertaRevisada) -> None: ...


class UnidadDeTrabajo(Protocol):
    """Una transacción. Si se sale sin confirmar, no queda nada."""

    politicas: RepositorioDePoliticas
    ofertas: RepositorioDeOfertas
    eventos: list[Evento]  # los de lo que se guardó y confirmó

    async def __aenter__(self) -> Self: ...

    async def __aexit__(self, *error) -> None: ...

    async def confirmar(self) -> None: ...

    async def ultima_revision(self) -> datetime | None: ...

    async def anotar_revision(self, momento: datetime) -> None: ...
