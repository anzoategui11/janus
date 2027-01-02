"""El reporte de marketing, sin Odoo, PostgreSQL ni NVIDIA."""

import asyncio
import io
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from test_perfiles import SesionFalsa

from janus.fuentes.odoo import Odoo
from janus.marketing.adaptadores import csv
from janus.marketing.adaptadores.odoo import MarketingEnOdoo
from janus.marketing.api import rutas
from janus.marketing.arranque import copiar_cada_dia, falta_copiar
from janus.marketing.dominio import Consulta, Datos, Estado, SinDatos, armar_reporte, meses_de_campaña
from janus.marketing.presentacion import cifras_ajenas, totales
from janus.marketing.servicio import FuenteVacia, Marketing, ResumenNoDisponible
from janus.principal.api import crear_api

DIC, NOV, ENE = date(2026, 12, 1), date(2026, 11, 1), date(2027, 1, 1)
VERANO = "Wonder - Verano 2027"
AHORA = datetime(2027, 1, 2, 15, tzinfo=UTC)


def consulta(id, llego, estado=Estado.PERDIDA, campaña=None, cerro=None, origen="Instagram", cotizada=None):
    cotizada = estado is Estado.CONVERTIDA if cotizada is None else cotizada
    return Consulta(id, llego, "Alquiler comercial", origen, campaña, cotizada, estado, cerro)


DATOS = Datos(
    (
        consulta("a", date(2026, 11, 28), Estado.CONVERTIDA, VERANO, date(2026, 12, 4)),
        consulta("b", date(2026, 12, 3), Estado.CONVERTIDA, VERANO, date(2027, 1, 2)),
        consulta("c", date(2026, 12, 5), Estado.CONVERTIDA, None, date(2026, 12, 20), "Referido"),
        consulta("d", date(2026, 12, 9), cotizada=True),
        consulta("e", date(2026, 12, 30), Estado.ABIERTA, VERANO),
        consulta("f", date(2027, 1, 2), Estado.ABIERTA, VERANO),
    ),
    {NOV: Decimal(900), DIC: Decimal(3000), ENE: Decimal(5000)},
    ("Un aviso.",),
)


# --- Métricas ---


def test_las_cifras_del_mes():
    r = armar_reporte(DATOS, DIC)
    assert (r.del_mes.consultas, r.del_mes.cotizadas, r.del_mes.convertidas, r.del_mes.abiertas, r.del_mes.perdidas) == (4, 3, 2, 1, 1)
    assert (r.del_mes.tasa_de_cotizacion, r.del_mes.tasa_de_conversion, r.del_mes.tasa_atribuible) == (75, 50, 50)
    assert r.cerradas_en_el_mes == 2  # una había llegado en noviembre


def test_la_campaña_cuenta_desde_que_empezo_hasta_el_mes_elegido():
    [verano] = armar_reporte(DATOS, DIC).campañas
    assert (verano.cuenta.consultas, verano.cuenta.convertidas, verano.pauta) == (3, 2, 3000)
    assert (verano.costo_por_consulta, verano.costo_por_conversion) == (1000, 1500)
    [verano] = armar_reporte(DATOS, ENE).campañas
    assert (verano.cuenta.consultas, verano.pauta) == (4, 8000)


@pytest.mark.parametrize(("nombre", "meses"), [
    (VERANO, [DIC, ENE, date(2027, 2, 1)]),
    ("Wonder - Otoño 2026", [date(2026, 3, 1), date(2026, 4, 1), date(2026, 5, 1)]),
    ("Wonder - Primavera 2026", [date(2026, 9, 1), date(2026, 10, 1), NOV]),
    ("Día de la madre", []),
])
def test_los_meses_de_una_campaña(nombre, meses):
    assert list(meses_de_campaña(nombre)) == meses


def test_sin_pauta_o_sin_conversiones_no_hay_costo():
    sin_pauta = replace(DATOS, pauta={})
    assert armar_reporte(sin_pauta, DIC).campañas[0].costo_por_conversion is None
    sin_conversiones = replace(DATOS, consultas=(consulta("a", DIC, campaña=VERANO),))
    [verano] = armar_reporte(sin_conversiones, DIC).campañas
    assert (verano.costo_por_consulta, verano.costo_por_conversion) == (3000, None)


def test_la_ventana_son_doce_meses_y_no_empieza_antes_que_los_datos():
    assert [m for m, _ in armar_reporte(DATOS, DIC).tendencia] == [NOV, DIC]
    vieja = replace(DATOS, consultas=(*DATOS.consultas, consulta("v", date(2024, 12, 1))))
    r = armar_reporte(vieja, DIC)
    assert len(r.tendencia) == 12 and r.tendencia[0][0] == date(2026, 1, 1)
    assert "v" not in {c.id for c in r.consultas}


def test_un_mes_sin_consultas_no_tiene_reporte():
    with pytest.raises(SinDatos, match="marzo de 2027"):
        armar_reporte(DATOS, date(2027, 3, 1))


def test_los_csv_suman_lo_mismo_que_el_reporte():
    r = armar_reporte(DATOS, DIC)
    assert sum(c.consultas for _, _, c in r.origenes_por_mes) == r.de_la_ventana.consultas == len(r.consultas)
    assert sum(c.convertidas for _, _, c in r.origenes_por_mes) == r.de_la_ventana.convertidas
    assert sum(m.consultas for _, m, _ in r.origenes) == r.del_mes.consultas
    assert sum(c.consultas for _, c in r.tendencia) == r.de_la_ventana.consultas


# --- Odoo ---


def lead(id, **otros):
    datos = {"create_date": "2026-12-03 15:00:00", "active": True, "stage_id": [1, "Nuevo"], "team_id": [13, "Comercial - Alquileres"],
             "source_id": [13, "Instagram"], "campaign_id": False, "order_ids": []}
    return {"id": id} | datos | otros


def leer(leads, ordenes=(), clave="clave"):
    """Cada orden es (consulta, estado, fecha)."""
    leads = [x | {"order_ids": [n for n, o in enumerate(ordenes, 1) if o[0] == x["id"]]} for x in leads]

    class Sesion(SesionFalsa):
        campos: ClassVar[set] = set()

        def post(self, url, json, timeout):
            self.campos |= set(json["fields"])
            return super().post(url, json, timeout)

    sesion = Sesion({
        "crm.lead": leads,
        "sale.order": [{"id": n, "state": o[1], "date_order": o[2]} for n, o in enumerate(ordenes, 1)],
        "purchase.order": [
            {"id": 1, "partner_id": [299, "Wonder"], "date_order": "2026-12-09 12:00:00"},
            {"id": 2, "partner_id": [299, "Wonder"], "date_order": "2026-12-20 12:00:00"},
            {"id": 3, "partner_id": [7, "Otro"], "date_order": "2026-12-20 12:00:00"},
        ],
        "product.product": [{"id": 5, "default_code": "PAUTA"}],
        "purchase.order.line": [
            {"id": 1, "order_id": [1, "P1"], "price_subtotal": 2500000.0}, {"id": 2, "order_id": [2, "P2"], "price_subtotal": 900000.0},
        ],
    })
    return MarketingEnOdoo(Odoo("http://odoo.test", "base", "clave", sesion), clave).leer(), sesion.campos


def test_define_el_estado_por_la_cotizacion():
    dia = "2026-12-10 15:00:00"
    datos, _ = leer(
        [lead(1), lead(2, active=False), lead(3, active=False), lead(4, stage_id=[4, "Ganado"]), lead(5), lead(6, active=False)],
        [(1, "sale", dia), (3, "sale", dia), (5, "draft", dia), (6, "cancel", dia)],
    )
    assert [(c.estado, c.cotizada) for c in datos.consultas] == [
        (Estado.CONVERTIDA, True), (Estado.PERDIDA, False), (Estado.CONVERTIDA, True),
        (Estado.ABIERTA, False), (Estado.ABIERTA, False), (Estado.PERDIDA, True),
    ]
    assert datos.consultas[0].cerro == date(2026, 12, 10) and datos.consultas[1].cerro is None
    perdida, ganada = datos.avisos
    assert "perdidas" in perdida and ": 1." in perdida and "ganadas" in ganada and ": 1." in ganada


def test_usa_la_hora_de_argentina_y_deja_afuera_a_legales():
    datos, _ = leer([lead(1, create_date="2027-01-01 02:30:00"), lead(2, team_id=[17, "Legales Comercial - Alquileres"]), lead(3, team_id=False)])
    assert [c.llego for c in datos.consultas] == [date(2026, 12, 31)]


def test_suma_solo_la_pauta_de_wonder():
    datos, _ = leer([lead(1)])
    assert datos.pauta == {DIC: Decimal(3400000)}


def test_el_identificador_es_estable_y_depende_de_la_clave():
    (uno, dos), _ = leer([lead(1), lead(2)])[0].consultas, None
    assert uno.id == leer([lead(1)])[0].consultas[0].id != dos.id
    assert uno.id != leer([lead(1)], clave="otra")[0].consultas[0].id
    assert uno.id.startswith("C") and len(uno.id) == 17  # con una letra, Excel no lo toma como número


def test_no_pide_datos_personales_ni_importes_de_clientes():
    # Un campo que apunta a otro registro trae también su nombre. El de una consulta es su título: por eso no va opportunity_id.
    _, campos = leer([lead(1)], [(1, "sale", "2026-12-10 15:00:00")])
    assert campos == {
        "create_date", "active", "stage_id", "team_id", "source_id", "campaign_id", "order_ids", "state", "date_order",
        "partner_id", "default_code", "order_id", "price_subtotal",  # los de compras: el proveedor es Wonder
    }


# --- Archivos ---


def test_los_csv_se_abren_en_un_excel_en_español():
    r = armar_reporte(DATOS, DIC)
    contenido = csv.campanas(r)
    assert contenido.startswith(b"\xef\xbb\xbf")
    renglon = contenido.decode("utf-8-sig").splitlines()[1]
    assert renglon == "Wonder - Verano 2027;3;2;2;1;66,67;66,67;3000,00;1000,00;1500,00"
    consultas = csv.consultas(r).decode("utf-8-sig").splitlines()
    assert consultas[1] == "a;28/11/2026;Alquiler comercial;Instagram;Wonder - Verano 2027;Sí;Convertida;04/12/2026"
    assert "Sin campaña" in consultas[3] and len(consultas) == 6


def test_un_origen_no_puede_ser_una_formula():
    datos = replace(DATOS, consultas=(consulta("a", DIC, origen='=HYPERLINK("http://x")'),))
    assert ";\"'=HYPERLINK" in csv.consultas(armar_reporte(datos, DIC)).decode("utf-8-sig")


# --- Servicio ---


class Falso:
    """Sirve de fuente y de repositorio."""

    def __init__(self, datos=DATOS, copia=None):
        self.datos, self.copia = datos, copia

    def leer_odoo(self):
        if isinstance(self.datos, Exception):
            raise self.datos
        return self.datos

    async def leer(self):
        return self.copia

    async def ultima(self):
        return self.copia and self.copia[0]

    async def guardar(self, datos, cuando):
        self.copia = cuando, datos


class Redactor:
    def __init__(self, *respuestas):
        self.respuestas, self.recibido = list(respuestas), []

    async def redactar(self, totales):
        self.recibido.append(totales)
        return self.respuestas.pop(0)


def armar(falso, redactor=None):
    return Marketing(lambda: type("F", (), {"leer": lambda _: falso.leer_odoo()})(), falso, redactor)


def test_una_fuente_vacia_no_borra_la_copia():
    falso = Falso(Datos((), {}), (AHORA, DATOS))
    with pytest.raises(FuenteVacia):
        asyncio.run(armar(falso).copiar(AHORA))
    assert falso.copia == (AHORA, DATOS)


@pytest.mark.parametrize(("texto", "ajenas"), [
    ("Llegaron 4 consultas y 2 se convirtieron (50,0 %), con $ 1.500 de costo.", []),
    ("Llegaron 77 consultas.", ["77"]),
    ("La conversión fue del 50 %.", ["50"]),  # el dato dice 50,0: no se redondea
    ("Se convirtieron dos, la mitad.", ["mitad"]),
    ("Costó $ 1.500, el doble.", ["doble"]),
    ("Once se convirtieron.", ["Once"]),
])
def test_encuentra_las_cifras_que_no_estan_en_los_datos(texto, ajenas):
    assert cifras_ajenas(texto, totales(armar_reporte(DATOS, DIC))) == ajenas


def test_el_resumen_se_pide_otra_vez_si_inventa_y_despues_se_abandona():
    falso = Falso(copia=(AHORA, DATOS))
    redactor = Redactor("Llegaron 99.", "Llegaron  4\nconsultas.")
    assert asyncio.run(armar(falso, redactor).resumen(DIC)) == "Llegaron 4 consultas."
    with pytest.raises(ResumenNoDisponible):
        asyncio.run(armar(falso, Redactor("Son 99.", "")).resumen(DIC))
    with pytest.raises(ResumenNoDisponible):
        asyncio.run(armar(falso).resumen(DIC))


def test_los_extremos_los_dice_el_codigo():
    datos = totales(armar_reporte(DATOS, DIC))
    assert "El que más convierte es Referido (100,0 %) y el que menos, Instagram (50,0 %)." in datos
    assert "Campaña en curso ese mes: Wonder - Verano 2027" in datos and "todavía puede subir" in datos


def test_el_modelo_recibe_solo_totales():
    redactor = Redactor("Llegaron 4 consultas.")
    datos = replace(DATOS, consultas=tuple(replace(c, id=f"id-{c.id}") for c in DATOS.consultas))
    asyncio.run(armar(Falso(copia=(AHORA, datos)), redactor).resumen(DIC))
    assert "id-" not in redactor.recibido[0] and "28/11" not in redactor.recibido[0]


@pytest.mark.parametrize(("ultima", "ahora", "falta"), [
    (None, "2027-01-02T15:00", True),
    ("2027-01-02T09:00", "2027-01-02T15:00", False),  # a las 6 en punto de Argentina
    ("2027-01-02T08:59", "2027-01-02T15:00", True),
    ("2027-01-01T10:00", "2027-01-02T08:59", False),  # todavía no son las 6
])
def test_copia_una_vez_por_dia_desde_las_seis(ultima, ahora, falta):
    def momento(t):
        return t and datetime.fromisoformat(t).replace(tzinfo=UTC)

    assert falta_copiar(momento(ultima), momento(ahora)) is falta


def test_si_la_copia_falla_reintenta_y_despues_espera_al_dia_siguiente():
    falso, esperas = Falso(datos=RuntimeError("se cortó")), []
    ahora = [AHORA]

    async def dormir(segundos):
        esperas.append(segundos)
        ahora[0] += timedelta(seconds=segundos)
        falso.datos = DATOS
        if len(esperas) == 3:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(copiar_cada_dia(armar(falso), lambda: ahora[0], dormir))
    assert esperas == [900, 60, 60] and falso.copia[0] == AHORA + timedelta(seconds=900)


# --- Web ---


@pytest.fixture
def cliente():
    @asynccontextmanager
    async def historias(api):
        api.include_router(rutas(armar(Falso(copia=(AHORA, DATOS)), Redactor("Son 99.", "Son 98."))))
        yield

    with TestClient(crear_api(historias)) as cliente:
        yield cliente


def test_el_reporte_en_la_web(cliente):
    inicio = cliente.get("/marketing/meses").json()
    assert inicio["meses"] == ["2027-01", "2026-12", "2026-11"] and inicio["avisos"] == ["Un aviso."]
    r = cliente.get("/marketing/reporte", params={"mes": "2026-12"}).json()
    assert r["del_mes"]["convertidas"] == 2 and r["campanas"][0]["costo_por_conversion"] == 1500
    assert cliente.get("/marketing/reporte", params={"mes": "2026-03"}).status_code == 404
    assert cliente.get("/marketing/reporte", params={"mes": "2026-13"}).status_code == 422
    assert cliente.get("/marketing/resumen", params={"mes": "2026-12"}).status_code == 503


def test_descarga_los_archivos(cliente):
    respuesta = cliente.get("/marketing/consultas.csv", params={"mes": "2026-12"})
    assert 'filename="consultas-2026-12.csv"' in respuesta.headers["content-disposition"]
    assert cliente.get("/marketing/clientes.csv", params={"mes": "2026-12"}).status_code == 422
    pdf = cliente.post("/marketing/pdf", json={"mes": "2026-12", "resumen": "Subió <b>mucho</b> & bien, según Wonder."})
    texto = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "diciembre de 2026" in texto and "Subió <b>mucho</b> & bien" in texto and "Verano 2027" in texto
    assert "02/01/2027 a las 12:00" in texto  # en hora de Argentina
    assert cliente.post("/marketing/pdf", json={"mes": "2026-12", "resumen": "Genial 🎉"}).status_code == 422


def test_sin_copia_lo_dice():
    @asynccontextmanager
    async def historias(api):
        api.include_router(rutas(armar(Falso())))
        yield

    with TestClient(crear_api(historias)) as cliente:
        respuesta = cliente.get("/marketing/meses")
    assert respuesta.status_code == 404 and "todavía no copió" in respuesta.json()["detail"]
