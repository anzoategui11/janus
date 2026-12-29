from contextlib import asynccontextmanager
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from test_ofertas import HONORARIOS, HORA, LUNES, MAL, TODAS, Janus

from janus.fuentes.odoo import Odoo
from janus.politicas.api import rutas
from janus.politicas.dominio.mensajes import DocumentoCambiado, RevisarOferta
from janus.principal.api import crear_api


@pytest.fixture
def janus():
    j = Janus()
    j.personas = lambda: TODAS
    return j


@pytest.fixture
def cliente(janus):
    @asynccontextmanager
    async def historias(api):
        api.include_router(rutas(janus.bus, janus))
        yield

    with TestClient(crear_api(historias)) as cliente:
        yield cliente


def test_salud(cliente):
    assert cliente.get("/salud").json() == {"estado": "ok"}


def test_de_la_propuesta_al_cierre(janus, cliente):
    janus.hacer(DocumentoCambiado(HONORARIOS))
    [politica] = cliente.get("/politicas").json()
    assert politica["vigente"] is None and politica["propuesta"]["reglas"][0]["alertar_si"] == {
        "dato": "honorarios", "distinto_de": {"porcentaje": "4", "de": "precio"},
    }
    decision = {"persona": 4, "version": 1, "reglas": [0]}
    assert cliente.post("/politicas/h/aprobar", json=decision).status_code == 403
    assert cliente.post("/politicas/h/aprobar", json=decision | {"persona": 2}).status_code == 204
    assert cliente.post("/politicas/h/aprobar", json=decision | {"persona": 2}).status_code == 409
    assert cliente.post("/politicas/z/aprobar", json=decision | {"persona": 2}).status_code == 404

    janus.hacer(RevisarOferta(MAL, LUNES))
    janus.hacer(RevisarOferta(MAL, LUNES + HORA))
    [alerta] = cliente.get("/alertas", params={"persona": 4}).json()["abiertas"]
    assert alerta["numero"] == "S1" and alerta["se_puede_cerrar"]
    assert cliente.get("/alertas", params={"persona": 1}).json()["abiertas"] == []  # una socia
    assert cliente.get("/alertas", params={"persona": 99}).status_code == 404

    cierre = "/alertas/1/1/cerrar"
    assert cliente.post(cierre, json={"persona": 4, "motivo": ""}).status_code == 422
    assert cliente.post(cierre, json={"persona": 4, "motivo": "  "}).status_code == 422
    assert cliente.post(cierre, json={"persona": 4, "motivo": "Lo aprobó Ernesto"}).status_code == 204
    [cerrada] = cliente.get("/alertas", params={"persona": 2}).json()["cerradas"]
    assert (cerrada["motivo"], cerrada["cerrada_por"]) == ("Lo aprobó Ernesto", "Ana")


def test_la_nota_en_odoo_es_interna():
    class Sesion:
        headers = {}

        def post(self, url, json, timeout):
            self.pedido = url, json
            return type("R", (), {"status_code": 200, "ok": True, "json": lambda _: [1]})()

    sesion = Sesion()
    Odoo("http://odoo", "base", "clave", sesion).anotar("sale.order", 9, "Hola", [900])
    url, datos = sesion.pedido
    assert url == "http://odoo/json/2/sale.order/message_post"
    assert datos["subtype_xmlid"] == "mail.mt_note" and datos["ids"] == [9]


def test_lo_que_no_se_pudo_comprobar_lo_ve_el_asesor(janus, cliente):
    janus.hacer(DocumentoCambiado(HONORARIOS))
    cliente.post("/politicas/h/aprobar", json={"persona": 2, "version": 1, "reglas": [0]})
    janus.hacer(RevisarOferta(replace(MAL, precio=None), LUNES))
    [falta] = cliente.get("/alertas", params={"persona": 4}).json()["sin_comprobar"]
    assert (falta["oferta"], falta["politica"]) == ("S1", "Honorarios") and "precio" in falta["motivo"]
    assert cliente.get("/alertas", params={"persona": 1}).json()["sin_comprobar"] == []  # una socia
