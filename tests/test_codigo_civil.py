from janus.consultas_legales.adaptadores.codigo_civil import interpretar

PAGINA = """<div>ARTICULO 1°.- Apruébase el Código.<br><br><div>ANEXO I<br><br> TITULO PRELIMINAR<br><br>
<a id="2">CAPITULO 1<br><br> Derecho</a></div> <br> ARTICULO 1°.- Fuentes. Los casos se rigen por la ley.<br><br>
<div>LIBRO TERCERO<br><br> DERECHOS PERSONALES<br><br> TITULO IV<br><br> Contratos en particular<br><br> CAPITULO 4
<br><br> Locación</div><br> ARTICULO 1198.- Plazo. Según el artículo 1197:<br><br> a) vivienda, dos años.<br><br>
<i>(Artículo sustituido por art. 256 del</i> <a href="/x"><i>Decreto N° 70/2023</i></a> <i>B.O. 21/12/2023)</i>
 ARTICULO 1199.- Moneda. Curso legal.<br> ARTICULO 1204.- <i>(Artículo derogado por art. 259 del Decreto N° 70/2023
 B.O. 21/12/2023)</i> ARTICULO 1205,- Destino. Es el pactado.<br> ARTICULO 700 bis: Privación. Queda privado.<br>
<div>&gt;CAPITULO 5<br><br> Leasing</div><br> ARTICULO 1227.- Concepto. Es un contrato.<br>
<div>ANEXO II<br><br> 1.- MODIFICACIONES</div> ARTICULO 17.- Otra ley. No entra.</div>"""


def test_un_articulo_por_entrada_con_su_lugar_en_el_codigo():
    articulos = {a.numero: a for a in interpretar(PAGINA)}
    assert list(articulos) == ["1", "1198", "1199", "1205", "700 bis", "1227"]  # Sin derogados ni otras leyes.

    plazo = articulos["1198"]
    assert plazo.titulo == "Plazo"
    assert plazo.texto.endswith("a) vivienda, dos años.")
    assert (plazo.libro, plazo.capitulo, plazo.ultima_modificacion) == ("3", "Locación", "2023-12-21")
    assert plazo.ubicacion[1] == "Titulo IV: Contratos en particular"
    assert articulos["1"].libro == "0"
    assert articulos["1227"].capitulo == "Leasing"
