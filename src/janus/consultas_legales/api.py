"""API del chatbot. Responde en partes (server-sent events) a medida que el modelo escribe."""

import json
import logging
import os
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict

import uvicorn
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .arranque import configurar, consultas
from .dominio import Filtro

registro = logging.getLogger(__name__)


class FiltroPedido(BaseModel):
    articulo: str = ""
    capitulo: str = ""
    libro: str = ""


class Pedido(BaseModel):
    pregunta: str = Field(min_length=1, max_length=4000)
    conversacion: str = ""
    filtro: FiltroPedido = FiltroPedido()


def crear_api(grafo) -> FastAPI:
    api = FastAPI(title="Janus: consultas legales")

    @api.get("/salud")
    async def salud() -> dict:
        return {"estado": "ok"}

    @api.post("/consultas")
    async def consultar(pedido: Pedido) -> StreamingResponse:
        return StreamingResponse(_responder(grafo, pedido), media_type="text/event-stream")

    return api


async def _responder(grafo, pedido: Pedido) -> AsyncIterator[str]:
    inicio = time.perf_counter()
    primera_palabra = None
    conversacion = pedido.conversacion or uuid.uuid4().hex
    yield _evento("inicio", {"conversacion": conversacion})
    entrada = {"pregunta": pedido.pregunta, "filtro": Filtro(**pedido.filtro.model_dump())}
    try:
        async for e in grafo.astream(
            entrada, {"configurable": {"thread_id": conversacion}}, stream_mode="custom"
        ):
            tipo = e.pop("tipo")
            if tipo == "texto" and primera_palabra is None:
                primera_palabra = _ms(inicio)
            if tipo == "fuentes":
                e["articulos"] = [asdict(a) for a in e["articulos"]]
            yield _evento(tipo, e)
    except Exception:
        registro.exception("Falló una consulta")
        yield _evento("error", {"mensaje": "No pude completar la consulta. Probá de nuevo en un momento."})
        return
    yield _evento("fin", {"primera_palabra_ms": primera_palabra, "total_ms": _ms(inicio)})


def _ms(inicio: float) -> int:
    return round((time.perf_counter() - inicio) * 1000)


def _evento(tipo: str, datos: dict) -> str:
    return f"event: {tipo}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n"


def main() -> None:
    configurar()
    # Fuera de Docker solo escucha en esta computadora: todavía no hay usuarios ni permisos (historia #9).
    uvicorn.run(crear_api(consultas()), host=os.environ.get("JANUS_HOST", "127.0.0.1"), port=8100)
