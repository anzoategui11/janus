"""Conecta cada puerto con su adaptador y atiende las etiquetas."""

import asyncio
import logging
import os

from janus.fuentes.odoo import Odoo

from .adaptadores.odoo import EtiquetasEnOdoo, OperacionesEnOdoo
from .adaptadores.regresion import RegresionMultiple
from .servicio import Presupuestos

log = logging.getLogger(__name__)

_URL = "http://127.0.0.1:8069"
_REINTENTOS = (5, 30, 60, 300, 900)  # segundos


def presupuestos() -> Presupuestos:
    lectura = _odoo("ODOO_CLAVE")
    etiquetas = EtiquetasEnOdoo(lectura, _odoo("ODOO_CLAVE_COMENTARIOS"), enlace)
    # Para cambiar de modelo alcanza con otra clase que cumpla ModeloDeParecido.
    return Presupuestos(OperacionesEnOdoo(lectura), RegresionMultiple(), etiquetas)


def enlace(orden: int) -> str:
    """La orden en Odoo, con la dirección que usa el navegador. Desde Docker, Janus entra por otra."""
    url = os.environ.get("ODOO_WEB") or os.environ.get("ODOO_URL") or _URL
    return f"{url.rstrip('/')}/odoo/orders/{orden}"


async def atender_etiquetas(presupuestos: Presupuestos, aviso: asyncio.Event, reintentos=_REINTENTOS) -> None:
    """Responde lo pendiente al arrancar y con cada aviso, de a una vez.

    Al arrancar hace falta porque Odoo no repite un aviso que falló. Si algo no se pudo responder, vuelve a probar cada
    vez más espaciado, y después espera al próximo aviso.
    """
    aviso.set()
    fallas = 0
    while True:
        espera = reintentos[fallas - 1] if 0 < fallas <= len(reintentos) else None
        try:
            await asyncio.wait_for(aviso.wait(), espera)
            fallas = 0
        except TimeoutError:
            pass
        aviso.clear()
        try:
            completo = await asyncio.to_thread(presupuestos.responder_etiquetas)
        except Exception as error:  # al prender la computadora, Odoo tarda más que Janus
            log.warning("No se pudieron leer las etiquetas: %s", error)
            completo = False
        fallas = 0 if completo else fallas + 1


def _odoo(variable: str) -> Odoo:
    clave = os.environ.get(variable)
    if not clave:
        raise SystemExit(f"Falta {variable} en .env: es una clave de API del usuario janus de Odoo.")
    return Odoo(os.environ.get("ODOO_URL", _URL), os.environ.get("ODOO_BASE", "inmoplus"), clave)
