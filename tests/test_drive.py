"""Lectura de archivos de Drive, con una sesión falsa."""

from io import BytesIO

import pytest
from docx import Document

from janus.fuentes.drive import ArchivoIlegible, Drive
from janus.principal.politicas.adaptadores.drive import PoliticasEnDrive

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def docx() -> bytes:
    documento, salida = Document(), BytesIO()
    documento.add_paragraph("Honorarios")
    tabla = documento.add_table(rows=1, cols=2)
    tabla.cell(0, 0).text, tabla.cell(0, 1).text = "Venta", "3%"
    documento.add_paragraph("Sin excepciones.")
    documento.save(salida)
    return salida.getvalue()


def pdf(texto: str) -> bytes:
    dibujo = f"BT /F1 12 Tf 50 700 Td ({texto}) Tj ET".encode("latin-1")
    objetos = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(dibujo), dibujo),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
    ]
    salida, inicios = b"%PDF-1.4\n", []
    for n, objeto in enumerate(objetos, 1):
        inicios.append(len(salida))
        salida += b"%d 0 obj%s\nendobj\n" % (n, objeto)
    tabla = b"".join(b"%010d 00000 n \n" % i for i in inicios)
    return salida + b"xref\n0 6\n0000000000 65535 f \n%strailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (
        tabla,
        len(salida),
    )


class Respuesta:
    def __init__(self, datos):
        self.datos = self.content = datos

    def json(self):
        return self.datos

    def raise_for_status(self):
        pass


class SesionFalsa:
    """Entrega un archivo por página."""

    def __init__(self, *archivos):
        self.archivos = archivos  # (nombre, tipo, contenido)

    def get(self, url, params, timeout):
        if params.get("alt") == "media":
            return Respuesta(self.archivos[int(url.rsplit("/", 1)[1])][2])
        n = int(params.get("pageToken", 0))
        nombre, tipo, _ = self.archivos[n]
        archivo = {
            "id": str(n),
            "name": nombre,
            "mimeType": tipo,
            "modifiedTime": "2026-12-27T03:46:27.303Z",
            "webViewLink": f"https://drive.test/{n}",
        }
        siguiente = {"nextPageToken": str(n + 1)} if n + 1 < len(self.archivos) else {}
        return Respuesta({"files": [archivo]} | siguiente)


def leer(*archivos):
    return PoliticasEnDrive(Drive(SesionFalsa(*archivos))).leer()


def test_lee_todas_las_paginas_y_los_tres_formatos():
    documentos = leer(
        ("a.txt", "text/plain", "Señores:\r\nno más gastos.".encode()),
        ("viejo.txt", "text/plain", "Atención".encode("cp1252")),
        ("b.docx", DOCX, docx()),
        ("c.pdf", "application/pdf", pdf("La garantía debe ser suficiente")),
    )
    assert [d.texto for d in documentos] == [
        "Señores:\r\nno más gastos.",
        "Atención",
        "Honorarios\nVenta | 3%\nSin excepciones.",
        "La garantía debe ser suficiente",
    ]
    assert (documentos[2].id, documentos[2].titulo, documentos[2].enlace) == ("2", "b.docx", "https://drive.test/2")
    assert documentos[0].modificado.isoformat() == "2026-12-27T03:46:27.303000+00:00"


@pytest.mark.parametrize(
    ("tipo", "contenido", "motivo"),
    [
        ("image/png", b"", "No sé leer"),
        ("application/pdf", pdf(""), "escaneo"),
        (DOCX, b"roto", "dañado"),
    ],
)
def test_si_no_puede_leer_un_archivo_lo_nombra(tipo, contenido, motivo):
    with pytest.raises(ArchivoIlegible, match=motivo) as error:
        leer(("politica", tipo, contenido))
    assert "politica" in str(error.value)
