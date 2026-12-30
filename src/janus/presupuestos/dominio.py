"""Qué operaciones pasadas se parecen a la de una cotización. No depende de Odoo ni del modelo que mide el parecido."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

MAXIMO = 5


class TipoDeOperacion(StrEnum):
    VENTA_RESIDENCIAL = "Venta residencial"
    VENTA_COMERCIAL = "Venta comercial"
    ALQUILER_RESIDENCIAL = "Alquiler residencial"
    ALQUILER_COMERCIAL = "Alquiler comercial"

    @property
    def es_alquiler(self) -> bool:
        return self in (self.ALQUILER_RESIDENCIAL, self.ALQUILER_COMERCIAL)


class Variable(StrEnum):
    """Lo que se compara entre dos operaciones."""

    M2 = "superficie"
    BARRIO = "barrio"
    TIPO = "tipo de propiedad"
    ANTIGUEDAD = "antigüedad"
    FECHA = "fecha"


@dataclass(frozen=True)
class Propiedad:
    """Un dato que la ficha no dice queda en None."""

    codigo: str
    nombre: str
    tipo: str | None  # "Depto 3 amb": ya incluye los ambientes
    barrio: str | None
    m2: float | None
    antiguedad: int | None  # en años


@dataclass(frozen=True)
class Operacion:
    """Una orden de Odoo por la venta o el alquiler de una propiedad, cerrada o en curso."""

    id: int
    numero: str
    tipo: TipoDeOperacion
    fecha: date
    cliente: str
    propiedad: Propiedad
    precio: Decimal | None  # en dólares si es una venta, en pesos por mes si es un alquiler
    precio_publicado: bool = False  # la orden no dice el de cierre y se tomó el de la ficha

    def valor(self, variable: Variable) -> float | str | date | None:
        p = self.propiedad
        return {
            Variable.M2: p.m2,
            Variable.BARRIO: p.barrio,
            Variable.TIPO: p.tipo,
            Variable.ANTIGUEDAD: p.antiguedad,
            Variable.FECHA: self.fecha,
        }[variable]


class NoSePuedeComparar(Exception):
    """El mensaje dice por qué, para mostrárselo a la persona."""


class ModeloDeParecido(Protocol):
    """Se puede cambiar por otro sin tocar el resto."""

    def distancias(
        self, buscada: Operacion, candidatas: Sequence[Operacion], variables: Sequence[Variable]
    ) -> Sequence[float]:
        """Una por candidata: menos es más parecida. Todas tienen precio y un valor en cada variable."""
        ...


@dataclass(frozen=True)
class Parecidas:
    buscada: Operacion
    operaciones: tuple[Operacion, ...]  # la más parecida primero
    faltan: tuple[Variable, ...]  # lo que no dice la ficha de la buscada y no se pudo comparar


def buscar_parecidas(buscada: Operacion, confirmadas: Sequence[Operacion], modelo: ModeloDeParecido) -> Parecidas:
    """Ninguna variable tiene que coincidir: el modelo decide cuánto pesa cada una."""
    variables = [v for v in Variable if buscada.valor(v) is not None]
    faltan = tuple(v for v in Variable if v not in variables)
    if variables == [Variable.FECHA]:
        raise NoSePuedeComparar(f"La ficha de {buscada.propiedad.codigo} no dice {en_lista(faltan)}, así que no hay qué comparar.")
    candidatas = [
        o
        for o in confirmadas
        if o.id != buscada.id
        and o.tipo == buscada.tipo
        and o.precio
        and all(o.valor(v) is not None for v in variables)
    ]
    if not candidatas:
        return Parecidas(buscada, (), faltan)
    distancias = modelo.distancias(buscada, candidatas, variables)
    # Si dos quedan igual de cerca, va primero la más nueva.
    orden = sorted(zip(distancias, candidatas, strict=True), key=lambda par: (par[0], -par[1].fecha.toordinal(), -par[1].id))
    return Parecidas(buscada, tuple(o for _, o in orden[:MAXIMO]), faltan)


def en_lista(nombres: Sequence[str]) -> str:
    *primeros, ultimo = nombres
    return f"{', '.join(primeros)} ni {ultimo}" if primeros else str(ultimo)
