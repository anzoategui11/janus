"""Políticas, ofertas y alertas con el bus real y una base en memoria."""

import asyncio
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from test_reglas import CUATRO, OFERTA, regla

from janus.principal.politicas import manejadores as m
from janus.principal.politicas.bus import Bus
from janus.principal.politicas.calendario import ARGENTINA
from janus.principal.politicas.dominio import DocumentoDePolitica
from janus.principal.politicas.mensajes import (
    AprobarPropuesta, CerrarAlerta, DocumentoCambiado, DocumentoRetirado, NotasPendientes, RechazarPropuesta, RevisarOferta,
)
from janus.principal.politicas.ofertas import AlertaCerrada, EstadoDeAlerta
from janus.principal.politicas.personas import Persona, Rol, SinPermiso, equipo_de
from janus.principal.politicas.politica import NoAutomatizable, PropuestaVencida
from janus.principal.politicas.reglas import Estado
from janus.principal.politicas.revisar import esperar_revision
from janus.principal.politicas.servicio import interpretar, revisar_ofertas

LUNES = datetime(2026, 12, 28, 10, tzinfo=ARGENTINA)
HORA = timedelta(hours=1)
HONORARIOS = DocumentoDePolitica("h", "Honorarios", "4%", datetime(2026, 1, 1, tzinfo=UTC), "https://h")
VENCIMIENTOS = replace(HONORARIOS, id="v", titulo="Vencimientos", texto="dos meses", enlace="https://v")
DOS_MESES = regla("meses_de_validez", "mayor_que", 2)

SOCIA = Persona(1, "Graciela", "Socia", Rol.SOCIO, 1)
DIRECTOR = Persona(2, "Gustavo", "Director/a de Ventas", Rol.DIRECTOR, 2, 1)
SUBDIRECTORA = Persona(3, "Florencia", "Subdirector/a Comercial de Ventas", Rol.SUBDIRECTOR, 3, 2)
ANA = Persona(4, "Ana", "Asesora", Rol.OTRO, 7, 3)
OTRO = Persona(5, "Luis", "Asesor", Rol.OTRO, 8, 3)
DE_LEGALES = Persona(6, "Mariana", "Director/a de Legales", Rol.DIRECTOR, 9, 1)
TODAS = [SOCIA, DIRECTOR, SUBDIRECTORA, ANA, OTRO, DE_LEGALES]

MAL = replace(OFERTA, honorarios=Decimal(4_500_000))


class Repositorio:
    def __init__(self, base, id):
        self.base, self.id, self.guardados = base, id, []

    async def obtener(self, id):
        return deepcopy(self.base.get(id))

    async def todas(self):
        return deepcopy(list(self.base.values()))

    async def guardar(self, agregado):
        self.guardados.append(agregado)


class Janus:
    """Todo menos lo de afuera. Hace también de unidad de trabajo."""

    def __init__(self, **reglas_por_texto):
        self.politicas, self.ofertas_, self.revision = {}, {}, None
        self.publicadas, self.falla_odoo, self.falla_modelo = [], False, False
        self.leidas = {"4%": [CUATRO], "dos meses": [DOS_MESES], "charla": []} | reglas_por_texto
        self.en_odoo = []
        self.bus = Bus(
            lambda: Unidad(self),
            {
                AprobarPropuesta: m.aprobar_propuesta, RechazarPropuesta: m.rechazar_propuesta,
                RevisarOferta: m.revisar_oferta, CerrarAlerta: m.cerrar_alerta,
            },
            {
                DocumentoCambiado: [m.ProponerReglas(self)], DocumentoRetirado: [m.retirar_politica],
                NotasPendientes: [m.PublicarNotas(self)],
            },
        )

    async def leer(self, documento):  # el intérprete
        if self.falla_modelo:
            raise TimeoutError
        return self.leidas[documento.texto], [NoAutomatizable("algo", "No dice cuánto.")]

    def publicar(self, oferta, nota):  # las notas de Odoo
        if self.falla_odoo:
            raise ConnectionError
        self.publicadas.append(nota.texto)

    def ofertas(self, seguidas, envios, desde):  # las ventas de Odoo
        self.pedido, self.envios = (seguidas, desde), envios
        return self.en_odoo

    def hacer(self, mensaje):
        asyncio.run(self.bus.despachar(mensaje))

    def aprobar(self, documento, persona=DIRECTOR):
        self.hacer(DocumentoCambiado(documento))
        propuesta = self.politicas[documento.id].propuesta
        self.hacer(AprobarPropuesta(documento.id, propuesta.numero, tuple(range(len(propuesta.reglas))), persona, LUNES))

    def revisar(self, oferta, ahora=LUNES):
        self.hacer(RevisarOferta(oferta, ahora))
        return self.ofertas_[oferta.id].alertas

    def cerrar(self, persona, ahora, motivo="Lo aprobó Ernesto", alerta=1):
        self.hacer(CerrarAlerta(1, alerta, motivo, persona, TODAS, ahora))


class Unidad:
    def __init__(self, janus):
        self.janus, self.eventos = janus, []

    async def __aenter__(self):
        self.politicas = Repositorio(self.janus.politicas, lambda p: p.documento)
        self.ofertas = Repositorio(self.janus.ofertas_, lambda r: r.oferta.id)
        return self

    async def __aexit__(self, *error):
        pass

    async def confirmar(self):
        for repositorio in (self.politicas, self.ofertas):
            for agregado in repositorio.guardados:
                self.eventos += getattr(agregado, "eventos", [])
                if hasattr(agregado, "eventos"):
                    agregado.eventos = []
                repositorio.base[repositorio.id(agregado)] = agregado

    async def ultima_revision(self):
        return self.janus.revision

    async def anotar_revision(self, momento):
        self.janus.revision = momento


@pytest.fixture
def janus():
    j = Janus()
    j.aprobar(HONORARIOS)
    j.aprobar(VENCIMIENTOS)
    return j


# --- Aprobación ---


def test_ninguna_regla_vale_sin_aprobacion():
    j = Janus()
    j.hacer(DocumentoCambiado(HONORARIOS))
    j.revisar(MAL)
    assert j.revisar(MAL, LUNES + HORA) == []


@pytest.mark.parametrize("persona, puede", [(SOCIA, True), (DE_LEGALES, True), (SUBDIRECTORA, False), (ANA, False)])
def test_aprueban_socios_y_directores(persona, puede):
    j = Janus()
    if puede:
        j.aprobar(HONORARIOS, persona)
        assert j.politicas["h"].vigente.decidida_por == persona.nombre
    else:
        with pytest.raises(SinPermiso):
            j.aprobar(HONORARIOS, persona)
        assert j.politicas["h"].vigente is None


def test_la_regla_aprobada_sigue_hasta_aprobar_la_nueva():
    tres = regla("honorarios", "distinto_de", {"porcentaje": 3, "de": "precio"}, "compraventa_comercial")
    j = Janus(**{"3%": [tres]})
    j.aprobar(HONORARIOS)
    j.hacer(DocumentoCambiado(replace(HONORARIOS, texto="3%")))
    politica = j.politicas["h"]
    assert (politica.reglas_vigentes, politica.propuesta.reglas) == ((CUATRO,), (tres,))
    with pytest.raises(PropuestaVencida):
        j.hacer(AprobarPropuesta("h", 1, (0,), SOCIA, LUNES))  # miraba la versión anterior
    j.hacer(RechazarPropuesta("h", 2, SOCIA))
    assert j.politicas["h"].reglas_vigentes == (CUATRO,)


def test_se_aprueban_solo_las_reglas_elegidas():
    j = Janus(**{"4%": [CUATRO, DOS_MESES]})
    j.hacer(DocumentoCambiado(HONORARIOS))
    with pytest.raises(ValueError):
        j.hacer(AprobarPropuesta("h", 1, (), SOCIA, LUNES))
    j.hacer(AprobarPropuesta("h", 1, (1,), SOCIA, LUNES))
    assert j.politicas["h"].reglas_vigentes == (DOS_MESES,)


def test_si_las_reglas_no_cambian_no_hay_nada_que_aprobar():
    j = Janus(**{"cuatro por ciento": [CUATRO]})
    j.aprobar(HONORARIOS)
    j.hacer(DocumentoCambiado(replace(HONORARIOS, texto="cuatro por ciento")))
    assert j.politicas["h"].propuesta is None


class Documentos:
    def __init__(self, *documentos):
        self.documentos = documentos

    async def vigentes(self):
        return list(self.documentos)


def test_un_documento_retirado_pide_aprobar_que_quede_sin_reglas(janus):
    assert asyncio.run(interpretar(Documentos(HONORARIOS), janus.bus)) == []
    politica = janus.politicas["v"]
    assert politica.reglas_vigentes and politica.propuesta.reglas == ()
    janus.hacer(AprobarPropuesta("v", politica.propuesta.numero, (), SOCIA, LUNES))
    assert janus.politicas["v"].reglas_vigentes == ()


def test_si_el_modelo_falla_se_reintenta_en_la_proxima_importacion():
    j = Janus()
    j.falla_modelo = True
    assert asyncio.run(interpretar(Documentos(HONORARIOS), j.bus)) == ["Honorarios"]
    j.falla_modelo = False
    assert asyncio.run(interpretar(Documentos(HONORARIOS), j.bus)) == []
    assert j.politicas["h"].propuesta


# --- Alertas ---


def test_avisa_en_la_segunda_revision(janus):
    assert janus.revisar(MAL) == []
    assert janus.revisar(MAL, LUNES + timedelta(minutes=5)) == []  # a mano, antes de la hora
    [alerta] = janus.revisar(MAL, LUNES + HORA)
    assert alerta.valores == {"Honorarios de la oferta": "$ 4.500.000", "Según la política": "$ 4.000.000"}
    assert len(janus.publicadas) == 1 and "Honorarios" in janus.publicadas[0]
    assert len(janus.revisar(MAL, LUNES + 2 * HORA)) == 1  # no se repite
    assert len(janus.publicadas) == 1


def test_corregida_antes_de_la_segunda_revision_no_genera_alerta(janus):
    janus.revisar(MAL)
    assert janus.revisar(OFERTA, LUNES + HORA) == []
    assert janus.publicadas == []


def con_alerta(janus):
    janus.revisar(MAL)
    janus.revisar(MAL, LUNES + HORA)
    return janus


def test_corregida_despues_se_cierra_sola(janus):
    [alerta] = con_alerta(janus).revisar(OFERTA, LUNES + 2 * HORA)
    assert alerta.estado is EstadoDeAlerta.CORREGIDA
    assert "ya cumple" in janus.publicadas[-1]


def test_modificada_que_rompe_la_misma_politica_actualiza_la_alerta(janus):
    [alerta] = con_alerta(janus).revisar(replace(MAL, honorarios=Decimal(5_000_000)), LUNES + 2 * HORA)
    assert alerta.abierta and alerta.valores["Honorarios de la oferta"] == "$ 5.000.000"


@pytest.mark.parametrize("corrige_la_primera", [False, True])
def test_modificada_que_rompe_otra_politica_genera_una_alerta_nueva(janus, corrige_la_primera):
    con_alerta(janus)
    otra = replace(OFERTA if corrige_la_primera else MAL, vence=OFERTA.vence.replace(month=6))
    assert len(janus.revisar(otra, LUNES + 2 * HORA)) == 1  # también tiene su hora para corregirla
    primera, segunda = janus.revisar(otra, LUNES + 3 * HORA)
    assert primera.abierta is not corrige_la_primera
    assert (segunda.titulo, segunda.abierta) == ("Vencimientos", True)
    assert any("Vencimientos" in n for n in janus.publicadas)


def test_cambiar_una_politica_no_revisa_de_nuevo_lo_ya_revisado():
    tres = regla("honorarios", "distinto_de", {"porcentaje": 3, "de": "precio"}, "compraventa_comercial")
    j = Janus(**{"3%": [tres]})
    j.aprobar(HONORARIOS)
    j.revisar(OFERTA)
    j.aprobar(replace(HONORARIOS, texto="3%"))
    j.revisar(OFERTA, LUNES + HORA)
    assert j.revisar(OFERTA, LUNES + 2 * HORA) == []
    cambiada = replace(OFERTA, vence=None)  # si la oferta cambia, vale la política nueva
    j.revisar(cambiada, LUNES + 3 * HORA)
    assert len(j.revisar(cambiada, LUNES + 4 * HORA)) == 1


def test_una_politica_que_nunca_se_le_aplico_si_se_revisa():
    j = Janus()
    j.aprobar(VENCIMIENTOS)
    j.revisar(MAL)
    j.aprobar(HONORARIOS)
    j.revisar(MAL, LUNES + HORA)
    assert len(j.revisar(MAL, LUNES + 2 * HORA)) == 1


def test_cancelada_cierra_y_confirmada_sigue(janus):
    [alerta] = con_alerta(janus).revisar(replace(MAL, estado=Estado.CONFIRMADA), LUNES + 2 * HORA)
    assert alerta.abierta
    [alerta] = janus.revisar(replace(MAL, estado=Estado.CANCELADA), LUNES + 3 * HORA)
    assert alerta.estado is EstadoDeAlerta.CANCELADA


def test_cancelada_y_vuelta_a_enviar_igual_se_revisa_de_nuevo(janus):
    con_alerta(janus).revisar(replace(MAL, estado=Estado.CANCELADA), LUNES + 2 * HORA)
    janus.revisar(MAL, LUNES + 3 * HORA)
    primera, segunda = janus.revisar(MAL, LUNES + 4 * HORA)
    assert not primera.abierta and segunda.abierta


def test_una_regla_retirada_cierra_la_alerta_recien_cuando_cambia_la_oferta(janus):
    con_alerta(janus)
    janus.hacer(DocumentoRetirado("h"))
    janus.hacer(AprobarPropuesta("h", janus.politicas["h"].propuesta.numero, (), SOCIA, LUNES))
    assert janus.revisar(MAL, LUNES + 2 * HORA)[0].abierta
    [alerta] = janus.revisar(OFERTA, LUNES + 3 * HORA)
    assert alerta.estado is EstadoDeAlerta.SIN_REGLA and "ya no rige" in janus.publicadas[-1]
    assert janus.revisar(MAL, LUNES + 4 * HORA) == [alerta]  # sin regla no hay otra


def test_lo_que_no_se_puede_comprobar_queda_a_la_vista(janus):
    assert janus.revisar(replace(MAL, precio=None)) == []
    assert list(janus.ofertas_[1].sin_comprobar) == ["Honorarios"]


# --- Quién ve y quién cierra ---


def visible_para(janus, ahora):
    revisada = janus.ofertas_[1]
    return {p.nombre for p in TODAS if revisada.la_ve(revisada.alertas[0], p, TODAS, ahora)}


def test_la_direccion_la_ve_a_los_dos_dias_habiles_y_los_socios_nunca(janus):
    con_alerta(janus)
    creada = LUNES + HORA
    assert visible_para(janus, creada + timedelta(days=2) - HORA) == {"Ana"}
    assert visible_para(janus, creada + timedelta(days=2)) == {"Ana", "Florencia", "Gustavo"}


@pytest.mark.parametrize("asesor", [None, 99])  # sin asesor, o con uno que ya no está en el organigrama
def test_sin_asesor_la_ve_y_la_cierra_la_direccion_de_ventas(janus, asesor):
    huerfana = replace(MAL, asesor_id=asesor)
    janus.revisar(huerfana)
    janus.revisar(huerfana, LUNES + HORA)
    assert visible_para(janus, LUNES + HORA) == {"Florencia", "Gustavo"}
    janus.cerrar(SUBDIRECTORA, LUNES + HORA)
    assert janus.ofertas_[1].alertas[0].cerrada_por == "Florencia"


def test_equipo():
    assert equipo_de(DIRECTOR, TODAS) == {3, 7, 8}
    assert equipo_de(SUBDIRECTORA, TODAS) == {7, 8}
    assert equipo_de(SOCIA, TODAS) == equipo_de(ANA, TODAS) == set()


def test_el_asesor_cierra_con_un_motivo_y_la_direccion_lo_ve(janus):
    con_alerta(janus)
    with pytest.raises(ValueError):
        janus.cerrar(ANA, LUNES + 2 * HORA, "  ")
    for persona in (OTRO, SOCIA, DIRECTOR):  # el director todavía no la ve
        with pytest.raises(SinPermiso):
            janus.cerrar(persona, LUNES + 2 * HORA)
    janus.cerrar(ANA, LUNES + 2 * HORA)
    assert janus.publicadas[-1] == "Ana cerró la alerta por la política «Honorarios». Motivo: Lo aprobó Ernesto"
    assert visible_para(janus, LUNES + 2 * HORA) == {"Ana", "Florencia", "Gustavo"}
    with pytest.raises(AlertaCerrada):
        janus.cerrar(ANA, LUNES + 3 * HORA)


@pytest.mark.parametrize("persona", [DIRECTOR, SUBDIRECTORA])
def test_la_direccion_cierra_cuando_ya_la_ve(janus, persona):
    con_alerta(janus)
    janus.cerrar(persona, LUNES + timedelta(days=3))
    assert janus.ofertas_[1].alertas[0].cerrada_por == persona.nombre


def test_lo_explicado_no_vuelve_a_avisar_salvo_que_cambie(janus):
    con_alerta(janus)
    janus.cerrar(ANA, LUNES + 2 * HORA)
    otro_vencimiento = replace(MAL, vence=OFERTA.enviada)
    janus.revisar(otro_vencimiento, LUNES + 3 * HORA)
    assert len(janus.revisar(otro_vencimiento, LUNES + 4 * HORA)) == 1
    otro_importe = replace(MAL, honorarios=Decimal(9_000_000))
    janus.revisar(otro_importe, LUNES + 5 * HORA)
    assert len(janus.revisar(otro_importe, LUNES + 6 * HORA)) == 2


# --- La revisión de cada hora ---


def test_si_odoo_no_acepta_la_nota_la_alerta_queda_y_se_reintenta(janus):
    janus.en_odoo, janus.falla_odoo = [MAL], True
    for horas in range(2):
        asyncio.run(revisar_ofertas(janus, janus.bus, LUNES + horas * HORA))
    assert len(janus.ofertas_[1].alertas) == 1 and janus.publicadas == []
    janus.falla_odoo = False
    for horas in (2, 3):
        asyncio.run(revisar_ofertas(janus, janus.bus, LUNES + horas * HORA))
    assert len(janus.publicadas) == 1


def test_sigue_solo_lo_que_hace_falta(janus):
    janus.en_odoo = [MAL, replace(OFERTA, id=2)]
    asyncio.run(revisar_ofertas(janus, janus.bus, LUNES))
    assert janus.pedido == (set(), None)
    asyncio.run(revisar_ofertas(janus, janus.bus, LUNES + HORA))
    assert janus.pedido == ({1, 2}, LUNES)
    assert janus.envios == {1: OFERTA.enviada, 2: OFERTA.enviada}
    janus.en_odoo = [replace(OFERTA, estado=Estado.CONFIRMADA), replace(OFERTA, id=2, estado=Estado.CANCELADA)]
    asyncio.run(revisar_ofertas(janus, janus.bus, LUNES + 2 * HORA))
    asyncio.run(revisar_ofertas(janus, janus.bus, LUNES + 3 * HORA))
    assert janus.pedido[0] == set() and janus.envios == {1: OFERTA.enviada}  # si la 2 se reenvía, tendrá otra fecha


def test_sin_reglas_aprobadas_no_se_mira_ninguna_oferta():
    j = Janus()
    j.en_odoo = [MAL]
    assert asyncio.run(revisar_ofertas(j, j.bus, LUNES)) == 0
    assert j.ofertas_ == {} and j.revision is None


@pytest.mark.parametrize("duerme_hasta, revisa", [("2026-12-28 23:00", "2026-12-29 09:00"), ("2027-01-02 11:00", "2027-01-04 09:00")])
def test_al_volver_de_una_suspension_no_revisa_fuera_de_horario(duerme_hasta, revisa):
    ahora = LUNES.replace(hour=17, minute=30)

    async def dormir(segundos):
        nonlocal ahora
        ahora += timedelta(seconds=segundos)
        if ahora == LUNES.replace(hour=17, minute=40):
            ahora = datetime.fromisoformat(duerme_hasta).replace(tzinfo=ARGENTINA)

    asyncio.run(esperar_revision(lambda: ahora, dormir))
    assert ahora == datetime.fromisoformat(revisa).replace(tzinfo=ARGENTINA)
