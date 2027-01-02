"""Programa principal: acá se suman las historias que no son el chatbot legal, cada una en su carpeta."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from janus.marketing import api as api_marketing
from janus.marketing import arranque as marketing
from janus.politicas import api as api_politicas
from janus.politicas import arranque as politicas
from janus.politicas.revisar import revisar_cada_hora
from janus.presupuestos import api as api_presupuestos
from janus.presupuestos import arranque as presupuestos


@asynccontextmanager
async def _politicas(api: FastAPI) -> AsyncIterator[None]:
    ventas = politicas.ventas()
    async with politicas.bus() as bus:
        api.include_router(api_politicas.rutas(bus, ventas))
        revision = asyncio.create_task(revisar_cada_hora(ventas, bus))
        yield
        revision.cancel()


@asynccontextmanager
async def _presupuestos(api: FastAPI) -> AsyncIterator[None]:
    servicio = presupuestos.presupuestos()
    aviso = asyncio.Event()
    api.include_router(api_presupuestos.rutas(servicio, presupuestos.enlace, aviso.set))
    etiquetas = asyncio.create_task(presupuestos.atender_etiquetas(servicio, aviso))
    yield
    etiquetas.cancel()


@asynccontextmanager
async def _marketing(api: FastAPI) -> AsyncIterator[None]:
    servicio = await marketing.marketing()
    api.include_router(api_marketing.rutas(servicio))
    copia = asyncio.create_task(marketing.copiar_cada_dia(servicio))
    yield
    copia.cancel()


@asynccontextmanager
async def _historias(api: FastAPI) -> AsyncIterator[None]:
    async with _politicas(api), _presupuestos(api), _marketing(api):
        yield


def crear_api(historias=_historias) -> FastAPI:
    api = FastAPI(title="Janus: programa principal", lifespan=historias)

    @api.get("/salud")
    async def salud() -> dict:
        return {"estado": "ok"}

    return api


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    politicas.configurar()
    uvicorn.run(crear_api(), host=os.environ.get("JANUS_HOST", "127.0.0.1"), port=8000)
