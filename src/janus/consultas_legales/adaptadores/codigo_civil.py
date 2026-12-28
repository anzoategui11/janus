"""Lee el Código Civil y Comercial actualizado de argentina.gob.ar."""

import re

import httpx
from bs4 import BeautifulSoup

from ..dominio import Articulo

URL = "https://www.argentina.gob.ar/normativa/nacional/ley-26994-235975/actualizacion"
ARTICULOS_MINIMOS = 2600  # Son 2671. Menos que esto indica que la página cambió.

_NIVELES = ("LIBRO", "TITULO", "CAPITULO", "SECCION", "PARAGRAFO")
_LIBROS = {"PRIMERO": "1", "SEGUNDO": "2", "TERCERO": "3", "CUARTO": "4", "QUINTO": "5", "SEXTO": "6"}
_ENCABEZADO = re.compile(
    r"(LIBRO|T[IÍ]TULO|CAP[IÍ]TULO|SECCI[OÓ]N|PAR[AÁ]GRAFO)\s+([\wªº°]+)\s*[.\-–]*\s*(.*)", re.I
)
_ARTICULO = re.compile(
    r"ART[IÍ]CULO\s+(\d+)\s*[°º]?\s*(bis|ter|quater)?\s*[°º]?\s*[.,]?\s*[-–—]\s*[.]?\s*|"
    r"ART[IÍ]CULO\s+(\d+)\s*[°º]?\s*(bis|ter|quater)?\s*[.:]\s*"
)
_NOTA = re.compile(r"\((?:Art[ií]culo|Inciso|P[aá]rrafo|[^()]{0,60})[^()]*?(?:B\.\s?O\.)[^()]*\)", re.I)
_FECHA = re.compile(r"B\.\s?O\.\s*(\d{1,2})/(\d{1,2})/(\d{4})")


def _sin_acentos(palabra: str) -> str:
    return palabra.upper().translate(str.maketrans("ÁÉÍÓÚ", "AEIOU"))


def interpretar(html: str, url: str = URL) -> list[Articulo]:
    sopa = BeautifulSoup(html, "html.parser")
    for salto in sopa.find_all("br"):
        salto.replace_with("\n")
    for bloque in sopa.find_all("div"):
        bloque.insert_before("\n")
        bloque.insert_after("\n")
    texto = re.sub(r"[ \t\r\xa0]+", " ", sopa.get_text())
    inicio, fin = re.search(r"\n\s*ANEXO I\s*\n", texto), re.search(r"\n\s*ANEXO II\s*\n", texto)
    if not inicio or not fin:
        raise ValueError("No encontré los anexos del Código: puede haber cambiado la página.")
    texto = texto[inicio.end() : fin.start()]
    # Algunos artículos y encabezados siguen en la misma línea que la nota anterior.
    texto = re.sub(r"(?<=\))\s*(?=ARTICULO \d|Par[aá]grafo \d|SECCION \d|CAPITULO \d|TITULO [IVX])", "\n", texto)
    lineas = [limpia for linea in texto.split("\n") if (limpia := linea.strip(" >"))]

    niveles: dict[str, tuple[str, str]] = {}  # nivel -> (número, nombre)
    crudos: list[tuple[str, dict, list[str]]] = []
    esperando_nombre: str | None = None
    for linea in lineas:
        if m := _ARTICULO.match(linea):
            numero = " ".join(p for p in (m[1] or m[3], m[2] or m[4]) if p).lower()
            crudos.append((numero, dict(niveles), [linea[m.end() :]]))
            esperando_nombre = None
        elif (m := _ENCABEZADO.fullmatch(linea)) and len(linea) < 160 and _es_encabezado(m):
            nivel = _sin_acentos(m[1])
            for inferior in _NIVELES[_NIVELES.index(nivel) :]:
                niveles.pop(inferior, None)
            niveles[nivel] = (m[2], m[3])
            esperando_nombre = None if m[3] else nivel
        elif esperando_nombre:
            niveles[esperando_nombre] = (niveles[esperando_nombre][0], linea)
            esperando_nombre = None
        elif crudos:
            crudos[-1][2].append(linea)

    articulos = [_armar(numero, donde, partes, url) for numero, donde, partes in crudos]
    return [a for a in articulos if a]


def _es_encabezado(m: re.Match) -> bool:
    numero = _sin_acentos(m[2]).strip("ªº°")
    return numero.isdigit() or numero in _LIBROS or numero == "PRELIMINAR" or bool(re.fullmatch("[IVXL]+", numero))


def _armar(numero: str, niveles: dict, partes: list[str], url: str) -> Articulo | None:
    completo = "\n".join(partes).strip()
    fechas = [f"{a}-{int(m):02}-{int(d):02}" for d, m, a in _FECHA.findall(completo)]
    texto = _NOTA.sub("", completo).strip()
    if not texto:
        return None  # Derogado: solo queda la nota.
    m = re.match(r"([^.:]{1,150})[.:]\s*\S", texto)
    titulo = m[1] if m else ""
    libro = niveles.get("LIBRO", ("", ""))[0]
    return Articulo(
        norma="Código Civil y Comercial",
        numero=numero,
        titulo=titulo.strip(),
        texto=texto,
        libro=_LIBROS.get(_sin_acentos(libro), "0"),
        ubicacion=tuple(f"{n.capitalize()} {niveles[n][0]}: {niveles[n][1]}" for n in _NIVELES if n in niveles),
        capitulo=niveles.get("CAPITULO", ("", ""))[1],
        ultima_modificacion=max(fechas, default=""),
        url=f"{url}#:~:text=ARTICULO%20{numero.replace(' ', '%20')}",
    )


class CodigoCivilYComercial:
    norma = "Código Civil y Comercial"

    def leer(self) -> list[Articulo]:
        respuesta = httpx.get(URL, timeout=60, follow_redirects=True)
        respuesta.raise_for_status()
        articulos = interpretar(respuesta.text)
        if len(articulos) < ARTICULOS_MINIMOS:
            raise ValueError(f"Solo leí {len(articulos)} artículos: puede haber cambiado la página.")
        return articulos
