"""Las consultas por propiedades y la pauta de Wonder, leídas de Odoo.

Solo se piden los campos que hacen falta. El título de la consulta, el contacto, las notas, el vendedor y los importes de
las cotizaciones no se piden: lo que Wonder no puede ver no llega a Janus.
"""

import hashlib
import hmac
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from janus.fuentes.odoo import Odoo

from ..dominio import Consulta, Datos, Estado

ARGENTINA = ZoneInfo("America/Argentina/Buenos_Aires")
_OPERACIONES = {  # por equipo de Ventas. Los de Legales no están
    "Comercial - Alquileres": "Alquiler comercial",
    "Comercial - Compraventa": "Compraventa comercial",
    "Residencial - Alquileres": "Alquiler residencial",
    "Residencial - Compraventa": "Compraventa residencial",
}
_RECIBIDA = {"sent", "sale", "cancel"}  # un borrador no le llegó al cliente
_GANADO = "Ganado"
_WONDER = "Wonder"
_PAUTA = "PAUTA"


class MarketingEnOdoo:
    def __init__(self, odoo: Odoo, clave_anonima: str):
        self._odoo, self._clave = odoo, clave_anonima.encode()

    def leer(self) -> Datos:
        leads = [
            lead
            for lead in self._odoo.buscar(
                "crm.lead",
                [["active", "in", [True, False]]],  # Odoo archiva las perdidas
                ["create_date", "active", "stage_id", "team_id", "source_id", "campaign_id", "order_ids"],
            )
            if _nombre(lead["team_id"]) in _OPERACIONES
        ]
        # Se parte de la consulta: al pedirle a la cotización su `opportunity_id`, Odoo agrega el título.
        ids = [id for lead in leads for id in lead["order_ids"]]
        ordenes = {o["id"]: o for o in self._odoo.buscar("sale.order", [["id", "in", ids]], ["state", "date_order"])}
        consultas = tuple(self._consulta(lead, [ordenes[id] for id in lead["order_ids"]]) for lead in leads)
        return Datos(consultas, self._pauta(), _avisos(leads, consultas))

    def _consulta(self, lead: dict, ordenes: Sequence[dict]) -> Consulta:
        cierres = [_dia(o["date_order"]) for o in ordenes if o["state"] == "sale"]
        # La cotización confirmada vale más que la consulta marcada como perdida.
        estado = Estado.CONVERTIDA if cierres else Estado.ABIERTA if lead["active"] else Estado.PERDIDA
        return Consulta(
            id=self._anonimo(lead["id"]),
            llego=_dia(lead["create_date"]),
            operacion=_OPERACIONES[_nombre(lead["team_id"])],
            origen=_nombre(lead["source_id"]) or "Sin origen",
            campaña=_nombre(lead["campaign_id"]),
            cotizada=any(o["state"] in _RECIBIDA for o in ordenes),
            estado=estado,
            cerro=min(cierres, default=None),
        )

    def _anonimo(self, id: int) -> str:
        # Con clave: sin ella alcanzaría con probar todos los números de Odoo para volver al original.
        # La letra es para Excel: uno con solo números perdería los últimos dígitos.
        return "C" + hmac.new(self._clave, str(id).encode(), hashlib.sha256).hexdigest()[:16]

    def _pauta(self) -> dict[date, Decimal]:
        compras = {
            c["id"]: _dia(c["date_order"]).replace(day=1)
            for c in self._odoo.buscar("purchase.order", [["state", "in", ["purchase", "done"]]], ["partner_id", "date_order"])
            if _nombre(c["partner_id"]) == _WONDER
        }
        [pauta] = self._odoo.buscar("product.product", [["default_code", "=", _PAUTA], ["active", "in", [True, False]]], ["default_code"])
        meses: dict[date, Decimal] = defaultdict(Decimal)
        condiciones = [["order_id", "in", sorted(compras)], ["product_id", "=", pauta["id"]]]
        for renglon in self._odoo.buscar("purchase.order.line", condiciones, ["order_id", "price_subtotal"]):
            meses[compras[renglon["order_id"][0]]] += Decimal(str(renglon["price_subtotal"]))
        return dict(meses)


def _avisos(leads: list[dict], consultas: tuple[Consulta, ...]) -> tuple[str, ...]:
    pares = list(zip(leads, consultas, strict=True))
    perdidas = sum(c.estado is Estado.CONVERTIDA and not lead["active"] for lead, c in pares)
    ganadas = sum(c.estado is not Estado.CONVERTIDA and _nombre(lead["stage_id"]) == _GANADO for lead, c in pares)
    avisos = []
    if perdidas:
        avisos.append(f"Consultas perdidas en Odoo con la cotización confirmada: {perdidas}. Se cuentan como convertidas.")
    if ganadas:
        avisos.append(f"Consultas ganadas en Odoo sin una cotización confirmada: {ganadas}. No se cuentan como convertidas.")
    return tuple(avisos)


def _nombre(relacion) -> str | None:
    """Odoo devuelve [id, nombre], o False si está vacío."""
    return relacion[1] if relacion else None


def _dia(momento: str) -> date:
    # Odoo guarda en UTC y no lo aclara. Sin convertir, la noche del 31 caería en el mes siguiente.
    return datetime.fromisoformat(momento).replace(tzinfo=UTC).astimezone(ARGENTINA).date()
