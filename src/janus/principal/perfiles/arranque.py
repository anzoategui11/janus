"""Conecta cada puerto con su adaptador."""

import os

from dotenv import load_dotenv

from janus.fuentes.odoo import Odoo
from janus.principal.base import url_de_la_base

from .adaptadores.odoo import ComentariosEnOdoo
from .adaptadores.postgres import InteraccionesEnPostgres


def configurar() -> None:
    load_dotenv()


def fuente() -> ComentariosEnOdoo:
    clave = os.environ.get("ODOO_CLAVE")
    if not clave:
        raise SystemExit("Falta ODOO_CLAVE en .env: la clave de API del usuario janus de Odoo.")
    url = os.environ.get("ODOO_URL", "http://127.0.0.1:8069")
    return ComentariosEnOdoo(Odoo(url, os.environ.get("ODOO_BASE", "inmoplus"), clave))


def interacciones() -> InteraccionesEnPostgres:
    return InteraccionesEnPostgres(url_de_la_base())
