"""Lo que se sabe de los clientes por el trato con ellos. No depende de Odoo ni de PostgreSQL."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Interaccion:
    """Lo que anotó una persona de InmoPlus sobre un cliente, sin interpretar ni corregir."""

    id: int  # el que tiene en la fuente, igual que el del cliente
    cliente: int
    cotizacion: str  # "S00024"
    fecha: datetime
    autor: str
    texto: str
