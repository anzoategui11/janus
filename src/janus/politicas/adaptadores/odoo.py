"""Las cotizaciones de Ventas y el organigrama, leídos de Odoo, y las notas internas que Janus deja."""

import re
from collections.abc import Collection, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from html import escape

from janus.fuentes.odoo import Odoo, sin_html

from ..dominio.calendario import ARGENTINA
from ..dominio.ofertas import Nota
from ..dominio.personas import Persona, Rol
from ..dominio.reglas import Estado, Oferta, Operacion

# Código del servicio y equipo de Ventas que lo atiende. Una cotización sin ninguno de estos no es de Ventas.
_SERVICIOS = {
    "HON-VR": (Operacion.COMPRAVENTA_RESIDENCIAL, "Residencial - Compraventa"),
    "HON-VC": (Operacion.COMPRAVENTA_COMERCIAL, "Comercial - Compraventa"),
    "HON-AR": (Operacion.ALQUILER_RESIDENCIAL, "Residencial - Alquileres"),
    "HON-AC": (Operacion.ALQUILER_COMERCIAL, "Comercial - Alquileres"),
    "TAS": (Operacion.TASACION, None),  # la hace cualquier equipo
}
_ESTADOS = {"sent": Estado.ENVIADA, "sale": Estado.CONFIRMADA, "cancel": Estado.CANCELADA}
_PROPIEDAD = re.compile(r"\[([A-Z]{2}-\d+)\]")
_IMPORTE = r"(USD|ARS)\s*([\d.]+(?:,\d+)?)"


class VentasEnOdoo:
    def __init__(self, odoo: Odoo, pesos_por_dolar: Decimal):
        self._odoo, self._pesos_por_dolar = odoo, pesos_por_dolar

    def ofertas(
        self, seguidas: Collection[int], envios: Mapping[int, date], desde: datetime | None
    ) -> list[Oferta]:
        condiciones = ["|", ["state", "=", "sent"], ["id", "in", sorted(seguidas)]]
        if desde:
            confirmadas = ["&", ["state", "=", "sale"], ["date_order", ">=", f"{desde.astimezone(UTC):%Y-%m-%d %H:%M:%S}"]]
            condiciones = ["|", *condiciones, *confirmadas]
        cotizaciones = [
            c
            for c in self._odoo.buscar(
                "sale.order", condiciones, ["name", "state", "date_order", "write_date", "validity_date", "user_id"]
            )
            if c["state"] in _ESTADOS
        ]
        if not cotizaciones:
            return []
        renglones: dict[int, list[dict]] = {}
        for r in self._odoo.buscar(
            "sale.order.line",
            [["order_id", "in", [c["id"] for c in cotizaciones]], ["display_type", "=", False]],
            ["order_id", "product_id", "name", "price_subtotal"],
        ):
            renglones.setdefault(r["order_id"][0], []).append(r)
        servicios = {
            p["id"]: p["default_code"]
            for p in self._odoo.buscar(
                "product.product",
                [["default_code", "in", list(_SERVICIOS)], ["active", "in", [True, False]]],
                ["default_code"],
            )
        }
        de_ventas = [
            (c, [r for r in renglones.get(c["id"], []) if r["product_id"] and r["product_id"][0] in servicios])
            for c in cotizaciones
        ]
        de_ventas = [(c, rs) for c, rs in de_ventas if rs]
        fichas = self._fichas({cod for _, rs in de_ventas for r in rs for cod in _PROPIEDAD.findall(r["name"])})
        licencias, equipos = self._licencias(), self._equipos()
        return [
            self._oferta(
                c, rs, servicios, envios.get(c["id"]) or _enviada(c, desde), fichas, licencias, equipos
            )
            for c, rs in de_ventas
        ]

    def _oferta(self, cotizacion, renglones, servicios, enviada, fichas, licencias, equipos) -> Oferta:
        # Si hay varios servicios, se mira el primero: sumar una tasación a una compraventa daría una alerta falsa.
        servicio = servicios[renglones[0]["product_id"][0]]
        renglones = [r for r in renglones if servicios[r["product_id"][0]] == servicio]
        operacion, equipo = _SERVICIOS[servicio]
        asesor, nombre = cotizacion["user_id"] or (None, "Sin asesor")
        # Lo que dice la cotización vale más que la ficha: la política habla del precio de cierre.
        texto = "\n".join(r["name"] for r in renglones)
        codigo = _PROPIEDAD.search(texto)
        ficha = fichas.get(codigo[1], "") if codigo else ""
        cambio = re.search(rf"Tipo de cambio: {_IMPORTE}", texto)
        dolar = _numero(cambio[2]) if cambio else self._pesos_por_dolar
        return Oferta(
            id=cotizacion["id"],
            numero=cotizacion["name"],
            operacion=operacion,
            asesor_id=asesor,
            asesor=nombre,
            honorarios=sum((Decimal(str(r["price_subtotal"])) for r in renglones), Decimal()),
            precio=_importe("Precio de cierre", texto, dolar) or _importe("Venta", ficha, dolar),
            alquiler=_importe("Alquiler", texto, dolar) or _importe("Alquiler", ficha, dolar),
            enviada=enviada,
            vence=date.fromisoformat(cotizacion["validity_date"]) if cotizacion["validity_date"] else None,
            asesor_de_licencia=any(d <= enviada <= h for d, h in licencias.get(asesor, [])) if asesor else None,
            asesor_del_equipo=(equipo is None or equipo in equipos.get(asesor, ())) if asesor else None,
            estado=_ESTADOS[cotizacion["state"]],
        )

    def _fichas(self, codigos: set[str]) -> dict[str, str]:
        productos = self._odoo.buscar(
            "product.product",
            [["default_code", "in", sorted(codigos)], ["active", "in", [True, False]]],
            ["default_code", "description"],
        )
        return {p["default_code"]: sin_html(p["description"] or "") for p in productos}

    def _licencias(self) -> dict[int, list[tuple[date, date]]]:
        # Solo quién y cuándo: el motivo de una licencia es un dato sensible y no hace falta.
        usuarios = {e["id"]: e["user_id"][0] for e in self._empleados() if e["user_id"]}
        licencias: dict[int, list[tuple[date, date]]] = {}
        for licencia in self._odoo.buscar(
            "hr.leave", [["state", "=", "validate"]], ["employee_id", "request_date_from", "request_date_to"]
        ):
            if usuario := usuarios.get(licencia["employee_id"][0]):
                licencias.setdefault(usuario, []).append(
                    (date.fromisoformat(licencia["request_date_from"]), date.fromisoformat(licencia["request_date_to"]))
                )
        return licencias

    def _equipos(self) -> dict[int, set[str]]:
        equipos: dict[int, set[str]] = {}
        for m in self._odoo.buscar("crm.team.member", [], ["crm_team_id", "user_id"]):
            equipos.setdefault(m["user_id"][0], set()).add(m["crm_team_id"][1])
        return equipos

    def _empleados(self) -> list[dict]:
        return self._odoo.buscar("hr.employee.public", [], ["name", "job_title", "user_id", "parent_id"])

    def personas(self) -> list[Persona]:
        return [
            Persona(
                e["id"], e["name"], e["job_title"] or "", _rol(e["job_title"] or ""),
                e["user_id"][0] if e["user_id"] else None,
                e["parent_id"][0] if e["parent_id"] else None,
            )
            for e in self._empleados()
        ]


class NotasEnOdoo:
    """Usa la clave que permite escribir. Solo agrega notas internas en cotizaciones, nada más."""

    def __init__(self, odoo: Odoo):
        self._odoo = odoo

    def publicar(self, oferta: Oferta, nota: Nota) -> None:
        cuerpo = escape(nota.texto).replace("\n", "<br>")
        if nota.enlace.startswith("https://"):
            cuerpo += f'<br><a href="{escape(nota.enlace)}">Ver el documento</a>'
        asesor = self._odoo.buscar("res.users", [["id", "=", oferta.asesor_id or 0]], ["partner_id"])
        self._odoo.anotar("sale.order", oferta.id, cuerpo, [u["partner_id"][0] for u in asesor])


def _enviada(cotizacion: dict, desde: datetime | None) -> date:
    """El día del envío, la primera vez que Janus ve la oferta. Odoo no lo guarda: `date_order` es el de creación.

    Marcarla como enviada la modifica, así que la última modificación es ese momento o uno posterior. En la primera
    revisión no sirve, porque las ofertas viejas pueden tener cambios de mucho después: ahí queda `date_order`.
    """
    momento = cotizacion["write_date"] if desde and cotizacion["state"] == "sent" else cotizacion["date_order"]
    return datetime.fromisoformat(momento).replace(tzinfo=UTC).astimezone(ARGENTINA).date()


def _rol(puesto: str) -> Rol:
    if puesto.startswith(("Presidente", "Soci")):
        return Rol.SOCIO
    if puesto.startswith("Director"):
        return Rol.DIRECTOR
    return Rol.SUBDIRECTOR if puesto.startswith("Subdirector") else Rol.OTRO


def _importe(rotulo: str, texto: str, dolar: Decimal) -> Decimal | None:
    encontrado = re.search(rf"{rotulo}: {_IMPORTE}", texto)
    if not encontrado:
        return None
    return _numero(encontrado[2]) * (dolar if encontrado[1] == "USD" else 1)


def _numero(texto: str) -> Decimal:
    return Decimal(texto.replace(".", "").replace(",", "."))
