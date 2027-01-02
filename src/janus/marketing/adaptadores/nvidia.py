"""Un modelo de NVIDIA redacta el resumen. Recibe solo totales, nunca consultas."""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

_INSTRUCCIONES = """\
Escribís el resumen de un reporte mensual para Wonder, la consultora que maneja las campañas de marketing de InmoPlus, \
una inmobiliaria argentina. Quien lo lee quiere saber cómo rindieron sus campañas.

Escribí un solo párrafo de tres a cinco oraciones, en español rioplatense, claro y sin adornos. Sin título, sin \
lista y sin negrita. Contá, en este orden:
1. Cuántas consultas llegaron en el mes, cuántas se convirtieron y si eso todavía puede subir o ya es definitivo.
2. Cómo viene la campaña en curso: consultas, conversiones y costo por conversión.
3. Qué origen convierte más y cuál menos en los últimos meses, con su tasa, si los datos lo dicen.

- Usá solo los datos que recibís. Copiá cada número tal como está escrito, con sus puntos, comas y decimales.
- No calcules nada: ni diferencias, ni sumas, ni promedios, ni redondeos.
- Escribí las cantidades siempre en cifras, nunca en palabras, y no digas "la mitad" ni "el doble".
- No expliques causas ni des consejos: los datos dicen qué pasó, no por qué.
- No compares costos de campañas de distintos años: la inflación los hace incomparables."""


class RedactorConModelo:
    def __init__(self, modelo: BaseChatModel):
        self._modelo = modelo

    async def redactar(self, totales: str) -> str:
        return (await self._modelo.ainvoke([SystemMessage(_INSTRUCCIONES), HumanMessage(totales)])).text
