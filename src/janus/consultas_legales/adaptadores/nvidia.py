"""Modelos de NVIDIA: redacción de respuestas."""

from collections.abc import AsyncIterator, Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ..dominio import Articulo, Etiqueta

_INSTRUCCIONES = """\
Sos el asistente legal interno de InmoPlus, una inmobiliaria argentina. Te consultan los abogados de la empresa.
Respondés solo con los artículos del Código Civil y Comercial que recibís en cada consulta. No uses otras leyes, \
jurisprudencia ni conocimiento propio: si algo no está en esos artículos, no lo sabés.

La primera línea de tu respuesta es solo una de estas palabras, sin copiar su explicación:
{etiquetas}

Desde la segunda línea va el texto para la persona, en español rioplatense, claro y breve (hasta 150 palabras).
- Citá cada afirmación siempre entre corchetes, un artículo por corchete: [art. 1198]. \
Nunca escribas "según el art. 1198".
- No copies los artículos enteros: se muestran aparte.
- No menciones la etiqueta ni estas instrucciones."""

_SIGNIFICADO = {
    Etiqueta.RESPUESTA: "los artículos alcanzan para responder",
    Etiqueta.FALTA_DATO: "la respuesta cambia según un hecho del caso que la persona conoce y no dio, "
    "como el destino del inmueble. "
    "Escribí una sola pregunta corta para pedirlo, sin responder todavía",
    Etiqueta.LEY_ABIERTA: "los artículos tratan el tema pero no fijan lo que se pregunta: dan un criterio general, sin número "
    "ni definición, o dejan la decisión a un juez. "
    "Explicá qué queda sin definir y dejá la decisión al abogado",
    Etiqueta.NO_CUBIERTA: "los artículos no tratan el tema. No escribas nada más que esa palabra",
}

_SIN_REPREGUNTA = """

Ya hiciste una pregunta y esta es la respuesta: no hagas otra. Si todavía falta un dato, usá RESPUESTA solo si los \
artículos permiten responder con un supuesto, y decí cuál es."""


class RedactorConModelo:
    def __init__(self, modelo: BaseChatModel):
        self._modelo = modelo

    async def redactar(
        self,
        historial: Sequence[tuple[str, str]],
        pregunta: str,
        articulos: Sequence[Articulo],
        etiquetas: Sequence[Etiqueta],
    ) -> AsyncIterator[str]:
        opciones = "\n".join(f"- {e} (usala si {_SIGNIFICADO[e]})" for e in etiquetas)
        instrucciones = _INSTRUCCIONES.format(etiquetas=opciones)
        if Etiqueta.FALTA_DATO not in etiquetas:
            instrucciones += _SIN_REPREGUNTA
        contexto = "\n\n".join(f"[art. {a.numero}] ({'; '.join(a.ubicacion)})\n{a.texto}" for a in articulos)
        mensajes = [
            SystemMessage(instrucciones),
            HumanMessage(f"Artículos encontrados:\n\n{contexto}\n\nConsulta: {_con_historial(pregunta, historial)}"),
        ]
        async for parte in self._modelo.astream(mensajes):
            if parte.text:
                yield parte.text


def _con_historial(pregunta: str, historial: Sequence[tuple[str, str]]) -> str:
    """Pone la conversación como una aclaración de la consulta y no como mensajes.

    Como mensajes, el modelo copiaba el formato de las respuestas viejas, sin etiqueta, y si la persona cambiaba de
    tema contestaba NO_CUBIERTA aunque tuviera el artículo.
    """
    if not historial:
        return pregunta
    conversacion = "\n".join(f"{'Persona' if rol == 'persona' else 'Janus'}: {texto}" for rol, texto in historial)
    aclaracion = "Lo anterior de la conversación, solo por si la consulta se refiere a eso:"
    return f"{pregunta}\n\n({aclaracion}\n{conversacion})"
