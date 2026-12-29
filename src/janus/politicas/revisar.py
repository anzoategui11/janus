"""Compara las ofertas con las reglas aprobadas: cada hora desde la API, o a mano con janus-revisar-ofertas"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from janus.fuentes.odoo import ErrorDeOdoo

from . import arranque
from .dominio.calendario import proxima_revision
from .puertos import Ventas
from .servicio.bus import Bus
from .servicio.casos_de_uso import revisar_ofertas

log = logging.getLogger(__name__)

DEMORA_MAXIMA = timedelta(minutes=5)


async def esperar_revision(reloj=lambda: datetime.now(UTC), dormir=asyncio.sleep) -> datetime:
    while True:
        proxima = proxima_revision(reloj())
        # De a un minuto: si la computadora se suspende, una espera larga se atrasa.
        while (falta := (proxima - reloj()).total_seconds()) > 0:
            await dormir(min(falta, 60))
        if reloj() - proxima < DEMORA_MAXIMA:
            return proxima
        # Volvió de una suspensión: puede ser de noche o fin de semana, así que espera a la hora siguiente.


async def revisar_cada_hora(ventas: Ventas, bus: Bus) -> None:
    while True:
        proxima = await esperar_revision()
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
