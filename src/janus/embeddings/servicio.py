"""Motor de embeddings: convierte textos en vectores. No sabe de leyes ni de Qdrant."""

import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastembed import SparseTextEmbedding, TextEmbedding
from pydantic import BaseModel, Field

MODELO_SIGNIFICADO = "jinaai/jina-embeddings-v2-base-es"
MODELO_PALABRAS = "Qdrant/bm25"
# La carpeta temporal que usa FastEmbed por defecto se puede borrar sola.
CARPETA = Path(__file__).parents[3] / ".cache" / "fastembed"


class Pedido(BaseModel):
    textos: list[str] = Field(min_length=1, max_length=100)
    es_consulta: bool = False


class VectorDePalabras(BaseModel):
    indices: list[int]
    values: list[float]


def modelo_significado() -> TextEmbedding:
    return TextEmbedding(MODELO_SIGNIFICADO, cache_dir=str(CARPETA))


def modelo_palabras() -> SparseTextEmbedding:
    return SparseTextEmbedding(MODELO_PALABRAS, cache_dir=str(CARPETA), language="spanish")


def crear_servicio(significado, palabras) -> FastAPI:
    servicio = FastAPI(title="Janus: embeddings")

    @servicio.get("/salud")
    def salud() -> dict:
        return {"estado": "ok"}

    @servicio.post("/significado")
    def por_significado(pedido: Pedido) -> list[list[float]]:
        if pedido.es_consulta:
            vectores = significado.query_embed(pedido.textos)
        else:
            # Con lotes chicos, un texto largo no obliga a rellenar cientos de cortos.
            vectores = significado.embed(pedido.textos, batch_size=8)
        return [v.tolist() for v in vectores]

    @servicio.post("/palabras")
    def por_palabras(pedido: Pedido) -> list[VectorDePalabras]:
        calcular = palabras.query_embed if pedido.es_consulta else palabras.embed
        return [
            VectorDePalabras(indices=v.indices.tolist(), values=v.values.tolist()) for v in calcular(pedido.textos)
        ]

    return servicio


def main() -> None:
    servicio = crear_servicio(modelo_significado(), modelo_palabras())
    uvicorn.run(servicio, host=os.environ.get("JANUS_HOST", "127.0.0.1"), port=8200)
