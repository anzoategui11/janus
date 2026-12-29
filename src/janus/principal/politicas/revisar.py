"""Compara las ofertas con las reglas aprobadas: cada hora desde la API, o a mano con janus-revisar-ofertas"""

import asyncio
import logging
from datetime import UTC, datetime

from janus.fuentes.odoo import ErrorDeOdoo

from . import arranque
from .bus import Bus
from .calendario import proxima_revision
from .puertos import Ventas
from .servicio import revisar_ofertas

log = logging.getLogger(__name__)


async def revisar_cada_hora(ventas: Ventas, bus: Bus) -> None:
    while True:
        proxima = proxima_revision(datetime.now(UTC))
        # De a un minuto: si la computadora se suspende, una espera larga se atrasa.
        while (falta := (proxima - datetime.now(UTC)).total_seconds()) > 0:
            await asyncio.sleep(min(falta, 60))
        try:
            log.info("Ofertas revisadas: %s", await revisar_ofertas(ventas, bus, datetime.now(UTC)))
        except Exception:
            log.exception("Falló la revisión de las %s", proxima)


async def _revisar() -> None:
    async with arranque.bus() as bus:
        print(f"Ofertas revisadas: {await revisar_ofertas(arranque.ventas(), bus, datetime.now(UTC))}")


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    arranque.configurar()
    try:
        asyncio.run(_revisar())
    except ErrorDeOdoo as error:
        raise SystemExit(str(error)) from None
