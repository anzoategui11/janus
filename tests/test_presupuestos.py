"""Qué operaciones se muestran como parecidas, y cómo responde Janus en la web y en Odoo."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
import requests
from fastapi.testclient import TestClient

from janus.fuentes.odoo import ErrorDeOdoo, Odoo
from janus.presupuestos.adaptadores.odoo import EtiquetasEnOdoo, OperacionesEnOdoo
from janus.presupuestos.adaptadores.regresion import RegresionMultiple
from janus.presupuestos.api import rutas
from janus.presupuestos.arranque import atender_etiquetas
from janus.presupuestos.dominio import (
    NoSePuedeComparar,
    Operacion,
    Propiedad,
    TipoDeOperacion,
    Variable,
    buscar_parecidas,
)
from janus.presupuestos.puertos import Etiqueta
from janus.presupuestos.servicio import Presupuestos
from janus.principal.api import crear_api

VENTA, ALQUILER = TipoDeOperacion.VENTA_RESIDENCIAL, TipoDeOperacion.ALQUILER_RESIDENCIAL
HOY = date(2026, 12, 30)


def operacion(id, m2=60.0, barrio="Boedo", tipo="Depto 3 amb", antiguedad=10, precio=100_000, dias=0, **otros):
    datos = {"tipo": VENTA, "fecha": HOY - timedelta(days=dias), "cliente": f"Cliente {id}"} | otros
    propiedad = Propiedad(f"RP-{id:03}", f"{tipo} {barrio} - Calle {id}", tipo, barrio, m2, antiguedad)
    return Operacion(id=id, numero=f"S{id}", propiedad=propiedad, precio=precio and Decimal(precio), **datos)


class PorMetros:
    """Un modelo cualquiera: el dominio no sabe cuál usa."""

    def distancias(self, buscada, candidatas, variables):
        self.variables = variables
        return [abs(o.propiedad.m2 - buscada.propiedad.m2) for o in candidatas]


def ids(parecidas):
    return [o.id for o in parecidas.operaciones]


def test_muestra_hasta_cinco_de_la_mas_a_la_menos_parecida():
    confirmadas = [operacion(i, m2=60 + i) for i in (7, 3, 1, 6, 2, 5, 4)]
    assert ids(buscar_parecidas(operacion(99), confirmadas, PorMetros())) == [1, 2, 3, 4, 5]


def test_no_compara_con_otro_tipo_ni_con_ella_misma_ni_sin_precio():
    confirmadas = [operacion(1), replace(operacion(2), tipo=ALQUILER), operacion(3, precio=None), operacion(99)]
    assert ids(buscar_parecidas(operacion(99), confirmadas, PorMetros())) == [1]


def test_si_empatan_va_primero_la_mas_nueva():
    assert ids(buscar_parecidas(operacion(99), [operacion(1, dias=30), operacion(2, dias=3)], PorMetros())) == [2, 1]


def test_compara_con_lo_que_hay_y_dice_lo_que_falta():
    modelo = PorMetros()
    sin_edad = operacion(2, antiguedad=None)
    resultado = buscar_parecidas(operacion(99, antiguedad=None), [operacion(1), sin_edad], modelo)
    assert resultado.faltan == (Variable.ANTIGUEDAD,) and Variable.ANTIGUEDAD not in modelo.variables
    assert len(resultado.operaciones) == 2
    # Al revés, una operación sin un dato que la buscada sí tiene no se puede comparar.
    assert ids(buscar_parecidas(operacion(99), [operacion(1), sin_edad], modelo)) == [1]


def test_sin_ningun_dato_de_la_propiedad_no_compara():
    vacia = operacion(99, m2=None, antiguedad=None)
    vacia = replace(vacia, propiedad=replace(vacia.propiedad, barrio=None, tipo=None))
    with pytest.raises(NoSePuedeComparar, match="superficie, barrio, tipo de propiedad ni antigüedad"):
        buscar_parecidas(vacia, [operacion(1)], PorMetros())


def test_la_regresion_pesa_mas_lo_que_mas_cambia_el_precio():
    # El precio depende del barrio y nada de la antigüedad.
    confirmadas = [
        operacion(i, barrio=barrio, antiguedad=i % 40, m2=50 + i % 7, precio=(300_000 if barrio == "Palermo" else 100_000) + i, dias=i)
        for i, barrio in enumerate(["Palermo", "Boedo"] * 30, start=1)
    ]
    buscada = operacion(99, barrio="Palermo", antiguedad=5, m2=53)
    mismo_barrio, misma_edad = operacion(100, barrio="Palermo", antiguedad=39, m2=53), operacion(101, barrio="Boedo", antiguedad=5, m2=53)
    distancias = RegresionMultiple().distancias(buscada, [*confirmadas, mismo_barrio, misma_edad], list(Variable))
    assert distancias[-2] < distancias[-1] / 5


@pytest.mark.parametrize("cuantas", [1, 2, 3])
def test_la_regresion_anda_con_pocas_operaciones_y_un_barrio_nuevo(cuantas):
    confirmadas = [operacion(i, m2=50 + i, precio=90_000 + i) for i in range(1, cuantas + 1)]
    distancias = RegresionMultiple().distancias(operacion(99, barrio="Retiro"), confirmadas, list(Variable))
    assert len(distancias) == cuantas and all(d >= 0 for d in distancias)


# Odoo

FICHA = "<p>Venta: USD 249.000<br>Superficie: 175 m²<br>Ambientes: 4<br>Antigüedad: 34 años<br>Estado: bueno</p>"
JANUS, ANA, CLIENTA = 1039, 900, 700


class OdooFalso:
    """Devuelve lo que cumple las condiciones más simples; las demás se miran en `pedidos`."""

    def __init__(self, **datos):
        self.datos = {
            "product.product": [
                {"id": 1, "default_code": "HON-VR"},
                {"id": 2, "default_code": "HON-AR"},
                {"id": 3, "default_code": "RP-001", "name": "Depto 4 amb Villa Urquiza - Payador 1", "description": FICHA},
                {"id": 4, "default_code": "RA-001", "name": "Local a la calle Once - Payador 2", "description": False},
            ],
            "sale.order": [
                {"id": 10, "name": "S10", "date_order": "2026-12-30 01:30:00", "partner_id": [5, "Pérez & Hijos"]},
                {"id": 11, "name": "S11", "date_order": "2026-12-01 15:00:00", "partner_id": [6, "Luz"]},
                {"id": 12, "name": "S12", "date_order": "2026-12-01 15:00:00", "partner_id": [6, "Luz"]},
            ],
            "sale.order.line": [
                {"id": 1, "order_id": [10, ""], "product_id": [1, ""], "name": "[RP-001] Depto\nPrecio de cierre: USD 240.500\nTipo de cambio: ARS 1.500"},
                {"id": 2, "order_id": [11, ""], "product_id": [2, ""], "name": "[RA-001] Local\nAlquiler: ARS 1.550.000 por mes"},
                {"id": 3, "order_id": [12, ""], "product_id": [77, ""], "name": "Sucesión"},
            ],
            "res.users": [{"id": 95, "login": "janus", "share": False, "partner_id": [JANUS, ""]}, {"id": 62, "login": "ana", "share": False, "partner_id": [ANA, ""]}],
            "mail.message": [],
        } | datos
        self.pedidos, self.notas = [], []

    def buscar(self, modelo, condiciones, campos):
        self.pedidos.append((modelo, condiciones))
        registros = self.datos[modelo]
        for campo, operador, valor in condiciones:
            if campo in ("active", "display_type", "state") or not registros or campo not in registros[0]:
                continue
            clave = lambda r: r[campo][0] if isinstance(r[campo], list) and campo != "partner_ids" else r[campo]  # noqa: B023, E731
            prueba = {
                "=": lambda x: x == valor, "!=": lambda x: x != valor,  # noqa: B023
                "in": lambda x: bool(set(x) & set(valor)) if isinstance(x, list) else x in valor,  # noqa: B023
                "not in": lambda x: x not in valor,  # noqa: B023
            }[operador]
            registros = [r for r in registros if prueba(clave(r))]
        return registros

    def anotar(self, modelo, id, cuerpo, avisar_a, responde_a=None):
        self.notas.append((modelo, id, cuerpo, avisar_a, responde_a))


def test_lee_la_cotizacion_y_su_propiedad():
    o = OperacionesEnOdoo(OdooFalso()).cotizacion("S10")
    assert (o.tipo, o.precio, o.cliente) == (VENTA, Decimal(240_500), "Pérez & Hijos")
    assert o.fecha == date(2026, 12, 29)  # en Argentina todavía era el día anterior
    assert o.propiedad == Propiedad("RP-001", "Depto 4 amb Villa Urquiza - Payador 1", "Depto 4 amb", "Villa Urquiza", 175.0, 34)


def test_el_precio_publicado_no_pasa_por_el_de_cierre():
    renglon = {"id": 1, "order_id": [10, ""], "product_id": [1, ""], "name": "[RP-001] Depto"}
    assert OperacionesEnOdoo(OdooFalso(**{"sale.order.line": [renglon]})).cotizacion("S10").precio is None


def test_una_ficha_vacia_deja_los_datos_en_blanco():
    o = OperacionesEnOdoo(OdooFalso()).cotizacion("S11")
    assert (o.precio, o.propiedad.tipo, o.propiedad.barrio) == (Decimal(1_550_000), "Local a la calle", "Once")
    assert o.propiedad.m2 is None and o.propiedad.antiguedad is None


@pytest.mark.parametrize(("numero", "motivo"), [("S99", "No encuentro la cotización S99"), ("S12", "no es la venta ni el alquiler")])
def test_dice_por_que_no_se_puede(numero, motivo):
    with pytest.raises(NoSePuedeComparar, match=motivo):
        OperacionesEnOdoo(OdooFalso()).cotizacion(numero)


def test_las_confirmadas_son_solo_las_confirmadas():
    odoo = OdooFalso()
    assert [o.numero for o in OperacionesEnOdoo(odoo).confirmadas(VENTA)] == ["S10"]
    [condiciones] = [c for modelo, c in odoo.pedidos if modelo == "sale.order.line"]
    assert ["state", "=", "sale"] in condiciones


# Etiquetas


def mensaje(id, autor=ANA, a=(JANUS,), orden=10, modelo="sale.order", responde_a=False, cuerpo=""):
    return {"id": id, "body": cuerpo, "model": modelo, "res_id": orden, "author_id": [autor, ""], "partner_ids": list(a), "parent_id": responde_a and [responde_a, ""]}


def etiquetas(odoo):
    return EtiquetasEnOdoo(odoo, odoo, lambda id: f"http://odoo/odoo/orders/{id}")


def test_solo_responde_a_quien_etiqueto_a_janus_en_una_orden():
    odoo = OdooFalso(**{"mail.message": [
        mensaje(1),
        mensaje(2, a=(55,)),
        mensaje(3, modelo="crm.lead"),
        mensaje(4),
        mensaje(5, autor=JANUS, a=(ANA,), responde_a=4, cuerpo='<div class="janus-presupuesto">No encuentro</div>'),
        mensaje(6, autor=CLIENTA),  # no es de InmoPlus: la respuesta nombra a otros clientes
        mensaje(7, autor=JANUS, a=(ANA,), responde_a=1, cuerpo="<p>No cumple la política</p>"),  # una alerta no es una respuesta
    ]})
    assert etiquetas(odoo).pendientes() == [Etiqueta(1, 10, "S10", ANA)]


@pytest.mark.parametrize("respuesta", ["No se puede", buscar_parecidas(operacion(99), [operacion(1)], PorMetros())])
def test_lo_que_janus_responde_cuenta_como_respondido(respuesta):
    odoo = OdooFalso(**{"mail.message": [mensaje(1)]})
    etiquetas(odoo).responder(etiquetas(odoo).pendientes()[0], respuesta)
    [(_, _, cuerpo, avisar_a, responde_a)] = odoo.notas
    odoo.datos["mail.message"].append(mensaje(2, autor=JANUS, a=avisar_a, responde_a=responde_a, cuerpo=cuerpo))
    assert etiquetas(odoo).pendientes() == []


def test_la_respuesta_es_una_nota_para_quien_etiqueto():
    odoo = OdooFalso()
    cara = operacion(8, precio=1_250_000, antiguedad=0, cliente="<b>López</b>")
    resultado = buscar_parecidas(operacion(99, antiguedad=None), [cara], PorMetros())
    etiquetas(odoo).responder(Etiqueta(1, 10, "S10", ANA), resultado)
    [(modelo, orden, cuerpo, avisar_a, responde_a)] = odoo.notas
    assert (modelo, orden, avisar_a, responde_a) == ("sale.order", 10, [ANA], 1)
    assert "USD 1.250.000" in cuerpo and "60 m², a estrenar" in cuerpo
    assert "&lt;b&gt;López" in cuerpo and 'href="http://odoo/odoo/orders/8"' in cuerpo
    assert "no dice antigüedad" in cuerpo


def test_la_nota_dice_a_que_mensaje_contesta():
    class Sesion:
        headers = {}

        def post(self, url, json, timeout):
            self.datos = json
            return type("R", (), {"status_code": 200, "ok": True, "json": lambda _: [1]})()

    odoo = Odoo("http://odoo", "base", "clave", sesion := Sesion())
    odoo.anotar("sale.order", 9, "Hola", [900], responde_a=4)
    assert sesion.datos["parent_id"] == 4


# Servicio y web


class Falsos:
    def __init__(self, *pendientes):
        self.lista, self.respuestas = list(pendientes), {}

    def cotizacion(self, numero):
        if numero == "ROTA":
            raise RuntimeError("se cortó")
        if numero != "S99":
            raise NoSePuedeComparar(f"No encuentro la cotización {numero} en Odoo.")
        return operacion(99, precio=123_456)

    def confirmadas(self, tipo):
        return [operacion(1, cliente="Luz")]

    def pendientes(self):
        return [e for e in self.lista if e.mensaje not in self.respuestas]

    def responder(self, etiqueta, respuesta):
        self.respuestas[etiqueta.mensaje] = respuesta


def test_responde_cada_etiqueta_una_vez_y_una_falla_no_frena_a_las_demas():
    falsos = Falsos(Etiqueta(1, 1, "ROTA", ANA), Etiqueta(2, 2, "S12", ANA), Etiqueta(3, 99, "S99", ANA))
    servicio = Presupuestos(falsos, PorMetros(), falsos)
    assert not servicio.responder_etiquetas()
    assert falsos.respuestas[2] == "No encuentro la cotización S12 en Odoo." and ids(falsos.respuestas[3]) == [1]


class PorTurnos:
    """Cada pasada devuelve lo que sigue en la lista, y la última corta la espera."""

    def __init__(self, *pasadas):
        self.pasadas, self.hechas, self.fin = list(pasadas), 0, asyncio.Event()

    def responder_etiquetas(self):
        self.hechas += 1
        resultado = self.pasadas.pop(0)
        if not self.pasadas:
            self.bucle.call_soon_threadsafe(self.fin.set)
        if isinstance(resultado, Exception):
            raise resultado
        return resultado


def atender(servicio, reintentos, despues=lambda aviso: None):
    async def correr():
        servicio.bucle, aviso = asyncio.get_running_loop(), asyncio.Event()
        tarea = asyncio.create_task(atender_etiquetas(servicio, aviso, reintentos))
        await asyncio.sleep(0.2)
        despues(aviso)
        await asyncio.wait_for(servicio.fin.wait(), 5)
        await asyncio.sleep(0.1)
        assert not tarea.done()
        tarea.cancel()

    asyncio.run(correr())
    return servicio.hechas


def test_reintenta_hasta_que_no_queda_ninguna():
    # Odoo que todavía no arrancó, una que falla y, al final, todo respondido: no hay una cuarta pasada.
    assert atender(PorTurnos(ErrorDeOdoo("Odoo no responde"), False, True), (0.01, 0.01, 0.01)) == 3


def test_cuando_se_acaban_los_reintentos_espera_otro_aviso():
    servicio = PorTurnos(False, False, True)

    def otro_aviso(aviso):
        assert servicio.hechas == 2
        aviso.set()

    assert atender(servicio, (0.01,), otro_aviso) == 3


def test_cualquier_falla_de_red_es_un_error_de_odoo():
    class Sesion:
        headers = {}

        def post(self, *_, **__):
            raise requests.ReadTimeout

    with pytest.raises(ErrorDeOdoo, match="no responde"):
        Odoo("http://odoo", "base", "clave", Sesion()).buscar("res.users", [], ["name"])


def test_la_web():
    falsos, avisos = Falsos(), []

    @asynccontextmanager
    async def historias(api):
        api.include_router(rutas(Presupuestos(falsos, PorMetros(), falsos), lambda id: f"http://odoo/{id}", lambda: avisos.append(1)))
        yield

    with TestClient(crear_api(historias)) as cliente:
        datos = cliente.get("/presupuestos/s99").json()
        assert datos["buscada"]["numero"] == "S99" and "123456" not in str(datos)  # el precio de la propia no se muestra
        [parecida] = datos["parecidas"]
        assert (parecida["cliente"], parecida["precio"], parecida["enlace"]) == ("Luz", 100_000, "http://odoo/1")
        assert "No encuentro" in cliente.get("/presupuestos/S1").json()["detail"]
        assert cliente.get("/presupuestos/S1").status_code == 404
        assert cliente.post("/presupuestos/avisos", json={"_model": "mail.notification", "mail_message_id": 3}).status_code == 202
        assert avisos == [1]
