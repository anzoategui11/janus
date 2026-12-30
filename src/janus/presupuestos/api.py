"""Entradas web de los presupuestos."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException

from janus.fuentes.odoo import ErrorDeOdoo

from .dominio import NoSePuedeComparar, Operacion
from .servicio import Presupuestos


def rutas(presupuestos: Presupuestos, enlace: Callable[[int], str], avisar: Callable[[], None]) -> APIRouter:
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
    async def aviso() -> None:
        # Odoo espera un segundo como máximo: se contesta enseguida y se responde después. Lo que manda no se mira,
        # porque Janus busca en Odoo todas las etiquetas que falten.
        avisar()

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
    }
