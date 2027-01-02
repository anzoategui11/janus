"""Los tres CSV que recibe Wonder, listos para abrir en un Excel en español."""

import csv
import io
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from ..dominio import Cuenta, Reporte

_CUENTA = ["Consultas", "Con cotización", "Conversiones", "Abiertas", "Tasa de cotización (%)", "Tasa de conversión (%)"]


def consultas(r: Reporte) -> bytes:
    return _archivo(
        ["Identificador", "Fecha de llegada", "Operación", "Origen", "Campaña", "Recibió cotización", "Estado", "Fecha de cierre"],
        (
            [c.id, c.llego, c.operacion, c.origen, c.campaña or "Sin campaña", "Sí" if c.cotizada else "No", c.estado, c.cerro]
            for c in r.consultas
        ),
    )


def campanas(r: Reporte) -> bytes:
    return _archivo(
        ["Campaña", *_CUENTA, "Pauta ($ sin IVA)", "Costo por consulta ($)", "Costo por conversión ($)"],
        ([c.nombre, *_cuenta(c.cuenta), c.pauta, c.costo_por_consulta, c.costo_por_conversion] for c in r.campañas),
    )


def origenes(r: Reporte) -> bytes:
    return _archivo(["Mes", "Origen", *_CUENTA], ([f"{mes:%Y-%m}", origen, *_cuenta(c)] for mes, origen, c in r.origenes_por_mes))


ARCHIVOS = {"consultas": consultas, "campanas": campanas, "origenes": origenes}


def _cuenta(c: Cuenta) -> list:
    return [c.consultas, c.cotizadas, c.convertidas, c.abiertas, c.tasa_de_cotizacion, c.tasa_de_conversion]


def _archivo(titulos: list[str], filas: Iterable[list]) -> bytes:
    salida = io.StringIO()
    hoja = csv.writer(salida, delimiter=";")
    hoja.writerow(titulos)
    hoja.writerows([_celda(v) for v in fila] for fila in filas)
    return salida.getvalue().encode("utf-8-sig")  # con la marca que Excel necesita para leer bien los acentos


def _celda(valor) -> str:
    match valor:
        case None:
            return ""
        case float() | Decimal():
            return f"{valor:.2f}".replace(".", ",")
        case date():
            return f"{valor:%d/%m/%Y}"
        case str() if valor.startswith(("=", "+", "-", "@", "\t", "\r")):
            # Odoo crea orígenes y campañas con lo que traiga un enlace: que Excel no los tome como fórmulas.
            return f"'{valor}"
        case _:
            return str(valor)
