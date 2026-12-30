"""Las operaciones con propiedades, leídas de Odoo, y las respuestas a quien etiqueta a Janus en una nota."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from html import escape
from zoneinfo import ZoneInfo

from janus.fuentes.odoo import Odoo, sin_html

from ..dominio import NoSePuedeComparar, Operacion, Parecidas, Propiedad, TipoDeOperacion, en_lista
from ..puertos import Etiqueta

ARGENTINA = ZoneInfo("America/Argentina/Buenos_Aires")
_SERVICIOS = {
    "HON-VR": TipoDeOperacion.VENTA_RESIDENCIAL,
    "HON-VC": TipoDeOperacion.VENTA_COMERCIAL,
    "HON-AR": TipoDeOperacion.ALQUILER_RESIDENCIAL,
    "HON-AC": TipoDeOperacion.ALQUILER_COMERCIAL,
}
_CODIGO = re.compile(r"\[([A-Z]{2}-\d+)\]")
# "Depto 3 amb Belgrano - Av. del Jacarandá 3843". Las opciones largas van antes que las que contienen.
_NOMBRE = re.compile(
    r"(Monoambiente|(?:Depto|PH|Casa) \d+ amb|Local a la calle|Piso de oficinas|Edificio de oficinas"
    r"|Planta logística|Local|Oficina|Galpón) (.+?) - "
)
_NUMERO = r"([\d.]+(?:,\d+)?)"


class OperacionesEnOdoo:
    def __init__(self, odoo: Odoo):
        self._odoo = odoo

    def cotizacion(self, numero: str) -> Operacion:
        ordenes = self._ordenes([["name", "=", numero]])
        if not ordenes:
            raise NoSePuedeComparar(f"No encuentro la cotización {numero} en Odoo.")
        servicios = self._servicios()
        renglones = [r for r in self._renglones([["order_id", "=", ordenes[0]["id"]]]) if r["product_id"][0] in servicios]
        if not renglones:
            raise NoSePuedeComparar(f"{numero} no es la venta ni el alquiler de una propiedad. Janus solo busca operaciones parecidas para esas.")
        # Si hay varias propiedades, se mira la primera.
        renglon = renglones[0]
        codigo = _CODIGO.search(renglon["name"])
        fichas = self._fichas({codigo[1]}) if codigo else {}
        if not fichas:
            raise NoSePuedeComparar(f"{numero} no dice de qué propiedad es, o no encuentro su ficha en Odoo.")
        return _operacion(ordenes[0], renglon, servicios[renglon["product_id"][0]], fichas[codigo[1]])

    def confirmadas(self, tipo: TipoDeOperacion) -> list[Operacion]:
        servicio = [id for id, t in self._servicios().items() if t == tipo]
        renglones: dict[int, tuple[dict, str]] = {}
        for r in self._renglones([["product_id", "in", servicio], ["state", "=", "sale"]]):
            if codigo := _CODIGO.search(r["name"]):
                renglones.setdefault(r["order_id"][0], (r, codigo[1]))
        fichas = self._fichas({codigo for _, codigo in renglones.values()})
        operaciones = []
        for orden in self._ordenes([["id", "in", sorted(renglones)]]):
            renglon, codigo = renglones[orden["id"]]
            if codigo in fichas:
                operaciones.append(_operacion(orden, renglon, tipo, fichas[codigo]))
        return operaciones

    def _ordenes(self, condiciones: list) -> list[dict]:
        return self._odoo.buscar("sale.order", condiciones, ["name", "date_order", "partner_id"])

    def _renglones(self, condiciones: list) -> list[dict]:
        condiciones = [*condiciones, ["display_type", "=", False], ["product_id", "!=", False]]
        return self._odoo.buscar("sale.order.line", condiciones, ["order_id", "product_id", "name"])

    def _servicios(self) -> dict[int, TipoDeOperacion]:
        return {p["id"]: _SERVICIOS[p["default_code"]] for p in self._productos(_SERVICIOS, ["default_code"])}

    def _fichas(self, codigos: set[str]) -> dict[str, dict]:
        return {p["default_code"]: p for p in self._productos(codigos, ["default_code", "name", "description"])}

    def _productos(self, codigos, campos: list[str]) -> list[dict]:
        # Las propiedades ya vendidas o alquiladas están archivadas.
        condiciones = [["default_code", "in", sorted(codigos)], ["active", "in", [True, False]]]
        return self._odoo.buscar("product.product", condiciones, campos)


def _operacion(orden: dict, renglon: dict, tipo: TipoDeOperacion, producto: dict) -> Operacion:
    ficha, nombre = sin_html(producto["description"] or ""), _NOMBRE.match(producto["name"])
    en_orden, en_ficha = ("Alquiler: ARS", "Alquiler: ARS") if tipo.es_alquiler else ("Precio de cierre: USD", "Venta: USD")
    cierre, publicado = _numero(en_orden, renglon["name"]), _numero(en_ficha, ficha)
    m2, antiguedad = _numero("Superficie:", ficha), _numero("Antigüedad:", ficha)
    momento = datetime.fromisoformat(orden["date_order"]).replace(tzinfo=UTC)
    return Operacion(
        id=orden["id"],
        numero=orden["name"],
        tipo=tipo,
        fecha=momento.astimezone(ARGENTINA).date(),
        cliente=orden["partner_id"][1],
        propiedad=Propiedad(
            codigo=producto["default_code"],
            nombre=producto["name"],
            tipo=nombre and nombre[1],
            barrio=nombre and nombre[2],
            m2=float(m2) if m2 else None,
            antiguedad=None if antiguedad is None else int(antiguedad),
        ),
        precio=cierre or publicado,
        precio_publicado=not cierre and bool(publicado),
    )


def _numero(rotulo: str, texto: str) -> Decimal | None:
    encontrado = re.search(rf"{rotulo}\s*{_NUMERO}", texto)
    return Decimal(encontrado[1].replace(".", "").replace(",", ".")) if encontrado else None


class EtiquetasEnOdoo:
    """Lee con la clave de solo lectura. Con la que permite escribir solo agrega notas internas en órdenes."""

    def __init__(self, lectura: Odoo, notas: Odoo, enlace):
        self._lectura, self._notas, self._enlace = lectura, notas, enlace

    def pendientes(self, mensaje: int | None = None) -> list[Etiqueta]:
        [janus] = self._lectura.buscar("res.users", [["login", "=", "janus"]], ["partner_id"])
        janus = janus["partner_id"][0]
        # El aviso trae solo un número: lo que vale es lo que dice Odoo.
        condiciones = [["model", "=", "sale.order"], ["partner_ids", "in", [janus]], ["author_id", "not in", [janus, False]]]
        if mensaje is not None:
            condiciones.append(["id", "=", mensaje])
        mensajes = self._lectura.buscar("mail.message", condiciones, ["res_id", "author_id"])
        if not mensajes:
            return []
        # La respuesta nombra a otros clientes y le llega por correo a quien etiquetó: solo a usuarios internos.
        autores = sorted({m["author_id"][0] for m in mensajes})
        usuarios = self._lectura.buscar("res.users", [["partner_id", "in", autores], ["share", "=", False]], ["partner_id"])
        internos = {u["partner_id"][0] for u in usuarios}
        respuestas = self._lectura.buscar(
            "mail.message", [["author_id", "=", janus], ["parent_id", "in", [m["id"] for m in mensajes]]], ["parent_id"]
        )
        respondidos = {r["parent_id"][0] for r in respuestas}
        ordenes = self._lectura.buscar("sale.order", [["id", "in", sorted({m["res_id"] for m in mensajes})]], ["name"])
        numeros = {o["id"]: o["name"] for o in ordenes}
        return [
            Etiqueta(m["id"], m["res_id"], numeros[m["res_id"]], m["author_id"][0])
            for m in mensajes
            if m["id"] not in respondidos and m["author_id"][0] in internos and m["res_id"] in numeros
        ]

    def responder(self, etiqueta: Etiqueta, respuesta: Parecidas | str) -> None:
        cuerpo = escape(respuesta) if isinstance(respuesta, str) else self._nota(respuesta)
        self._notas.anotar("sale.order", etiqueta.orden, cuerpo, [etiqueta.autor], responde_a=etiqueta.mensaje)

    def _nota(self, parecidas: Parecidas) -> str:
        buscada = parecidas.buscada
        partes = []
        if parecidas.operaciones:
            partes.append(f"<p><b>Operaciones parecidas a {escape(buscada.propiedad.nombre)}</b> ({_detalle(buscada.propiedad)})</p>")
            partes.append(f"<ol>{''.join(f'<li>{self._renglon(o)}</li>' for o in parecidas.operaciones)}</ol>")
            partes.append("<p>De la más parecida a la menos parecida.")
            if buscada.tipo.es_alquiler:
                partes.append(" Los alquileres son los de cada fecha, sin ajustar por inflación.")
            partes.append("</p>")
        else:
            partes.append("<p>No hay operaciones confirmadas del mismo tipo para comparar.</p>")
        if parecidas.faltan:
            partes.append(f"<p>La ficha de la propiedad no dice {en_lista(parecidas.faltan)}, así que eso no se comparó.</p>")
        return "".join(partes)

    def _renglon(self, o: Operacion) -> str:
        publicado = " (precio publicado: la orden no dice el de cierre)" if o.precio_publicado else ""
        return (
            f"<b>{_importe(o)}</b>{publicado}<br>{escape(o.propiedad.nombre)} ({_detalle(o.propiedad)})<br>"
            f'<a href="{escape(self._enlace(o.id))}">{escape(o.numero)}</a>, {o.fecha:%d/%m/%Y}, {escape(o.cliente)}'
        )


def _importe(o: Operacion) -> str:
    monto = f"{o.precio:,.0f}".replace(",", ".")
    return f"ARS {monto} por mes" if o.tipo.es_alquiler else f"USD {monto}"


def _detalle(p: Propiedad) -> str:
    m2 = "superficie sin dato" if p.m2 is None else f"{p.m2:g} m²".replace(".", ",")
    if p.antiguedad is None:
        return f"{m2}, antigüedad sin dato"
    return f"{m2}, " + ("a estrenar" if p.antiguedad == 0 else f"{p.antiguedad} {'año' if p.antiguedad == 1 else 'años'}")
