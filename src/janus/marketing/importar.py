"""Hace la copia en el momento, sin esperar a la del día: janus-copiar-marketing"""

import asyncio
from datetime import UTC, datetime

from dotenv import load_dotenv

from janus.fuentes.odoo import ErrorDeOdoo

from .arranque import FaltaClave, marketing
from .servicio import FuenteVacia


async def _copiar() -> None:
    datos = await (await marketing()).copiar(datetime.now(UTC))
    print("\n".join([f"{len(datos.consultas)} consultas y {len(datos.pauta)} meses de pauta copiados.", *datos.avisos]))


def main() -> None:
    load_dotenv()
    try:
        asyncio.run(_copiar())
    except (ErrorDeOdoo, FuenteVacia, FaltaClave) as error:
        raise SystemExit(str(error)) from None
