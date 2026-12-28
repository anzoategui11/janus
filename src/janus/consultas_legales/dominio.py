"""Reglas de las consultas legales. No depende de LangChain, Qdrant ni NVIDIA."""

import re
import unicodedata
from dataclasses import dataclass, field
from enum import StrEnum


def clave(texto: str) -> str:
    """Minúsculas y sin acentos, para comparar lo que escribe una persona."""
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(plano.lower().split()).strip(" .")


# Palabras de todos los días que el Código nombra de otra forma.
_TERMINOS_LEGALES = {
    r"alquil|rent": "locación",
    r"inquilin": "locatario",
    r"duen|propietari": "locador",
    r"(irme|irse|me voy|se va)\b": "resolución anticipada",
    r"deposito": "depósito en garantía",
    r"expensas": "cargas y contribuciones",
    r"garante": "fiador fianza",
    r"desaloj|echar": "desalojo",
}


def con_terminos_legales(consulta: str) -> str:
    """Suma los términos del Código a lo que escribió la persona, solo para buscar. No filtra nada."""
    plano = clave(consulta)
    terminos = [legal for comun, legal in _TERMINOS_LEGALES.items() if re.search(rf"\b({comun})", plano)]
    return f"{consulta} ({', '.join(terminos)})" if terminos else consulta


@dataclass(frozen=True)
class Articulo:
    norma: str
    numero: str  # "1198" o "1204 bis"
    titulo: str
    texto: str
    libro: str = ""  # "3"; el Título Preliminar es "0"
    ubicacion: tuple[str, ...] = ()  # de Libro a Parágrafo
    capitulo: str = ""
    ultima_modificacion: str = ""
    url: str = ""


@dataclass(frozen=True)
class Filtro:
    """Lo elige siempre la persona. Janus nunca filtra por su cuenta."""

    articulo: str = ""
    capitulo: str = ""
    libro: str = ""

    def __bool__(self) -> bool:
        return bool(self.articulo or self.capitulo or self.libro)

    def __str__(self) -> str:
        partes = (("artículo", self.articulo), ("capítulo", self.capitulo), ("libro", self.libro))
        return ", ".join(f"{nombre} {valor}" for nombre, valor in partes if valor)


class Etiqueta(StrEnum):
    RESPUESTA = "RESPUESTA"
    FALTA_DATO = "FALTA_DATO"
    LEY_ABIERTA = "LEY_ABIERTA"
    NO_CUBIERTA = "NO_CUBIERTA"


def etiquetas_posibles(ya_repregunto: bool) -> tuple[Etiqueta, ...]:
    """Después de una repregunta no se puede volver a preguntar."""
    return tuple(e for e in Etiqueta if not (ya_repregunto and e is Etiqueta.FALTA_DATO))


_ETIQUETA = re.compile(r"\W*(RESPUESTA|FALTA[_ ]DATO|LEY[_ ]ABIERTA|NO[_ ]CUBIERTA)\b[\s*#:.\]\-]*")
_LARGO_MAXIMO_ETIQUETA = 40


def separar_etiqueta(inicio: str, completo: bool = False) -> tuple[Etiqueta | None, str] | None:
    """Separa la etiqueta del texto que sigue. Devuelve None mientras falte texto para decidir."""
    m = _ETIQUETA.match(inicio)
    if m and (completo or m.end() < len(inicio)):
        return Etiqueta(m[1].replace(" ", "_")), inicio[m.end() :]
    if completo or len(inicio) > _LARGO_MAXIMO_ETIQUETA:
        return None, inicio
    return None


_CITA = re.compile(r"\d+(?:\s+(?:bis|ter|quater))?", re.I)
_LARGO_MAXIMO_CITA = 80


@dataclass
class RevisorDeCitas:
    """Deja pasar el texto a medida que llega y retiene cada [cita] hasta comprobarla."""

    permitidos: set[str]
    citados: list[str] = field(default_factory=list)
    quitadas: list[str] = field(default_factory=list)
    _retenido: str = ""

    def recibir(self, texto: str) -> str:
        salida = ""
        for letra in texto:
            if letra == "[":
                salida += self._retenido
                self._retenido = letra
            elif not self._retenido:
                salida += letra
            else:
                self._retenido += letra
                if letra == "]":
                    salida += self._revisar(self._retenido)
                    self._retenido = ""
                elif len(self._retenido) > _LARGO_MAXIMO_CITA:
                    salida += self._retenido
                    self._retenido = ""
        return salida

    def terminar(self) -> str:
        resto, self._retenido = self._retenido, ""
        return resto

    def _revisar(self, cita: str) -> str:
        if not re.search(r"\bart", cita, re.I):
            return cita
        numeros = [" ".join(n.lower().split()) for n in _CITA.findall(cita)]
        validos = [n for n in numeros if n in self.permitidos]
        self.quitadas += [n for n in numeros if n not in self.permitidos]
        self.citados += [n for n in validos if n not in self.citados]
        return "".join(f"[art. {n}]" for n in validos)
