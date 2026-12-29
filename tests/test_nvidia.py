import asyncio

from dobles import articulo

from janus.consultas_legales.adaptadores.nvidia import RedactorConModelo
from janus.consultas_legales.dominio import Etiqueta


class ModeloEspia:
    async def astream(self, mensajes):
        self.mensajes = mensajes
        return
        yield


def test_la_conversacion_va_dentro_de_la_consulta_y_no_como_mensajes():
    modelo = ModeloEspia()

    async def pedir():
        historial = [("persona", "¿Puede?"), ("janus", "Sí [art. 1].")]
        async for _ in RedactorConModelo(modelo).redactar(historial, "¿Y si no?", [articulo("1")], list(Etiqueta)):
            pass

    asyncio.run(pedir())
    assert [m.type for m in modelo.mensajes] == ["system", "human"]
    assert modelo.mensajes[1].content.endswith("Persona: ¿Puede?\nJanus: Sí [art. 1].)")
