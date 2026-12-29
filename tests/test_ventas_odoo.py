"""Lo que Janus lee de las cotizaciones y las notas que deja, con respuestas de Odoo grabadas a mano."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from janus.principal.politicas.adaptadores.odoo import NotasEnOdoo, VentasEnOdoo
from janus.principal.politicas.ofertas import Nota
from janus.principal.politicas.personas import Rol
from janus.principal.politicas.reglas import Estado, Operacion

EMPLEADOS = [
    {"id": 1, "name": "Ernesto", "job_title": "Presidente y Fundador", "user_id": [55, "Ernesto"], "parent_id": False},
    {"id": 2, "name": "Gustavo", "job_title": "Director/a de Ventas", "user_id": [57, "Gustavo"], "parent_id": [1, "Ernesto"]},
    {"id": 3, "name": "Florencia", "job_title": "Subdirector/a Comercial", "user_id": [58, "F"], "parent_id": [2, "Gustavo"]},
    {"id": 4, "name": "Lautaro", "job_title": "Responsable de cuenta (Wonder, externo)", "user_id": False, "parent_id": [1, "E"]},
    {"id": 5, "name": "Micaela", "job_title": "Asesor/a inmobiliario/a", "user_id": [62, "Micaela"], "parent_id": [3, "F"]},
]


def cotizacion(id, **otros):
    return {
        "id": id, "name": f"S{id}", "state": "sent", "date_order": "2026-12-16 14:22:00", "write_date": "2026-12-29 12:00:00", "validity_date": "2027-01-25",
        "user_id": [62, "Micaela"],
    } | otros


def renglon(orden, producto, nombre, importe):
    return {"id": orden, "order_id": [orden, ""], "product_id": [producto, ""], "name": nombre, "price_subtotal": importe}


class OdooFalso:
    def __init__(self, cotizaciones, renglones):
        self.datos = {
            "sale.order": cotizaciones,
            "sale.order.line": renglones,
            "product.product": [
                {"id": 1, "default_code": "HON-VC", "description": False},
                {"id": 2, "default_code": "HON-AC", "description": False},
                {"id": 3, "default_code": "CP-005", "description": "<p>Venta: USD 160.000</p>"},
                {"id": 4, "default_code": "CA-004", "description": "<p>Alquiler: ARS 3.040.000 por mes</p>"},
            ],
            "hr.leave": [{"id": 1, "employee_id": [5, ""], "request_date_from": "2026-12-14", "request_date_to": "2026-12-18"}],
            "hr.employee.public": EMPLEADOS,
            "crm.team.member": [{"id": 1, "crm_team_id": [13, "Comercial - Alquileres"], "user_id": [62, "Micaela"]}],
            "res.users": [{"id": 62, "partner_id": [900, "Micaela"]}],
        }
        self.pedidos, self.notas = {}, []

    def buscar(self, modelo, condiciones, campos):
        self.pedidos[modelo] = condiciones, campos
        if modelo == "product.product":
            return [p for p in self.datos[modelo] if p["default_code"] in condiciones[0][2]]
        return self.datos[modelo]

    def anotar(self, *nota):
        self.notas.append(nota)


def leer(cotizaciones, renglones, seguidas=(), desde=None, envios={}):
    odoo = OdooFalso(cotizaciones, renglones)
    return VentasEnOdoo(odoo, Decimal(1500)).ofertas(seguidas, envios, desde), odoo


def test_alquiler_con_los_datos_de_la_ficha():
    [oferta], _ = leer([cotizacion(9)], [renglon(9, 2, "Honorarios\n[CA-004] Local", 5472000.0)])
    assert (oferta.operacion, oferta.alquiler, oferta.precio) == (Operacion.ALQUILER_COMERCIAL, Decimal(3_040_000), None)
    assert (oferta.honorarios, oferta.enviada, oferta.vence) == (Decimal(5_472_000), date(2026, 12, 16), date(2027, 1, 25))
    assert (oferta.asesor_de_licencia, oferta.asesor_del_equipo) == (True, True)


@pytest.mark.parametrize(
    "extra, precio",
    [
        ("", 240_000_000),
        ("\nPrecio de cierre: USD 150.000", 225_000_000),
        ("\nPrecio de cierre: USD 150.000\nTipo de cambio: ARS 1.400", 210_000_000),
        ("\nPrecio de cierre: ARS 200.000.000", 200_000_000),
    ],
)
def test_el_precio_de_cierre_vale_mas_que_el_publicado(extra, precio):
    [oferta], _ = leer([cotizacion(9)], [renglon(9, 1, "Honorarios\n[CP-005] Local" + extra, 9.6e6)])
    assert oferta.precio == precio
    assert oferta.asesor_del_equipo is False  # es de Alquileres


def test_sin_datos_no_inventa():
    [oferta], _ = leer(
        [cotizacion(9, user_id=False, validity_date=False)], [renglon(9, 1, "Honorarios [CP-999]", 1.0)]
    )
    assert (oferta.precio, oferta.vence, oferta.asesor_de_licencia, oferta.asesor_del_equipo) == (None,) * 4


def test_el_dia_del_envio_es_el_argentino():
    [oferta], _ = leer([cotizacion(9, date_order="2026-12-19 01:30:00")], [renglon(9, 2, "x", 1.0)])
    assert (oferta.enviada, oferta.asesor_de_licencia) == (date(2026, 12, 18), True)


REVISION = datetime(2026, 12, 29, 11, tzinfo=UTC)


@pytest.mark.parametrize(
    "otros, desde, envios, enviada, de_licencia",
    [
        # Creada durante la licencia y enviada después: la primera vez que se ve, vale la última modificación.
        ({}, REVISION, {}, date(2026, 12, 29), False),
        # Ya estaba enviada al empezar: queda la fecha de la cotización.
        ({}, None, {}, date(2026, 12, 16), True),
        # Creada antes y enviada durante la licencia.
        ({"date_order": "2026-12-01 14:00:00", "write_date": "2026-12-17 14:00:00"}, REVISION, {}, date(2026, 12, 17), True),
        # Ya conocida: ni una modificación ni la confirmación cambian el día del envío.
        ({}, REVISION, {9: date(2026, 12, 17)}, date(2026, 12, 17), True),
        ({"state": "sale", "date_order": "2026-12-29 11:30:00"}, REVISION, {9: date(2026, 12, 17)}, date(2026, 12, 17), True),
    ],
)
def test_fecha_de_envio(otros, desde, envios, enviada, de_licencia):
    [oferta], _ = leer([cotizacion(9, **otros)], [renglon(9, 2, "x", 1.0)], desde=desde, envios=envios)
    assert (oferta.enviada, oferta.asesor_de_licencia) == (enviada, de_licencia)


def test_no_suma_honorarios_de_servicios_distintos():
    compraventa = renglon(9, 1, "Honorarios [CP-005]", 9_600_000.0)
    [oferta], _ = leer([cotizacion(9)], [compraventa, renglon(9, 2, "Otro servicio", 180_000.0), compraventa])
    assert (oferta.operacion, oferta.honorarios) == (Operacion.COMPRAVENTA_COMERCIAL, Decimal(19_200_000))


def test_saltea_lo_que_no_es_de_ventas_y_los_borradores():
    ofertas, _ = leer(
        [cotizacion(1), cotizacion(2, state="draft"), cotizacion(3, state="cancel")],
        [renglon(1, 77, "Consulta legal", 1.0), renglon(2, 1, "x", 1.0), renglon(3, 1, "x", 1.0)],
    )
    assert [(o.id, o.estado) for o in ofertas] == [(3, Estado.CANCELADA)]


def test_pide_las_confirmadas_desde_la_ultima_revision():
    _, odoo = leer([], [], {5}, datetime(2026, 12, 29, 15, tzinfo=UTC))
    condiciones, _ = odoo.pedidos["sale.order"]
    assert ["id", "in", [5]] in condiciones and ["date_order", ">=", "2026-12-29 15:00:00"] in condiciones


def test_de_una_licencia_pide_solo_quien_y_cuando():
    _, odoo = leer([cotizacion(9)], [renglon(9, 1, "x", 1.0)])
    assert odoo.pedidos["hr.leave"] == (
        [["state", "=", "validate"]], ["employee_id", "request_date_from", "request_date_to"],
    )


def test_roles():
    personas = VentasEnOdoo(OdooFalso([], []), Decimal(1500)).personas()
    assert [p.rol for p in personas] == [Rol.SOCIO, Rol.DIRECTOR, Rol.SUBDIRECTOR, Rol.OTRO, Rol.OTRO]


def test_la_nota_no_interpreta_html_y_avisa_solo_al_asesor():
    [oferta], odoo = leer([cotizacion(9)], [renglon(9, 1, "x", 1.0)])
    NotasEnOdoo(odoo).publicar(oferta, Nota("Motivo: <b>5 & 6</b>\nFin", "https://drive.test/a?b=1&c=2"))
    assert odoo.notas == [
        (
            "sale.order", 9,
            "Motivo: &lt;b&gt;5 &amp; 6&lt;/b&gt;<br>Fin"
            '<br><a href="https://drive.test/a?b=1&amp;c=2">Ver el documento</a>',
            [900],
        )
    ]
