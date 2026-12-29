"""Entradas web de las políticas y las alertas. Traducen el pedido: las reglas están en el dominio.

Todavía no hay usuarios (historia #9): cada pedido dice como quién se mira, y eso no se comprueba.
"""

import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .dominio.mensajes import AprobarPropuesta, CerrarAlerta, RechazarPropuesta
from .dominio.ofertas import AlertaCerrada
from .dominio.personas import Persona, SinPermiso
from .dominio.politica import Politica, PropuestaVencida, Version
from .puertos import Ventas
from .servicio.bus import Bus
from .servicio.consultas import AlertaVisible, alertas_de
from .servicio.manejadores import NoExiste


class Decision(BaseModel):
    persona: int
    version: int
    reglas: list[int] = Field(default=[], max_length=100)


class Cierre(BaseModel):
    persona: int
    motivo: str = Field(min_length=1, max_length=500)


def rutas(bus: Bus, ventas: Ventas) -> APIRouter:
    api = APIRouter()

    async def personas() -> list[Persona]:
        return await asyncio.to_thread(ventas.personas)

    async def quien(id: int) -> tuple[Persona, list[Persona]]:
        todas = await personas()
        persona = next((p for p in todas if p.id == id), None)
        if not persona:
            raise HTTPException(404, "No encuentro a esa persona en Odoo.")
        return persona, todas

    async def despachar(comando) -> None:
        try:
            await bus.despachar(comando)
        except NoExiste as error:
            raise HTTPException(404, str(error)) from error
        except SinPermiso as error:
            raise HTTPException(403, str(error)) from error
        except (PropuestaVencida, AlertaCerrada) as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @api.get("/personas")
    async def listar_personas() -> list[dict]:
        return [
            {"id": p.id, "nombre": p.nombre, "puesto": p.puesto, "aprueba_reglas": p.aprueba_reglas}
            for p in sorted(await personas(), key=lambda p: p.nombre)
        ]

    @api.get("/politicas")
    async def listar_politicas() -> list[dict]:
        async with bus.unidad() as unidad:
            politicas = await unidad.politicas.todas()
        return [_politica(p) for p in sorted(politicas, key=lambda p: (not p.propuesta, not p.vigente, p.titulo.casefold()))]

    @api.post("/politicas/{documento}/aprobar", status_code=204)
    async def aprobar(documento: str, pedido: Decision) -> None:
        persona, _ = await quien(pedido.persona)
        await despachar(AprobarPropuesta(documento, pedido.version, tuple(pedido.reglas), persona, datetime.now(UTC)))

    @api.post("/politicas/{documento}/rechazar", status_code=204)
    async def rechazar(documento: str, pedido: Decision) -> None:
        persona, _ = await quien(pedido.persona)
        await despachar(RechazarPropuesta(documento, pedido.version, persona))

    @api.get("/alertas")
    async def listar_alertas(persona: int) -> dict:
        quien_mira, todas = await quien(persona)
        alertas = await alertas_de(quien_mira, todas, bus.unidad(), datetime.now(UTC))
        return {
            "abiertas": [_alerta(v) for v in alertas.visibles if v.alerta.abierta],
            "cerradas": [_alerta(v) for v in alertas.visibles if not v.alerta.abierta],
            "sin_comprobar": [
                {"oferta": r.oferta.numero, "politica": titulo, "motivo": motivo}
                for r in alertas.sin_comprobar
                for titulo, motivo in r.sin_comprobar.items()
            ],
        }

    @api.post("/alertas/{oferta}/{alerta}/cerrar", status_code=204)
    async def cerrar(oferta: int, alerta: int, pedido: Cierre) -> None:
        persona, todas = await quien(pedido.persona)
        await despachar(CerrarAlerta(oferta, alerta, pedido.motivo, persona, todas, datetime.now(UTC)))

    return api


def _politica(p: Politica) -> dict:
    return {
        "documento": p.documento,
        "titulo": p.titulo,
        "enlace": p.enlace,
        "retirado": p.texto_leido is None,
        "propuesta": p.propuesta and _version(p.propuesta),
        "vigente": p.vigente and _version(p.vigente),
        "no_automatizables": [{"cita": n.cita, "motivo": n.motivo} for n in p.no_automatizables],
    }


def _version(v: Version) -> dict:
    return {
        "numero": v.numero,
        "reglas": [r.como_dict() for r in v.reglas],
        "decidida_por": v.decidida_por,
        "decidida": v.decidida,
    }


def _alerta(v: AlertaVisible) -> dict:
    r, a = v.revisada, v.alerta
    return {
        "id": a.id,
        "oferta": r.oferta.id,
        "numero": r.oferta.numero,
        "asesor": r.oferta.asesor,
        "politica": a.titulo,
        "enlace": a.enlace,
        "cita": a.cita,
        "valores": a.valores,
        "creada": a.creada,
        "estado": a.estado,
        "cerrada": a.cerrada,
        "cerrada_por": a.cerrada_por,
        "motivo": a.motivo,
        "se_puede_cerrar": v.se_puede_cerrar,
    }
