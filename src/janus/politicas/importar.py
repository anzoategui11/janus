"""Trae las políticas de Drive y propone reglas para las que cambiaron. Se corre a mano: janus-importar-politicas"""

import asyncio
import logging

from janus.fuentes.drive import ArchivoIlegible

from . import arranque
from .servicio.casos_de_uso import FuenteVacia, importar, interpretar


async def _importar() -> None:
    origen, destino = arranque.fuente(), arranque.documentos()
    async with destino.abierto(), arranque.bus(con_interprete=True) as bus:
        cambios = await importar(origen, destino)
        for cambio in cambios:
            print(f"{cambio.tipo}: {cambio.documento.titulo}")
        print(f"{len(cambios)} cambios. Documentos vigentes: {len(await destino.vigentes())}.")
        print("Leyendo lo que cambió. Puede tardar unos minutos.")
        sin_leer = await interpretar(destino, bus)
        async with bus.unidad() as unidad:
            por_decidir = [p for p in await unidad.politicas.todas() if p.propuesta]
    for politica in por_decidir:
        print(f"Para aprobar: {politica.titulo} ({len(politica.propuesta.reglas)} reglas)")
    if sin_leer:
        raise SystemExit(f"No se pudieron leer: {', '.join(sin_leer)}. Se reintenta en la próxima importación.")


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    arranque.configurar()
    try:
        asyncio.run(_importar())
    except (ArchivoIlegible, FuenteVacia) as error:
        raise SystemExit(str(error)) from None
