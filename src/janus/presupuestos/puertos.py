"""Lo que los presupuestos necesitan de afuera. El modelo de parecido está en el dominio, que es quien lo usa."""

from dataclasses import dataclass
from typing import Protocol

from .dominio import Operacion, Parecidas, TipoDeOperacion


class Operaciones(Protocol):
    """Las órdenes de InmoPlus. Solo se leen."""

    def cotizacion(self, numero: str) -> Operacion:
        """La de ese número, en cualquier estado. NoSePuedeComparar si no existe o no es de una propiedad."""
        ...

    def confirmadas(self, tipo: TipoDeOperacion) -> list[Operacion]: ...


@dataclass(frozen=True)
class Etiqueta:
    """Una nota en la que alguien etiquetó a Janus."""

    mensaje: int
    orden: int
    numero: str
    autor: int


class Etiquetas(Protocol):
    def pendientes(self, mensaje: int | None = None) -> list[Etiqueta]:
        """Las que Janus todavía no respondió: todas, o solo la de ese mensaje."""
        ...

    def responder(self, etiqueta: Etiqueta, respuesta: Parecidas | str) -> None:
        """Con una nota interna que avisa a quien etiquetó."""
        ...
