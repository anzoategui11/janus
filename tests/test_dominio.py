import pytest
from dobles import articulo

from janus.consultas_legales.dominio import (
    Etiqueta,
    RevisorDeCitas,
    con_terminos_legales,
    etiquetas_posibles,
    intercalar,
    separar_etiqueta,
)


def revisar(texto, permitidos):
    revisor = RevisorDeCitas(permitidos)
    salida = "".join(revisor.recibir(letra) for letra in texto) + revisor.terminar()
    return salida, revisor


@pytest.mark.parametrize(
    ("texto", "salida", "citados", "quitadas"),
    [
        ("Dos años [art. 1198].", "Dos años [art. 1198].", ["1198"], []),
        ("Dos años [art. 9999].", "Dos años .", [], ["9999"]),
        ("Ver [arts. 1198 y 700 Bis].", "Ver [art. 1198][art. 700 bis].", ["1198", "700 bis"], []),
        ("Una [nota] común.", "Una [nota] común.", [], []),
        ("Queda abierto [art. 11", "Queda abierto [art. 11", [], []),
    ],
)
def test_solo_pasan_las_citas_de_articulos_encontrados(texto, salida, citados, quitadas):
    obtenido, revisor = revisar(texto, {"1198", "700 bis"})
    assert (obtenido, revisor.citados, revisor.quitadas) == (salida, citados, quitadas)


def test_etiqueta():
    assert separar_etiqueta("RESP") is None
    assert separar_etiqueta("RESPUESTA\n") is None
    assert separar_etiqueta("RESPUESTA\nEl plazo") == (Etiqueta.RESPUESTA, "El plazo")
    assert separar_etiqueta("**FALTA DATO**\n¿Es vivienda?") == (Etiqueta.FALTA_DATO, "¿Es vivienda?")
    assert separar_etiqueta("NO_CUBIERTA", completo=True) == (Etiqueta.NO_CUBIERTA, "")
    assert separar_etiqueta("El plazo de la locación es el que acuerden las partes.")[0] is None


def test_despues_de_repreguntar_no_se_puede_volver_a_preguntar():
    assert Etiqueta.FALTA_DATO in etiquetas_posibles(False)
    assert Etiqueta.FALTA_DATO not in etiquetas_posibles(True)


def test_suma_terminos_legales_sin_tocar_lo_que_escribio_la_persona():
    assert con_terminos_legales("¿El dueño y el inquilino?") == "¿El dueño y el inquilino? (locatario, locador)"
    assert con_terminos_legales("vicios ocultos") == "vicios ocultos"


def test_intercalar_une_dos_busquedas_sin_repetir():
    a, b, c, d = (articulo(n) for n in "1234")
    assert intercalar([[a, b], [c, a, d]]) == [a, c, b, d]
    assert intercalar([[], [a]]) == [a]
