"""El PDF del mes."""

import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..dominio import Cuenta, Reporte, nombre_del_mes
from ..presentacion import entero, pesos, porcentaje

_TINTA, _SUAVE, _LINEA, _PANEL = HexColor("#17203a"), HexColor("#4d5874"), HexColor("#d5dbe8"), HexColor("#f3f5fa")
_SERIES = (("Convertidas", HexColor("#2350b8")), ("Abiertas", HexColor("#0f9a97")), ("Perdidas", HexColor("#c3cad9")))
_ANCHO = A4[0] - 36 * mm - 12  # los márgenes y el espacio que deja reportlab
_TEXTO = ParagraphStyle("texto", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=_TINTA)
_NOTA = ParagraphStyle("nota", _TEXTO, fontSize=8.5, leading=12, textColor=_SUAVE)
_CELDA = ParagraphStyle("celda", _TEXTO, fontSize=8.5, leading=11)
_NUMERO = ParagraphStyle("numero", _CELDA, alignment=2)
_CABEZA = ParagraphStyle("cabeza", _NUMERO, textColor=_SUAVE, fontSize=8, leading=10)
_CABEZA_1 = ParagraphStyle("cabeza1", _CABEZA, alignment=0)
_TITULO = ParagraphStyle("titulo", _TEXTO, fontName="Helvetica-Bold", fontSize=20, leading=24)
_SECCION = ParagraphStyle("seccion", _TEXTO, fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceBefore=13, spaceAfter=5)
_CIFRA = ParagraphStyle("cifra", _TEXTO, fontName="Helvetica-Bold", fontSize=17, leading=21)


def armar_pdf(r: Reporte, datos_del: datetime, resumen: str = "") -> bytes:
    """`datos_del` ya viene en hora de Argentina."""
    salida, mes = io.BytesIO(), nombre_del_mes(r.mes)
    documento = SimpleDocTemplate(
        salida, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Resultados de marketing, {mes}", author="InmoPlus", lang="es-AR",
    )
    partes = [
        Paragraph(f"Resultados de marketing, {mes}", _TITULO),
        Paragraph(f"InmoPlus para Wonder. Ventas y alquileres de propiedades. Datos del {datos_del:%d/%m/%Y a las %H:%M}.", _NOTA),
    ]
    if resumen.strip():
        partes += [Spacer(1, 9), Paragraph(escape(" ".join(resumen.split())), _TEXTO)]
    partes += [Spacer(1, 11), _cifras(r)]
    partes.append(_seccion("Campañas, cada una desde que empezó", _campañas(r)))
    partes.append(_seccion("Orígenes", _origenes(r)))
    partes.append(_seccion(f"Consultas por mes de llegada, últimos {len(r.tendencia)} meses", _grafico(r), Spacer(1, 8), _tendencia(r)))
    partes.append(_seccion("Cómo leer el reporte", *(Paragraph(n, _NOTA) for n in _notas(r))))
    documento.build(partes, onFirstPage=_pie, onLaterPages=_pie)
    return salida.getvalue()


def _seccion(titulo: str, *partes) -> KeepTogether:
    return KeepTogether([Paragraph(titulo, _SECCION), *partes])


def _cifras(r: Reporte) -> Table:
    c = r.del_mes
    tarjetas = [
        ("Consultas", entero(c.consultas), f"{entero(c.abiertas)} siguen abiertas"),
        ("Tasa de cotización", porcentaje(c.tasa_de_cotizacion), f"{entero(c.cotizadas)} con cotización"),
        ("Tasa de conversión", porcentaje(c.tasa_de_conversion), f"{entero(c.convertidas)} conversiones"),
        ("Atribuibles", porcentaje(c.tasa_atribuible), f"{entero(c.atribuibles)} de {entero(c.convertidas)} con campaña"),
        ("Cerradas en el mes", entero(r.cerradas_en_el_mes), "de cualquier fecha"),
    ]
    filas = [[Paragraph(t, _NOTA), Paragraph(v, _CIFRA), Paragraph(d, _NOTA)] for t, v, d in tarjetas]
    tabla = Table([filas], colWidths=[_ANCHO / len(filas)] * len(filas))
    tabla.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), _PANEL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return tabla


def _campañas(r: Reporte):
    if not r.campañas:
        return Paragraph("Ninguna consulta del período tiene campaña.", _TEXTO)
    return _tabla(
        ["Campaña", "Consultas", "Con cotiz.", "Convers.", "Tasa de conv.", "Pauta", "Costo por consulta", "Costo por conversión"],
        [
            [c.nombre, *_cuenta(c.cuenta), pesos(c.pauta), pesos(c.costo_por_consulta), pesos(c.costo_por_conversion)]
            for c in r.campañas
        ],
        [0.22, 0.115, 0.08, 0.105, 0.085, 0.135, 0.13, 0.13],
    )


def _origenes(r: Reporte) -> Table:
    return _tabla(
        ["Origen", "Consultas del mes", "Convers. del mes", f"Consultas, {len(r.tendencia)} meses", "Con cotiz.", "Convers.", "Tasa de conv."],
        [[origen, entero(m.consultas), entero(m.convertidas), *_cuenta(v)] for origen, m, v in r.origenes],
        [0.28, 0.12, 0.12, 0.13, 0.11, 0.11, 0.13],
    )


def _tendencia(r: Reporte) -> Table:
    return _tabla(
        ["Mes", "Consultas", "Con cotiz.", "Convers.", "Tasa de conv.", "Abiertas"],
        [[nombre_del_mes(mes).capitalize(), *_cuenta(c), entero(c.abiertas)] for mes, c in r.tendencia],
        [0.3, 0.14, 0.14, 0.14, 0.14, 0.14],
    )


def _cuenta(c: Cuenta) -> list[str]:
    return [entero(c.consultas), entero(c.cotizadas), entero(c.convertidas), porcentaje(c.tasa_de_conversion)]


def _tabla(titulos: list[str], filas: list[list[str]], anchos: list[float]) -> Table:
    celdas = [[Paragraph(t, _CABEZA if i else _CABEZA_1) for i, t in enumerate(titulos)]]
    celdas += [[Paragraph(escape(v), _NUMERO if i else _CELDA) for i, v in enumerate(fila)] for fila in filas]
    tabla = Table(celdas, colWidths=[a * _ANCHO for a in anchos], repeatRows=1)
    tabla.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, _LINEA), ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                               ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                               ("LEFTPADDING", (0, 0), (0, -1), 0)]))
    return tabla


def _grafico(r: Reporte) -> Drawing:
    alto, dibujo = 128, Drawing(_ANCHO, 128)
    x = 24
    for nombre, color in _SERIES:
        dibujo.add(Rect(x, alto - 10, 8, 8, fillColor=color, strokeColor=None))
        dibujo.add(String(x + 12, alto - 9, nombre, fontName="Helvetica", fontSize=8.5, fillColor=_TINTA))
        x += 78
    barras = VerticalBarChart()
    barras.x, barras.y, barras.width, barras.height = 24, 16, _ANCHO - 24, alto - 36
    barras.data = [[c.convertidas for _, c in r.tendencia], [c.abiertas for _, c in r.tendencia], [c.perdidas for _, c in r.tendencia]]
    barras.categoryAxis.style = "stacked"
    barras.categoryAxis.categoryNames = [f"{nombre_del_mes(m)[:3]} {m:%y}" for m, _ in r.tendencia]
    barras.barWidth, barras.groupSpacing = 2, 2
    for i, (_, color) in enumerate(_SERIES):
        barras.bars[i].fillColor, barras.bars[i].strokeColor, barras.bars[i].strokeWidth = color, white, 1
    barras.valueAxis.valueMin = 0
    maximo = max(c.consultas for _, c in r.tendencia)
    paso = _paso(maximo)
    barras.valueAxis.valueStep, barras.valueAxis.valueMax = paso, -(-maximo // paso) * paso
    barras.valueAxis.visibleGrid, barras.valueAxis.gridStrokeColor, barras.valueAxis.gridStrokeWidth = True, _LINEA, 0.5
    barras.valueAxis.visibleAxis = barras.valueAxis.visibleTicks = barras.categoryAxis.visibleTicks = False
    barras.categoryAxis.strokeColor = _LINEA
    for eje in (barras.valueAxis, barras.categoryAxis):
        eje.labels.fontName, eje.labels.fontSize, eje.labels.fillColor = "Helvetica", 7.5, _SUAVE
    dibujo.add(barras)
    return dibujo


def _paso(maximo: int) -> int:
    """Un salto redondo que deje cinco líneas o menos, sin contar el cero."""
    return next(p for p in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 5000, 10**6) if maximo <= 5 * p)


def _notas(r: Reporte) -> list[str]:
    sin_campaña = [c for c in r.consultas if not c.campaña]
    notas = [
        "<b>Conversión:</b> una consulta con la cotización confirmada. Cuenta en el mes en que llegó la consulta, así que los meses "
        "recientes pueden subir mientras haya consultas abiertas.",
        "<b>Atribuible:</b> una conversión cuya consulta tiene campaña. La campaña se lleva todo el crédito. No prueba que la "
        f"consulta haya llegado por ella. En los últimos {len(r.tendencia)} meses, {entero(len(sin_campaña))} de "
        f"{entero(len(r.consultas))} consultas no tienen campaña.",
        "<b>Costos:</b> solo la pauta, en pesos de cada fecha y sin IVA. Por la inflación, no conviene comparar los de años "
        "distintos. En una campaña en curso se suma lo gastado hasta el mes del reporte.",
        "<b>Cantidades chicas:</b> una operación más o menos puede cambiar mucho un porcentaje. Conviene mirar las cantidades.",
    ]
    if {"Portal web", "Portal web 2"} <= {origen for origen, _, _ in r.origenes}:
        notas.append('<b>"Portal web" y "Portal web 2":</b> se muestran separados, como están cargados. InmoPlus no sabe a qué portal '
                     "corresponde cada uno.")
    return notas


def _pie(lienzo, documento) -> None:
    lienzo.setFont("Helvetica", 8)
    lienzo.setFillColor(_SUAVE)
    lienzo.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Página {documento.page}")
