"""Embeddings calculados en esta computadora, sin depender de un servicio externo."""

from pathlib import Path

from fastembed import TextEmbedding
from langchain_core.embeddings import Embeddings

# La carpeta temporal que usa FastEmbed por defecto se puede borrar sola.
CARPETA = Path(__file__).parents[4] / "fastembed_cache"


class EmbeddingsLocales(Embeddings):
    def __init__(self, modelo: str):
        self._modelo = TextEmbedding(modelo, cache_dir=str(CARPETA))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # Con lotes chicos, un artículo largo no obliga a rellenar cientos de cortos.
        return [v.tolist() for v in self._modelo.embed(texts, batch_size=8)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._modelo.query_embed(text))).tolist()
