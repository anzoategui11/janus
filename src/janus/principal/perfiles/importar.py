"""Trae de Odoo los comentarios sobre clientes. Se corre a mano: janus-importar-interacciones"""

import asyncio

from janus.fuentes.odoo import ErrorDeOdoo

from .arranque import configurar, fuente, interacciones
from .servicio import FuenteVacia, importar


async def _importar() -> None:
    origen, destino = fuente(), interacciones()
    async with destino.abierto():
        antes, ahora = await importar(origen, destino)
    print(f"{ahora} interacciones guardadas. Antes había {antes}.")


def main() -> None:
    configurar()
    try:
        asyncio.run(_importar())
    except (ErrorDeOdoo, FuenteVacia) as error:
        raise SystemExit(str(error)) from None
