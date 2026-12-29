"""Modelos de NVIDIA: leen una política y proponen reglas. Solo reciben el texto del documento."""

import json
import re

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ..dominio import DocumentoDePolitica
from ..politica import NoAutomatizable
from ..reglas import Regla, ReglaInvalida

_INSTRUCCIONES = """\
Leés políticas internas de InmoPlus, una inmobiliaria argentina, y separás lo que un programa puede comprobar solo de \
lo que no. El programa mira cada oferta que Ventas le envía a un cliente (una cotización de honorarios) y avisa si \
rompe una política.

Lo único que el programa sabe de una oferta es esto:
- "honorarios": lo que cobra InmoPlus. Se compara con "distinto_de", "mayor_que" o "menor_que". El valor es un \
importe: {"porcentaje": 2, "de": "precio"}, {"porcentaje": 100, "de": "alquiler", "meses": 2} o {"pesos": 50000}. \
"alquiler" es el de un mes. "precio" es solo para compraventas y "alquiler" solo para alquileres. \
Siempre lleva en "para" las operaciones a las que se aplica.
- "meses_de_validez": meses enteros entre el envío de la oferta y su vencimiento. Se compara con "mayor_que" o \
"menor_que" y un número entero.
- "asesor_de_licencia": si quien figura en la oferta estaba de licencia o de vacaciones el día del envío. \
Enviar una oferta es trabajar: quien figura en ella figura trabajando ese día. \
Se compara con "es" y true o false.
- "asesor_del_equipo": si quien figura en la oferta es del equipo de Ventas que corresponde a esa operación \
(compraventa o alquiler, residencial o comercial). Se compara con "es" y true o false.

Operaciones: "compraventa_residencial", "compraventa_comercial", "alquiler_residencial", "alquiler_comercial", \
"tasacion".

Una regla dice cuándo avisar, o sea, cuándo la oferta está MAL. Se propone solo si se cumplen las tres condiciones:
1. La frase tiene un único significado posible, aunque esté escrita de manera informal.
2. Se comprueba con los datos de la lista, sin suponer ninguno ni cambiar lo que la frase pide.
3. El número o la condición están en el documento. Nunca los inventes ni los deduzcas de la costumbre.
No hace falta que la frase tenga un número ni que nombre las ofertas: alcanza con que un dato de la lista muestre que \
no se cumplió. Tampoco importa el tono: "no debería" o "les pido que no" de quien dirige también es una regla.
Ante la duda, no es una regla. Una lista sin reglas es una respuesta correcta y frecuente.

Lo demás que el documento pide o prohíbe va en "no_automatizables", con el motivo en pocas palabras: qué parte es \
ambigua, qué dato falta o que no trata de ofertas. Los saludos, las opiniones y las explicaciones no van.

Cada "cita" es un fragmento copiado letra por letra del documento, completo como para entenderlo solo. En una tabla, \
es el renglón entero. No repitas la misma regla con otras palabras.

Respondé solo con un JSON con esta forma. Los valores son de ejemplo:
{"automatizables": [{"cita": "...", "para": ["alquiler_comercial"], "alertar_si": {"dato": "honorarios", "distinto_de": \
{"porcentaje": 100, "de": "alquiler", "meses": 2}}}],
 "no_automatizables": [{"cita": "...", "motivo": "..."}]}"""


# En cifras o en palabras. "Un" y "una" solos no cuentan: casi siempre son artículos.
_NUMERO = re.compile(
    r"\d|\b(medio|mitad|doble|triple|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince"
    r"|dieci\w+|veint\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|mil"
    r"|una?\s+(solo\s+|sola\s+)?(mes|año|semana|día|por ciento))\b",
    re.IGNORECASE,
)


class RespuestaIlegible(Exception):
    pass


class InterpreteConModelo:
    def __init__(self, modelo: BaseChatModel):
        self._modelo = modelo

    async def leer(self, documento: DocumentoDePolitica) -> tuple[list[Regla], list[NoAutomatizable]]:
        mensajes = [SystemMessage(_INSTRUCCIONES), HumanMessage(f"Documento: {documento.titulo}\n\n{documento.texto}")]
        try:
            return interpretar((await self._modelo.ainvoke(mensajes)).text, documento.texto)
        except RespuestaIlegible:  # a veces se equivoca en una llave: el segundo intento suele salir bien
            return interpretar((await self._modelo.ainvoke(mensajes)).text, documento.texto)


def interpretar(respuesta: str, texto: str) -> tuple[list[Regla], list[NoAutomatizable]]:
    """Revisa lo que propuso el modelo. Una regla mal armada o con una cita que no está en el documento no pasa."""
    try:
        datos = json.loads(respuesta[respuesta.index("{") : respuesta.rindex("}") + 1])
        propuestas, otras = list(datos["automatizables"]), list(datos["no_automatizables"])
        no_automatizables = [NoAutomatizable(str(n["cita"]), str(n["motivo"])) for n in otras]
    except (ValueError, KeyError, TypeError) as error:
        raise RespuestaIlegible("El modelo no respondió con el JSON pedido.") from error
    plano, reglas = _plano(texto), []
    for propuesta in propuestas:
        try:
            regla = Regla.desde_dict(propuesta)
        except ReglaInvalida as error:
            cita = propuesta.get("cita") if isinstance(propuesta, dict) else None
            no_automatizables.append(NoAutomatizable(str(cita or propuesta), f"El modelo armó mal la regla. {error}"))
            continue
        if not _plano(regla.cita) or _plano(regla.cita) not in plano:
            no_automatizables.append(NoAutomatizable(regla.cita, "El modelo citó algo que no está en el documento."))
        elif not isinstance(regla.valor, bool) and not _NUMERO.search(regla.cita):
            no_automatizables.append(NoAutomatizable(regla.cita, "La cita no dice ningún número y el modelo puso uno."))
        elif regla not in reglas:
            reglas.append(regla)
    return reglas, no_automatizables


def _plano(texto: str) -> str:
    return re.sub(r"\W+", " ", texto).strip().casefold()
