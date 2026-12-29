"""Una política: lo que Janus entendió de un documento y lo que la gerencia aprobó.

Protege que ninguna regla entre en vigencia sin aprobación, que haya una sola versión vigente y que una versión
aprobada no se edite: se propone otra.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from .dominio import DocumentoDePolitica
from .personas import Persona, SinPermiso
from .reglas import Regla


class PropuestaVencida(Exception):
    """Lo que la persona estaba mirando ya cambió."""


@dataclass(frozen=True)
class NoAutomatizable:
    cita: str
    motivo: str


@dataclass(frozen=True)
class Version:
    numero: int
    reglas: tuple[Regla, ...]
    decidida_por: str = ""
    decidida: datetime | None = None


@dataclass
class Politica:
    documento: str
    titulo: str
    enlace: str
    texto_leido: str | None = None  # el que dio origen a lo último que se propuso
    no_automatizables: tuple[NoAutomatizable, ...] = ()
    propuesta: Version | None = None
    vigente: Version | None = None
    anteriores: list[Version] = field(default_factory=list)
    ultimo_numero: int = 0

    @property
    def reglas_vigentes(self) -> tuple[Regla, ...]:
        return self.vigente.reglas if self.vigente else ()

    def al_dia(self, documento: DocumentoDePolitica) -> bool:
        return (self.texto_leido, self.titulo) == (documento.texto, documento.titulo)

    def proponer(
        self, documento: DocumentoDePolitica, reglas: Iterable[Regla], no_automatizables: Iterable[NoAutomatizable]
    ) -> None:
        self.titulo, self.enlace, self.texto_leido = documento.titulo, documento.enlace, documento.texto
        self.no_automatizables = tuple(no_automatizables)
        self._proponer(tuple(reglas))

    def retirar(self) -> None:
        """El documento ya no está. Lo aprobado sigue hasta que la gerencia acepte dejarlo sin reglas."""
        self.texto_leido, self.no_automatizables = None, ()
        self._proponer(())

    def _proponer(self, reglas: tuple[Regla, ...]) -> None:
        self.propuesta = None
        if set(reglas) != set(self.reglas_vigentes):  # si son las mismas, ya están aprobadas
            self.ultimo_numero += 1
            self.propuesta = Version(self.ultimo_numero, reglas)

    def aprobar(self, version: int, elegidas: Iterable[int], persona: Persona, ahora: datetime) -> None:
        """Pone en vigencia las reglas elegidas de la propuesta, por su posición, y reemplaza a las anteriores."""
        propuesta = self._decidir(version, persona)
        elegidas = set(elegidas)
        if not elegidas <= set(range(len(propuesta.reglas))) or (propuesta.reglas and not elegidas):
            raise ValueError("Elegí al menos una de las reglas propuestas.")
        if self.vigente:
            self.anteriores.append(self.vigente)
        reglas = tuple(r for i, r in enumerate(propuesta.reglas) if i in elegidas)
        self.vigente, self.propuesta = Version(propuesta.numero, reglas, persona.nombre, ahora), None

    def rechazar(self, version: int, persona: Persona) -> None:
        self._decidir(version, persona)
        self.propuesta = None

    def _decidir(self, version: int, persona: Persona) -> Version:
        if not persona.aprueba_reglas:
            raise SinPermiso("Solo un socio o un director decide sobre las reglas.")
        if not self.propuesta or self.propuesta.numero != version:
            raise PropuestaVencida("La propuesta cambió o ya se decidió. Volvé a cargar la página.")
        return self.propuesta
