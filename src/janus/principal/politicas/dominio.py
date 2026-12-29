"""Documentos de políticas tal como los escribió InmoPlus. No depende de Drive ni de PostgreSQL."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class DocumentoDePolitica:
    id: str  # el que tiene en la fuente
    titulo: str
    texto: str  # sin interpretar ni corregir
    modificado: datetime
    enlace: str


class Tipo(StrEnum):
    NUEVO = "nuevo"
    MODIFICADO = "modificado"
    RETIRADO = "retirado"  # se borró o se dejó de compartir


@dataclass(frozen=True)
class Cambio:
    tipo: Tipo
    documento: DocumentoDePolitica


def comparar(leidos: Iterable[DocumentoDePolitica], vigentes: Iterable[DocumentoDePolitica]) -> list[Cambio]:
    """Qué cambió desde la última importación. Que cambie solo la fecha no cuenta."""
    antes = {d.id: d for d in vigentes}
    cambios = []
    for documento in leidos:
        anterior = antes.pop(documento.id, None)
        if anterior is None:
            cambios.append(Cambio(Tipo.NUEVO, documento))
        elif (documento.titulo, documento.texto) != (anterior.titulo, anterior.texto):
            cambios.append(Cambio(Tipo.MODIFICADO, documento))
    return cambios + [Cambio(Tipo.RETIRADO, d) for d in antes.values()]
