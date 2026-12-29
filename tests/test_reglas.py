"""Reglas contra ofertas, sin LLM, Odoo ni base."""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from janus.principal.politicas.adaptadores.nvidia import InterpreteConModelo, RespuestaIlegible, interpretar
from janus.principal.politicas.calendario import ARGENTINA, proxima_revision, sumar_dias_habiles
from janus.principal.politicas.reglas import FaltaDato, Oferta, Operacion, Regla, ReglaInvalida, sumar_meses

OFERTA = Oferta(
    1, "S1", Operacion.COMPRAVENTA_COMERCIAL, 7, "Ana", Decimal(4_000_000), Decimal(100_000_000), None,
    date(2026, 12, 28), date(2027, 1, 27), False, True,
)


def regla(dato, comparacion, valor, *para):
    return Regla.desde_dict({"cita": "x", "para": list(para), "alertar_si": {"dato": dato, comparacion: valor}})


CUATRO = regla("honorarios", "distinto_de", {"porcentaje": 4, "de": "precio"}, "compraventa_comercial")


@pytest.mark.parametrize("honorarios, rompe", [(4_000_000, False), (4_000_001, False), (4_500_000, True), (3_000_000, True)])
def test_honorarios_sobre_el_precio(honorarios, rompe):
    assert bool(CUATRO.rompe(replace(OFERTA, honorarios=Decimal(honorarios)))) is rompe


def test_alquiler_comercial_sobre_36_meses():
    r = regla("honorarios", "distinto_de", {"porcentaje": 5, "de": "alquiler", "meses": 36}, "alquiler_comercial")
    oferta = replace(OFERTA, operacion=Operacion.ALQUILER_COMERCIAL, alquiler=Decimal(3_040_000), honorarios=Decimal(5_472_000))
    assert r.rompe(oferta) is None
    assert r.rompe(replace(oferta, honorarios=Decimal(3_648_000))) == {
        "Honorarios de la oferta": "$ 3.648.000", "Según la política": "$ 5.472.000",
    }


def test_sin_precio_no_se_da_por_cumplida():
    with pytest.raises(FaltaDato):
        CUATRO.rompe(replace(OFERTA, precio=None))


@pytest.mark.parametrize(
    "vence, rompe", [(date(2027, 2, 28), False), (date(2027, 3, 1), True), (None, True), (date(2027, 1, 1), False)]
)
def test_validez(vence, rompe):
    assert bool(regla("meses_de_validez", "mayor_que", 2).rompe(replace(OFERTA, vence=vence))) is rompe


def test_licencia_y_equipo():
    licencia, equipo = regla("asesor_de_licencia", "es", True), regla("asesor_del_equipo", "es", False)
    assert licencia.rompe(OFERTA) is None and equipo.rompe(OFERTA) is None
    assert licencia.rompe(replace(OFERTA, asesor_de_licencia=True))
    assert equipo.rompe(replace(OFERTA, asesor_del_equipo=False))
    with pytest.raises(FaltaDato):
        licencia.rompe(replace(OFERTA, asesor_de_licencia=None))


@pytest.mark.parametrize(
    "datos",
    [
        {},
        "no es un objeto",
        {"cita": "x", "alertar_si": {"dato": "simpatia", "menor_que": 3}},
        {"cita": "x", "alertar_si": {"dato": "asesor_de_licencia", "mayor_que": 3}},
        {"cita": "x", "alertar_si": {"dato": "asesor_de_licencia", "es": "tal vez"}},
        {"cita": "x", "alertar_si": {"dato": "meses_de_validez", "mayor_que": "dos"}},
        {"cita": "x", "alertar_si": {"dato": "meses_de_validez", "mayor_que": 2, "menor_que": 5}},
        {"cita": " ", "alertar_si": {"dato": "asesor_de_licencia", "es": True}},
        {"cita": "x", "alertar_si": {"dato": "honorarios", "menor_que": {"porcentaje": 3, "de": "precio"}}},
        {"cita": "x", "para": ["alquiler_comercial"], "alertar_si": {"dato": "honorarios", "menor_que": {"porcentaje": 3, "de": "precio"}}},
        {"cita": "x", "para": ["tasacion"], "alertar_si": {"dato": "honorarios", "menor_que": {"pesos": "razonable"}}},
        {"cita": "x", "para": ["tasacion"], "alertar_si": {"dato": "honorarios", "menor_que": {"pesos": 1, "porcentaje": 3}}},
        {"cita": "x", "para": ["mudanza"], "alertar_si": {"dato": "asesor_de_licencia", "es": True}},
    ],
)
def test_lo_que_no_es_una_regla_no_pasa(datos):
    with pytest.raises(ReglaInvalida):
        Regla.desde_dict(datos)


def test_ida_y_vuelta():
    for r in (CUATRO, regla("asesor_del_equipo", "es", False), regla("honorarios", "distinto_de", {"pesos": 180000}, "tasacion")):
        assert Regla.desde_dict(r.como_dict()) == r


TEXTO = "Las propuestas vencen a los dos\nmeses. Los honorarios se bajan dentro de lo razonable."


def test_del_modelo_solo_pasan_reglas_validas_con_citas_reales():
    reglas, otras = interpretar(
        """```json
        {"automatizables": [
          {"cita": "Las propuestas vencen a los dos meses.", "alertar_si": {"dato": "meses_de_validez", "mayor_que": 2}},
          {"cita": "Las propuestas vencen al mes.", "alertar_si": {"dato": "meses_de_validez", "mayor_que": 1}},
          {"cita": "Los honorarios se bajan dentro de lo razonable.", "alertar_si": {"dato": "honorarios", "menor_que": "razonable"}},
          "cualquier cosa"],
         "no_automatizables": [{"cita": "dentro de lo razonable", "motivo": "No dice cuánto."}]}
        ```""",
        TEXTO,
    )
    assert [r.valor for r in reglas] == [2]
    assert len(otras) == 4


def proponer(cita, texto, **alertar_si):
    para = ["compraventa_comercial"] if alertar_si["dato"] == "honorarios" else []
    propuesta = {"cita": cita, "para": para, "alertar_si": alertar_si}
    return interpretar(json.dumps({"automatizables": [propuesta], "no_automatizables": []}), texto)


@pytest.mark.parametrize("cita", ["...", "«»", " - "])
def test_una_cita_sin_palabras_no_pasa(cita):
    reglas, [otra] = proponer(cita, "Hola a todos...", dato="asesor_de_licencia", es=True)
    assert reglas == [] and "no está en el documento" in otra.motivo


def test_un_numero_que_la_cita_no_dice_no_pasa():
    tres = {"porcentaje": 3, "de": "precio"}
    reglas, [otra] = proponer("dentro de lo razonable", TEXTO, dato="honorarios", menor_que=tres)
    assert reglas == [] and "ningún número" in otra.motivo
    reglas, _ = proponer("Una propuesta vence rápido", "Una propuesta vence rápido", dato="meses_de_validez", mayor_que=1)
    assert reglas == []


@pytest.mark.parametrize("cita", ["Vencen al mes 2", "Dos meses y listo", "Duran UN MES", "Valen un año", "A los sesenta días"])
def test_un_numero_en_palabras_vale(cita):
    reglas, otras = proponer(cita, cita, dato="meses_de_validez", mayor_que=2)
    assert len(reglas) == 1 and otras == []


@pytest.mark.parametrize("respuesta", ["No sé.", "{}", '{"automatizables": 3, "no_automatizables": []}', '{"automatizables": ['])
def test_una_respuesta_ilegible_es_un_error(respuesta):
    with pytest.raises(RespuestaIlegible):
        interpretar(respuesta, TEXTO)


def test_reintenta_una_vez_si_no_se_entiende():
    class Modelo:
        respuestas = ["{", '{"automatizables": [], "no_automatizables": []}']

        async def ainvoke(self, _):
            return SimpleNamespace(text=self.respuestas.pop(0))

    documento = SimpleNamespace(titulo="Honorarios", texto=TEXTO)
    assert asyncio.run(InterpreteConModelo(Modelo()).leer(documento)) == ([], [])


def test_sumar_meses_respeta_el_fin_de_mes():
    assert sumar_meses(date(2026, 12, 31), 2) == date(2027, 2, 28)


@pytest.mark.parametrize(
    "ahora, proxima",
    [
        ("2026-12-29 10:58", "2026-12-29 11:00"),
        ("2026-12-29 11:00", "2026-12-29 12:00"),
        ("2026-12-29 17:30", "2026-12-29 18:00"),
        ("2026-12-29 18:00", "2026-12-30 09:00"),
        ("2027-01-01 18:20", "2027-01-04 09:00"),  # viernes a la tarde
    ],
)
def test_proxima_revision(ahora, proxima):
    ahora, proxima = (datetime.fromisoformat(m).replace(tzinfo=ARGENTINA) for m in (ahora, proxima))
    assert proxima_revision(ahora) == proxima
    # El mismo instante, dicho en la hora de otro servidor.
    assert proxima_revision(ahora.astimezone(UTC)) == proxima


def test_dias_habiles():
    martes = datetime(2026, 12, 29, 11, tzinfo=ARGENTINA)
    assert sumar_dias_habiles(martes, 2) == martes + timedelta(days=2)
    assert sumar_dias_habiles(martes + timedelta(days=2), 2) == martes + timedelta(days=6)  # jueves a lunes
