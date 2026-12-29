"""Una oferta revisada, con sus alertas.

Van juntas porque sus reglas las cruzan: hay una sola alerta abierta por oferta y política, una corrección la cierra y
ninguna se cierra sin corrección o motivo. De la oferta se guarda solo la última versión.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from .calendario import sumar_dias_habiles
from .mensajes import Evento, NotasPendientes
from .personas import Persona, SinPermiso, equipo_de
from .reglas import Dato, Estado, FaltaDato, Oferta, Regla

# La revisión es cada hora. El margen evita que unos segundos de diferencia sumen otra hora de espera.
GRACIA = timedelta(minutes=55)
DIAS_DEL_ASESOR = 2


@dataclass(frozen=True)
class ReglaVigente:
    """Una regla aprobada y el documento del que salió."""

    documento: str
    titulo: str
    enlace: str
    regla: Regla

    @property
    def clave(self) -> str:
        """Identifica la política aunque cambie su redacción o su número."""
        return f"{self.documento}:{self.regla.dato}"


class EstadoDeAlerta(StrEnum):
    ABIERTA = "abierta"
    CORREGIDA = "corregida"
    CON_MOTIVO = "con_motivo"
    CANCELADA = "cancelada"  # se canceló la oferta
    SIN_REGLA = "sin_regla"  # la oferta cambió y esa regla ya no está vigente


class AlertaCerrada(Exception):
    pass


@dataclass
class Alerta:
    id: int  # dentro de su oferta
    clave: str
    dato: Dato
    cita: str
    titulo: str
    enlace: str
    valores: dict[str, str]
    creada: datetime
    estado: EstadoDeAlerta = EstadoDeAlerta.ABIERTA
    cerrada: datetime | None = None
    cerrada_por: str = ""
    motivo: str = ""

    @property
    def abierta(self) -> bool:
        return self.estado is EstadoDeAlerta.ABIERTA

    @property
    def la_ve_la_direccion_desde(self) -> datetime:
        return sumar_dias_habiles(self.creada, DIAS_DEL_ASESOR)

    def cerrar(self, estado: EstadoDeAlerta, ahora: datetime, por: str = "", motivo: str = "") -> None:
        self.estado, self.cerrada, self.cerrada_por, self.motivo = estado, ahora, por, motivo


@dataclass(frozen=True)
class Nota:
    texto: str
    enlace: str = ""


@dataclass
class OfertaRevisada:
    oferta: Oferta
    alertas: list[Alerta] = field(default_factory=list)
    en_espera: dict[str, datetime] = field(default_factory=dict)  # lo que rompía la vez anterior, y desde cuándo
    documentos_vistos: set[str] = field(default_factory=set)
    sin_comprobar: dict[str, str] = field(default_factory=dict)  # título del documento y qué faltó
    notas: list[Nota] = field(default_factory=list)  # las que faltan publicar en Odoo
    eventos: list[Evento] = field(default_factory=list, compare=False)

    @property
    def hay_que_seguirla(self) -> bool:
        """Una enviada se sigue para enterarse si se cancela, por si después se vuelve a enviar."""
        return self.oferta.estado is Estado.ENVIADA or bool(self.en_espera) or any(a.abierta for a in self.alertas)

    def revisar(self, oferta: Oferta, vigentes: Iterable[ReglaVigente], ahora: datetime) -> None:
        if oferta.estado is Estado.CANCELADA:
            self._cancelar(oferta, ahora)
            return
        vigentes = list(vigentes)
        if oferta.estado is Estado.ENVIADA and self.oferta.estado is not Estado.ENVIADA:
            self.documentos_vistos = set()  # se volvió a enviar: se mira entera, aunque sea igual
        cambio = oferta != self.oferta or not self.documentos_vistos
        self.oferta = oferta
        # Una oferta que no cambió no se vuelve a mirar porque cambie una política que ya se le aplicó.
        a_mirar = [v for v in vigentes if cambio or v.documento not in self.documentos_vistos or v.clave in self.en_espera]
        if cambio:
            self.sin_comprobar = {}

        rotas: dict[str, tuple[ReglaVigente, dict[str, str]]] = {}
        dudosas = set()
        for vigente in a_mirar:
            if not vigente.regla.se_aplica(oferta) or vigente.clave in rotas:
                continue
            try:
                valores = vigente.regla.rompe(oferta)
            except FaltaDato as falta:
                dudosas.add(vigente.clave)
                self.sin_comprobar[vigente.titulo] = str(falta)
                continue
            if valores:
                rotas[vigente.clave] = vigente, valores

        cumplidas = {v.clave for v in a_mirar} - rotas.keys() - dudosas
        con_regla = {v.clave for v in vigentes}
        for alerta in self.alertas:
            if not alerta.abierta:
                continue
            if alerta.clave in rotas:
                vigente, alerta.valores = rotas[alerta.clave]
                alerta.cita = vigente.regla.cita
            elif alerta.clave in cumplidas:
                alerta.cerrar(EstadoDeAlerta.CORREGIDA, ahora)
                self._anotar(f"La oferta ya cumple la política «{alerta.titulo}». Janus cerró la alerta.")
            elif cambio and alerta.clave not in con_regla:  # sin cambios en la oferta, la alerta sigue
                alerta.cerrar(EstadoDeAlerta.SIN_REGLA, ahora)
                self._anotar(f"La oferta cambió y esa regla de «{alerta.titulo}» ya no rige. Janus cerró la alerta.")

        en_espera = {}
        for clave, (vigente, valores) in rotas.items():
            ultima = next((a for a in reversed(self.alertas) if a.clave == clave), None)
            if ultima and (ultima.abierta or (ultima.motivo and ultima.valores == valores)):
                continue  # ya se avisó, o alguien explicó justo esto
            desde = self.en_espera.get(clave)
            if desde and ahora - desde >= GRACIA:
                self._alertar(vigente, valores, ahora)
            else:
                en_espera[clave] = desde or ahora
        self.en_espera = en_espera
        self.documentos_vistos |= {v.documento for v in a_mirar}

    def cerrar_alerta(
        self, id: int, motivo: str, persona: Persona, todas: Iterable[Persona], ahora: datetime
    ) -> None:
        alerta = next((a for a in self.alertas if a.id == id), None)
        if not alerta or not alerta.abierta:
            raise AlertaCerrada("Esa alerta ya está cerrada.")
        if not self.puede_cerrar(alerta, persona, todas, ahora):
            raise SinPermiso("Cierran una alerta el asesor de la oferta o quien lo conduce, si ya la ve.")
        if not motivo.strip():
            raise ValueError("Para cerrar una alerta hace falta un motivo.")
        alerta.cerrar(EstadoDeAlerta.CON_MOTIVO, ahora, persona.nombre, motivo.strip())
        self._anotar(f"{persona.nombre} cerró la alerta por la política «{alerta.titulo}». Motivo: {alerta.motivo}")

    def puede_cerrar(self, alerta: Alerta, persona: Persona, todas: Iterable[Persona], ahora: datetime) -> bool:
        return alerta.abierta and self.la_ve(alerta, persona, todas, ahora)

    def la_ve(self, alerta: Alerta, persona: Persona, todas: Iterable[Persona], ahora: datetime) -> bool:
        """El responsable, siempre. Los directores del asesor, a los dos días hábiles o si se cerró con un motivo. Los socios, nunca."""
        if self.es_responsable(persona, todas):
            return True
        if self.oferta.asesor_id not in equipo_de(persona, todas):
            return False
        if alerta.abierta:
            return ahora >= alerta.la_ve_la_direccion_desde
        return alerta.estado is EstadoDeAlerta.CON_MOTIVO

    def es_responsable(self, persona: Persona, todas: Iterable[Persona]) -> bool:
        """El asesor. Si la oferta no tiene uno, o ya no está en el organigrama, la dirección de Ventas."""
        if any(p.usuario == self.oferta.asesor_id for p in todas if p.usuario):
            return persona.usuario == self.oferta.asesor_id
        return persona.conduce_ventas

    def _alertar(self, vigente: ReglaVigente, valores: dict[str, str], ahora: datetime) -> None:
        regla = vigente.regla
        self.alertas.append(
            Alerta(
                len(self.alertas) + 1, vigente.clave, regla.dato, regla.cita, vigente.titulo, vigente.enlace, valores, ahora
            )
        )
        detalle = ". ".join(f"{k}: {v}" for k, v in valores.items())
        self._anotar(
            f"Esta oferta no cumple la política «{vigente.titulo}»: «{regla.cita}»\n{detalle}.\n"
            "Si es una excepción, el asesor puede cerrar la alerta en Janus con un motivo.",
            vigente.enlace,
        )

    def _cancelar(self, oferta: Oferta, ahora: datetime) -> None:
        self.oferta, self.en_espera = oferta, {}
        for alerta in self.alertas:
            if alerta.abierta:
                alerta.cerrar(EstadoDeAlerta.CANCELADA, ahora)

    def _anotar(self, texto: str, enlace: str = "") -> None:
        self.notas.append(Nota(texto, enlace))
        self.eventos.append(NotasPendientes(self.oferta.id))
