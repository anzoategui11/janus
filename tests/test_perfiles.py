"""Importar interacciones, sin Odoo ni PostgreSQL."""

import asyncio
from datetime import UTC, datetime

import pytest

from janus.fuentes.odoo import ErrorDeOdoo, Odoo, sin_html
from janus.principal.perfiles.adaptadores.odoo import ComentariosEnOdoo
from janus.principal.perfiles.dominio import Interaccion
from janus.principal.perfiles.servicio import FuenteVacia, importar

UNA = Interaccion(9, 406, "H00003", datetime(2024, 12, 2, 18, 54, tzinfo=UTC), "Daniela Cufré", "Va al grano.")


class Respuesta:
    def __init__(self, datos, status_code=200):
        self.datos, self.status_code, self.ok, self.text = datos, status_code, status_code < 400, "detalle"

    def json(self):
        return self.datos


class SesionFalsa:
    """Responde como search_read: aplica el corte por id y el límite."""

    def __init__(self, registros, estado=200):
        self.registros, self.estado, self.headers, self.pedidos = registros, estado, {}, 0

    def post(self, url, json, timeout):
        self.pedidos += 1
        desde = json["domain"][-1][2]
        modelo = url.split("/")[-2]
        return Respuesta([r for r in self.registros[modelo] if r["id"] > desde][: json["limit"]], self.estado)


def comentario(id, **otros):
    datos = {"res_id": 155, "date": "2024-12-02 18:54:00", "author_id": [273, "Daniela Cufré"], "body": "<p>Va al grano.</p>"}
    return {"id": id} | datos | otros


def leer(*comentarios):
    cotizacion = {"id": 155, "name": "H00003", "partner_id": [406, "Néstor Brizuela"]}
    sesion = SesionFalsa({"mail.message": comentarios, "sale.order": [cotizacion]})
    return ComentariosEnOdoo(Odoo("http://odoo.test", "base", "clave", sesion)).leer()


def test_une_el_comentario_con_su_cotizacion_y_su_cliente():
    assert leer(comentario(9)) == [UNA]


def test_saltea_los_comentarios_sin_texto():
    assert leer(comentario(8, body="<p><br></p>"), comentario(9)) == [UNA]


def test_pide_todas_las_paginas():
    sesion = SesionFalsa({"mail.message": [{"id": n} for n in range(1, 2502)]})
    assert len(Odoo("http://odoo.test", "base", "clave", sesion).buscar("mail.message", [], ["id"])) == 2501
    assert sesion.pedidos == 3


@pytest.mark.parametrize(("estado", "motivo"), [(401, "vencido"), (403, "403")])
def test_explica_los_errores(estado, motivo):
    odoo = Odoo("http://odoo.test", "base", "clave", SesionFalsa({"sale.order": []}, estado))
    with pytest.raises(ErrorDeOdoo, match=motivo):
        odoo.buscar("sale.order", [], ["name"])


def test_sin_html_conserva_los_parrafos_y_los_signos():
    assert sin_html("<p>Pidió  <b>3</b> &amp; 4.</p><p>Llamar<br/>tarde</p>") == "Pidió 3 & 4.\nLlamar\ntarde"


class Falsa:
    """Sirve de fuente y de repositorio."""

    def __init__(self, *interacciones):
        self.interacciones = list(interacciones)

    def leer(self):
        return self.interacciones

    async def todas(self):
        return self.interacciones

    async def reemplazar(self, interacciones):
        self.interacciones = list(interacciones)


def test_importar_reemplaza_lo_que_habia():
    repositorio = Falsa()
    assert asyncio.run(importar(Falsa(UNA), repositorio)) == (0, 1)
    assert repositorio.interacciones == [UNA]


def test_una_fuente_vacia_no_borra_nada():
    repositorio = Falsa(UNA)
    with pytest.raises(FuenteVacia):
        asyncio.run(importar(Falsa(), repositorio))
    assert repositorio.interacciones == [UNA]
