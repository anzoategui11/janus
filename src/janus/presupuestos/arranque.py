"""Conecta cada puerto con su adaptador y se pone al día con las etiquetas."""

import asyncio
import logging
import os

from janus.fuentes.odoo import ErrorDeOdoo, Odoo

from .adaptadores.odoo import EtiquetasEnOdoo, OperacionesEnOdoo
from .adaptadores.regresion import RegresionMultiple
from .servicio import Presupuestos

log = logging.getLogger(__name__)

_URL = "http://127.0.0.1:8069"


def presupuestos() -> Presupuestos:
    lectura = _odoo("ODOO_CLAVE")
    etiquetas = EtiquetasEnOdoo(lectura, _odoo("ODOO_CLAVE_COMENTARIOS"), enlace)
    # Para cambiar de modelo alcanza con otra clase que cumpla ModeloDeParecido.
    return Presupuestos(OperacionesEnOdoo(lectura), RegresionMultiple(), etiquetas)


def enlace(orden: int) -> str:
    """La orden en Odoo, con la dirección que usa el navegador. Desde Docker, Janus entra por otra."""
    url = os.environ.get("ODOO_WEB") or os.environ.get("ODOO_URL") or _URL
    return f"{url.rstrip('/')}/odoo/orders/{orden}"


async def ponerse_al_dia(presupuestos: Presupuestos, dormir=asyncio.sleep) -> None:
    """Responde lo que se etiquetó con Janus apagado: Odoo no repite un aviso que falló."""
    while True:
        try:
            log.info("Etiquetas pendientes respondidas: %s", await asyncio.to_thread(presupuestos.responder_etiquetas))
            return
        except ErrorDeOdoo as error:  # al prender la computadora, Odoo tarda más que Janus
            log.warning("Todavía no se pueden leer las etiquetas: %s", error)
            await dormir(30)


def _odoo(variable: str) -> Odoo:
    clave = os.environ.get(variable)
    if not clave:
        raise SystemExit(f"Falta {variable} en .env: es una clave de API del usuario janus de Odoo.")
    return Odoo(os.environ.get("ODOO_URL", _URL), os.environ.get("ODOO_BASE", "inmoplus"), clave)
