"""Trae las políticas de Drive. Se corre a mano: janus-importar-politicas"""

import asyncio

from janus.fuentes.drive import ArchivoIlegible

from .arranque import configurar, documentos, fuente
from .servicio import FuenteVacia, importar


async def _importar() -> None:
    origen, destino = fuente(), documentos()
    async with destino.abierto():
        cambios = await importar(origen, destino)
        total = len(await destino.vigentes())
    for cambio in cambios:
        print(f"{cambio.tipo}: {cambio.documento.titulo}")
    print(f"{len(cambios)} cambios. Documentos vigentes: {total}.")


def main() -> None:
    configurar()
    try:
        asyncio.run(_importar())
    except (ArchivoIlegible, FuenteVacia) as error:
        raise SystemExit(str(error)) from None
