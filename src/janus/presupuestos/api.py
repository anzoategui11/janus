"""Entradas web de los presupuestos."""

from collections.abc import Callable

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from janus.fuentes.odoo import ErrorDeOdoo

from .dominio import NoSePuedeComparar, Operacion
from .servicio import Presupuestos


class Aviso(BaseModel):
    """Lo que manda la regla de Odoo. Trae más datos, que no hacen falta."""

    mail_message_id: int


def rutas(presupuestos: Presupuestos, enlace: Callable[[int], str]) -> APIRouter:
    api = APIRouter(prefix="/presupuestos")

    # Sin async: leer Odoo y entrenar tardan, y así FastAPI los corre en otro hilo.
    @api.get("/{numero}")
    def parecidas(numero: str) -> dict:
        try:
            resultado = presupuestos.parecidas(numero)
        except NoSePuedeComparar as error:
            raise HTTPException(404, str(error)) from error
        except ErrorDeOdoo as error:
            raise HTTPException(502, "No se pudo leer Odoo. Probá de nuevo en un rato.") from error
        return {
            "buscada": _operacion(resultado.buscada, enlace) | {"precio": None},
            "parecidas": [_operacion(o, enlace) for o in resultado.operaciones],
            "faltan": list(resultado.faltan),
        }

    @api.post("/avisos", status_code=202)
    def aviso(aviso: Aviso, tareas: BackgroundTasks) -> None:
        # Odoo espera un segundo como máximo: se contesta enseguida y se responde después.
        tareas.add_task(presupuestos.responder_etiquetas, aviso.mail_message_id)

    return api


def _operacion(o: Operacion, enlace: Callable[[int], str]) -> dict:
    p = o.propiedad
    return {
        "numero": o.numero,
        "enlace": enlace(o.id),
        "tipo": o.tipo,
        "es_alquiler": o.tipo.es_alquiler,
        "fecha": o.fecha,
        "cliente": o.cliente,
        "propiedad": p.nombre,
        "m2": p.m2,
        "antiguedad": p.antiguedad,
        "precio": o.precio and float(o.precio),
        "precio_publicado": o.precio_publicado,
    }
