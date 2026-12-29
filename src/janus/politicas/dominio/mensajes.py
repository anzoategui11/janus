"""Lo que viaja por el bus. Un comando pide y falla ante quien lo pidió. Un evento cuenta algo que ya pasó."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .personas import Persona
from .politica import DocumentoDePolitica
from .reglas import Oferta


@dataclass(frozen=True)
class Comando:
    pass


@dataclass(frozen=True)
class Evento:
    pass


@dataclass(frozen=True)
class AprobarPropuesta(Comando):
    documento: str
    version: int
    reglas: tuple[int, ...]  # por su posición en la propuesta
    persona: Persona
    ahora: datetime


@dataclass(frozen=True)
class RechazarPropuesta(Comando):
    documento: str
    version: int
    persona: Persona


@dataclass(frozen=True)
class RevisarOferta(Comando):
    oferta: Oferta
    ahora: datetime


@dataclass(frozen=True)
class CerrarAlerta(Comando):
    oferta: int
    alerta: int
    motivo: str
    persona: Persona
    personas: Sequence[Persona]
    ahora: datetime


@dataclass(frozen=True)
class DocumentoCambiado(Evento):
    documento: DocumentoDePolitica


@dataclass(frozen=True)
class DocumentoRetirado(Evento):
    documento: str


@dataclass(frozen=True)
class NotasPendientes(Evento):
    oferta: int
