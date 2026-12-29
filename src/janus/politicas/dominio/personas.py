"""Quién es quién en InmoPlus, según el organigrama de Odoo."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Rol(StrEnum):
    SOCIO = "socio"
    DIRECTOR = "director"
    SUBDIRECTOR = "subdirector"
    OTRO = "otro"


class SinPermiso(Exception):
    pass


@dataclass(frozen=True)
class Persona:
    id: int  # el empleado
    nombre: str
    puesto: str
    rol: Rol
    usuario: int | None = None  # con el que figura en las cotizaciones
    jefe: int | None = None

    @property
    def aprueba_reglas(self) -> bool:
        return self.rol in (Rol.SOCIO, Rol.DIRECTOR)

    @property
    def conduce(self) -> bool:
        return self.rol in (Rol.DIRECTOR, Rol.SUBDIRECTOR)

    @property
    def conduce_ventas(self) -> bool:
        return self.conduce and self.puesto.endswith("de Ventas")


def equipo_de(persona: Persona, todas: Iterable[Persona]) -> set[int]:
    """Los usuarios de quienes dependen de esa persona, en cualquier nivel. Un socio no sigue alertas: no tiene."""
    if not persona.conduce:
        return set()
    todas = list(todas)
    dentro, antes = {persona.id}, 0
    while len(dentro) != antes:
        antes = len(dentro)
        dentro |= {p.id for p in todas if p.jefe in dentro}
    return {p.usuario for p in todas if p.id in dentro and p.usuario and p.id != persona.id}
