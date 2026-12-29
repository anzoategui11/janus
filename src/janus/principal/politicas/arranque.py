"""Conecta cada puerto con su adaptador."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal

from dotenv import load_dotenv

from janus.fuentes.drive import Drive
from janus.fuentes.odoo import Odoo
from janus.principal.base import url_de_la_base

from . import manejadores
from .adaptadores.drive import PoliticasEnDrive
from .adaptadores.odoo import NotasEnOdoo, VentasEnOdoo
from .adaptadores.postgres import DocumentosEnPostgres, unidades
from .bus import Bus
from .mensajes import (
    AprobarPropuesta,
    CerrarAlerta,
    DocumentoCambiado,
    DocumentoRetirado,
    NotasPendientes,
    RechazarPropuesta,
    RevisarOferta,
)
from .puertos import InterpreteDePoliticas


def configurar() -> None:
    load_dotenv()


def fuente() -> PoliticasEnDrive:
    clave = os.environ.get("DRIVE_CLAVE")
    if not clave or not os.path.isfile(clave):
        raise SystemExit("No encuentro la clave de Drive. Poné la ruta del archivo .json en DRIVE_CLAVE, en .env.")
    return PoliticasEnDrive(Drive.con_clave(clave))


def documentos() -> DocumentosEnPostgres:
    return DocumentosEnPostgres(url_de_la_base())


def interprete() -> InterpreteDePoliticas:
    if not os.environ.get("NVIDIA_API_KEY"):
        raise SystemExit("Falta NVIDIA_API_KEY en .env.")
    # Se importa acá porque tarda y solo lo usa la importación.
    from langchain_nvidia_ai_endpoints import ChatNVIDIA

    from .adaptadores.nvidia import InterpreteConModelo

    os.environ["LANGSMITH_PROJECT"] = "janus-politicas"  # aparte de las trazas del chatbot
    return InterpreteConModelo(
        ChatNVIDIA(
            model=os.environ.get("MODELO_CHAT", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            temperature=0,
            max_tokens=20000,  # razonar una tabla de honorarios gasta hasta 8000
            timeout=480,
            usage_telemetry_enabled=False,
            # Acá nadie espera en pantalla: razonar antes de responder mejora la separación.
            model_kwargs={
                "chat_template_kwargs": {"enable_thinking": True},
                "response_format": {"type": "json_object"},
            },
        )
    )


def ventas() -> VentasEnOdoo:
    # El tipo de cambio es inventado, como en los datos de InmoPlus. Se usa si la cotización no trae uno.
    return VentasEnOdoo(_odoo("ODOO_CLAVE"), Decimal(os.environ.get("PESOS_POR_DOLAR", "1500")))


def notas() -> NotasEnOdoo:
    return NotasEnOdoo(_odoo("ODOO_CLAVE_COMENTARIOS"))


def _odoo(variable: str) -> Odoo:
    clave = os.environ.get(variable)
    if not clave:
        raise SystemExit(f"Falta {variable} en .env: es una clave de API del usuario janus de Odoo.")
    return Odoo(os.environ.get("ODOO_URL", "http://127.0.0.1:8069"), os.environ.get("ODOO_BASE", "inmoplus"), clave)


@asynccontextmanager
async def bus(con_interprete: bool = False) -> AsyncIterator[Bus]:
    eventos = {DocumentoRetirado: [manejadores.retirar_politica], NotasPendientes: [manejadores.PublicarNotas(notas())]}
    if con_interprete:
        eventos[DocumentoCambiado] = [manejadores.ProponerReglas(interprete())]
    async with unidades(url_de_la_base()) as unidad:
        yield Bus(
            unidad,
            {
                AprobarPropuesta: manejadores.aprobar_propuesta,
                RechazarPropuesta: manejadores.rechazar_propuesta,
                RevisarOferta: manejadores.revisar_oferta,
                CerrarAlerta: manejadores.cerrar_alerta,
            },
            eventos,
        )
