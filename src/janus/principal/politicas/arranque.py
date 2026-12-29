"""Conecta cada puerto con su adaptador."""

import os

from dotenv import load_dotenv

from janus.fuentes.drive import Drive

from .adaptadores.drive import PoliticasEnDrive
from .adaptadores.postgres import DocumentosEnPostgres


def configurar() -> None:
    load_dotenv()


def fuente() -> PoliticasEnDrive:
    clave = os.environ.get("DRIVE_CLAVE")
    if not clave or not os.path.isfile(clave):
        raise SystemExit("No encuentro la clave de Drive. Poné la ruta del archivo .json en DRIVE_CLAVE, en .env.")
    return PoliticasEnDrive(Drive.con_clave(clave))


def documentos() -> DocumentosEnPostgres:
    return DocumentosEnPostgres(
        os.environ.get("PRINCIPAL_POSTGRES_URL", "postgresql://janus:janus@127.0.0.1:5434/principal")
    )
