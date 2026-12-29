"""Programa principal: acá se suman las historias que no son el chatbot legal, cada una en su carpeta."""

import os

import uvicorn
from fastapi import FastAPI


def crear_api() -> FastAPI:
    api = FastAPI(title="Janus: programa principal")

    @api.get("/salud")
    async def salud() -> dict:
        return {"estado": "ok"}

    return api


def main() -> None:
    uvicorn.run(crear_api(), host=os.environ.get("JANUS_HOST", "127.0.0.1"), port=8000)
