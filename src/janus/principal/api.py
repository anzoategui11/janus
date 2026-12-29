"""Programa principal: acá se suman las historias que no son el chatbot legal, cada una en su carpeta."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from janus.politicas import arranque
from janus.politicas.api import rutas
from janus.politicas.revisar import revisar_cada_hora


@asynccontextmanager
async def _politicas(api: FastAPI) -> AsyncIterator[None]:
    ventas = arranque.ventas()
    async with arranque.bus() as bus:
        api.include_router(rutas(bus, ventas))
        revision = asyncio.create_task(revisar_cada_hora(ventas, bus))
        yield
        revision.cancel()


def crear_api(historias=_politicas) -> FastAPI:
    api = FastAPI(title="Janus: programa principal", lifespan=historias)

    @api.get("/salud")
    async def salud() -> dict:
        return {"estado": "ok"}

    return api


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    arranque.configurar()
    uvicorn.run(crear_api(), host=os.environ.get("JANUS_HOST", "127.0.0.1"), port=8000)
