"""Qué puede decir una regla y cómo se compara con una oferta. Sin LLM: la misma oferta da siempre el mismo resultado.

Los datos y las comparaciones son una lista cerrada. Lo que una política dice y no entra acá no se automatiza.
"""

import calendar
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum


class Operacion(StrEnum):
    COMPRAVENTA_RESIDENCIAL = "compraventa_residencial"
    COMPRAVENTA_COMERCIAL = "compraventa_comercial"
    ALQUILER_RESIDENCIAL = "alquiler_residencial"
    ALQUILER_COMERCIAL = "alquiler_comercial"
    TASACION = "tasacion"


class Dato(StrEnum):
    HONORARIOS = "honorarios"
    MESES_DE_VALIDEZ = "meses_de_validez"  # del envío al vencimiento
    ASESOR_DE_LICENCIA = "asesor_de_licencia"  # el día del envío
    ASESOR_DEL_EQUIPO = "asesor_del_equipo"  # el equipo que corresponde a la operación


class Comparacion(StrEnum):
    ES = "es"
    DISTINTO_DE = "distinto_de"
    MAYOR_QUE = "mayor_que"
    MENOR_QUE = "menor_que"


COMPARACIONES = {
    Dato.HONORARIOS: {Comparacion.DISTINTO_DE, Comparacion.MAYOR_QUE, Comparacion.MENOR_QUE},
    Dato.MESES_DE_VALIDEZ: {Comparacion.MAYOR_QUE, Comparacion.MENOR_QUE},
    Dato.ASESOR_DE_LICENCIA: {Comparacion.ES},
    Dato.ASESOR_DEL_EQUIPO: {Comparacion.ES},
}
_VENTAS = {Operacion.COMPRAVENTA_RESIDENCIAL, Operacion.COMPRAVENTA_COMERCIAL}
_ALQUILERES = {Operacion.ALQUILER_RESIDENCIAL, Operacion.ALQUILER_COMERCIAL}
_REDONDEO = Decimal(1)  # pesos


class ReglaInvalida(ValueError):
    pass


class FaltaDato(Exception):
    """La oferta no trae lo que la regla necesita. No es lo mismo que cumplirla."""


@dataclass(frozen=True)
class Importe:
    """Un importe fijo en pesos, o un porcentaje del precio o de varios meses de alquiler."""

    pesos: str | None = None
    porcentaje: str | None = None
    de: str | None = None  # "precio" o "alquiler"
    meses: int = 1

    def __post_init__(self):
        fijo = self.pesos is not None
        if fijo == (self.porcentaje is not None) or (not fijo and self.de not in ("precio", "alquiler")):
            raise ReglaInvalida("Un importe es en pesos o es un porcentaje del precio o del alquiler.")
        if _numero(self.pesos if fijo else self.porcentaje) <= 0 or not _entero(self.meses) or self.meses < 1:
            raise ReglaInvalida("Los números de un importe son mayores que cero.")
        if self.meses > 1 and self.de != "alquiler":
            raise ReglaInvalida("Los meses solo valen para un alquiler.")

    def calcular(self, oferta: "Oferta") -> Decimal:
        if self.pesos is not None:
            return Decimal(self.pesos)
        base = oferta.precio if self.de == "precio" else oferta.alquiler
        if base is None:
            raise FaltaDato(f"No se encontró el {self.de} de la propiedad en pesos.")
        return base * Decimal(self.porcentaje) / 100 * self.meses


@dataclass(frozen=True)
class Regla:
    cita: str  # tal como está en el documento
    dato: Dato
    comparacion: Comparacion
    valor: bool | int | Importe
    para: tuple[Operacion, ...] = ()  # vacío: todas

    def __post_init__(self):
        if not self.cita.strip():
            raise ReglaInvalida("Falta la cita.")
        if self.comparacion not in COMPARACIONES[self.dato]:
            raise ReglaInvalida(f"{self.dato} no se puede comparar con {self.comparacion}.")
        if self.dato is Dato.HONORARIOS:
            self._revisar_honorarios()
        elif self.dato is Dato.MESES_DE_VALIDEZ:
            if not _entero(self.valor) or self.valor < 1:
                raise ReglaInvalida("Los meses de validez son un número entero.")
        elif not isinstance(self.valor, bool):
            raise ReglaInvalida(f"{self.dato} es verdadero o falso.")

    def _revisar_honorarios(self) -> None:
        if not isinstance(self.valor, Importe) or not self.para:
            raise ReglaInvalida("Los honorarios llevan un importe y las operaciones a las que se aplican.")
        permitidas = {"precio": _VENTAS, "alquiler": _ALQUILERES}.get(self.valor.de, set(Operacion))
        if not set(self.para) <= permitidas:
            raise ReglaInvalida(f"El {self.valor.de} no corresponde a esas operaciones.")

    def se_aplica(self, oferta: "Oferta") -> bool:
        return not self.para or oferta.operacion in self.para

    def rompe(self, oferta: "Oferta") -> dict[str, str] | None:
        """Los valores que rompen la regla, para mostrarlos, o None si la oferta la cumple."""
        if self.dato is Dato.HONORARIOS:
            debido = self.valor.calcular(oferta)
            diferencia = oferta.honorarios - debido
            mal = {
                Comparacion.DISTINTO_DE: abs(diferencia) > _REDONDEO,
                Comparacion.MAYOR_QUE: diferencia > _REDONDEO,
                Comparacion.MENOR_QUE: diferencia < -_REDONDEO,
            }[self.comparacion]
            valores = {"Honorarios de la oferta": en_pesos(oferta.honorarios), "Según la política": en_pesos(debido)}
        elif self.dato is Dato.MESES_DE_VALIDEZ:
            limite = sumar_meses(oferta.enviada, self.valor)
            # Sin fecha de vencimiento, la oferta vale para siempre.
            mal = (
                oferta.vence is None or oferta.vence > limite
                if self.comparacion is Comparacion.MAYOR_QUE
                else oferta.vence is not None and oferta.vence < limite
            )
            valores = {
                "Enviada": f"{oferta.enviada:%d/%m/%Y}",
                "Vence": f"{oferta.vence:%d/%m/%Y}" if oferta.vence else "Sin fecha",
                "Límite": f"{limite:%d/%m/%Y}",
            }
        else:
            real = getattr(oferta, self.dato.value)
            if real is None:
                raise FaltaDato("Odoo no dice quién es el asesor o a qué equipo pertenece.")
            mal = real is self.valor
            valores = {"Asesor": oferta.asesor} | {
                Dato.ASESOR_DE_LICENCIA: {"Enviada": f"{oferta.enviada:%d/%m/%Y}"},
                Dato.ASESOR_DEL_EQUIPO: {"Operación": oferta.operacion.replace("_", " ")},
            }[self.dato]
        return valores if mal else None

    def como_dict(self) -> dict:
        valor = self.valor
        if isinstance(valor, Importe):
            valor = {k: v for k, v in asdict(valor).items() if v is not None and (k, v) != ("meses", 1)}
        return {
            "cita": self.cita,
            "para": [str(o) for o in self.para],
            "alertar_si": {"dato": str(self.dato), str(self.comparacion): valor},
        }

    @classmethod
    def desde_dict(cls, datos: dict) -> "Regla":
        """Arma la regla o explica por qué no se puede. Acá entra lo que propone el LLM."""
        try:
            condicion = dict(datos["alertar_si"])
            dato = Dato(condicion.pop("dato"))
            [(comparacion, valor)] = condicion.items()
            if isinstance(valor, dict):
                valor = Importe(**{k: str(v) if k in ("pesos", "porcentaje") else v for k, v in valor.items()})
            para = tuple(sorted({Operacion(o) for o in datos.get("para") or []}))
            return cls(datos["cita"], dato, Comparacion(comparacion), valor, para)
        except ReglaInvalida:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise ReglaInvalida(f"No tiene la forma de una regla: {error}") from error


class Estado(StrEnum):
    ENVIADA = "enviada"
    CONFIRMADA = "confirmada"
    CANCELADA = "cancelada"


@dataclass(frozen=True)
class Oferta:
    """Una cotización de Ventas, con lo justo para compararla con las reglas."""

    id: int
    numero: str  # "S00150"
    operacion: Operacion
    asesor_id: int | None  # el usuario de Odoo
    asesor: str
    honorarios: Decimal
    precio: Decimal | None  # en pesos, como el alquiler
    alquiler: Decimal | None
    enviada: date  # hora argentina
    vence: date | None
    asesor_de_licencia: bool | None
    asesor_del_equipo: bool | None
    estado: Estado = field(default=Estado.ENVIADA, compare=False)  # confirmarla no cambia lo ofrecido

    def confirmada_como(self, anterior: "Oferta") -> "Oferta":
        """Al confirmar, Odoo pisa la fecha de envío: vale la que ya se conocía."""
        return replace(
            self,
            enviada=anterior.enviada,
            asesor_de_licencia=anterior.asesor_de_licencia
            if self.asesor_id == anterior.asesor_id
            else self.asesor_de_licencia,
        )


def sumar_meses(desde: date, meses: int) -> date:
    anio, mes = divmod(desde.month - 1 + meses, 12)
    anio, mes = desde.year + anio, mes + 1
    return date(anio, mes, min(desde.day, calendar.monthrange(anio, mes)[1]))


def en_pesos(importe: Decimal) -> str:
    return "$ " + f"{importe:,.0f}".replace(",", ".")


def _entero(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _numero(valor) -> Decimal:
    try:
        numero = Decimal(valor)
    except (InvalidOperation, TypeError) as error:
        raise ReglaInvalida(f"{valor!r} no es un número.") from error
    if not numero.is_finite():
        raise ReglaInvalida(f"{valor!r} no es un número.")
    return numero
