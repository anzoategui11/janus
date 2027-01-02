"""Conecta cada puerto con su adaptador y hace la copia de cada día."""

import asyncio
import logging
import os
from datetime import UTC, datetime, timedelta

from janus.base import url_de_la_base
from janus.fuentes.odoo import ErrorDeOdoo, Odoo

from .adaptadores.odoo import ARGENTINA, MarketingEnOdoo
from .adaptadores.postgres import DatosEnPostgres
from .puertos import Redactor
from .servicio import FuenteVacia, Marketing

log = logging.getLogger(__name__)

_HORA = 6  # de Argentina
_REINTENTO = 15 * 60  # segundos


class FaltaClave(Exception):
    pass


def fuente() -> MarketingEnOdoo:
    # Se mira recién al copiar: sin una clave, el resto de Janus sigue funcionando.
    for variable in ("ODOO_CLAVE", "MARKETING_CLAVE"):
        if not os.environ.get(variable):
            raise FaltaClave(f"Falta {variable} en .env.")
    url = os.environ.get("ODOO_URL", "http://127.0.0.1:8069")
    odoo = Odoo(url, os.environ.get("ODOO_BASE", "inmoplus"), os.environ["ODOO_CLAVE"])
    return MarketingEnOdoo(odoo, os.environ["MARKETING_CLAVE"])


def redactor() -> Redactor | None:
    if not os.environ.get("NVIDIA_API_KEY"):
        return None
    # Se importa acá porque tarda.
    from langchain_nvidia_ai_endpoints import ChatNVIDIA

    from .adaptadores.nvidia import RedactorConModelo

    return RedactorConModelo(
        ChatNVIDIA(
            model=os.environ.get("MODELO_CHAT") or "nvidia/nemotron-3.5-super-vl-120b-a12b",
            temperature=0.2,
            max_tokens=500,
            timeout=25,  # son dos intentos, y la página espera un minuto
            usage_telemetry_enabled=False,
            model_kwargs={"chat_template_kwargs": {"enable_thinking": False}},
        )
    )


async def marketing() -> Marketing:
    repositorio = DatosEnPostgres(url_de_la_base())
    await repositorio.preparar()
    return Marketing(fuente, repositorio, redactor())


def falta_copiar(ultima: datetime | None, ahora: datetime) -> bool:
    """Si todavía no se copió desde las 6 de la mañana más reciente."""
    corte = ahora.astimezone(ARGENTINA).replace(hour=_HORA, minute=0, second=0, microsecond=0)
    if corte > ahora:
        corte -= timedelta(days=1)
    return ultima is None or ultima < corte


async def copiar_cada_dia(marketing: Marketing, reloj=lambda: datetime.now(UTC), dormir=asyncio.sleep) -> None:
    """Mira cada minuto si falta la copia del día, así también la hace al prender la computadora."""
    while True:
        espera = 60
        try:
            if falta_copiar(await marketing.ultima_copia(), reloj()):
                datos = await marketing.copiar(reloj())
                log.info("Consultas de marketing copiadas: %s. %s", len(datos.consultas), " ".join(datos.avisos))
        except (ErrorDeOdoo, FuenteVacia, FaltaClave) as error:
            log.warning("No se copiaron los datos de marketing: %s", error)
            espera = _REINTENTO
        except Exception:
            log.exception("Falló la copia de los datos de marketing")
            espera = _REINTENTO
        await dormir(espera)
