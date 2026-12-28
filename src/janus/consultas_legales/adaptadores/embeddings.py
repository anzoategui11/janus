"""Cliente del motor de embeddings, que corre en su propio contenedor."""

import httpx
from langchain_core.embeddings import Embeddings
from langchain_qdrant import SparseEmbeddings, SparseVector


class _Motor:
    def __init__(self, cliente: httpx.Client):
        self._cliente = cliente

    def _pedir(self, ruta: str, textos: list[str], es_consulta: bool = False) -> list:
        respuesta = self._cliente.post(ruta, json={"textos": textos, "es_consulta": es_consulta})
        return respuesta.raise_for_status().json()


class EmbeddingsDeSignificado(_Motor, Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._pedir("/significado", texts)

    def embed_query(self, text: str) -> list[float]:
        return self._pedir("/significado", [text], es_consulta=True)[0]


class EmbeddingsDePalabras(_Motor, SparseEmbeddings):
    def embed_documents(self, texts: list[str]) -> list[SparseVector]:
        return [SparseVector(**v) for v in self._pedir("/palabras", texts)]

    def embed_query(self, text: str) -> SparseVector:
        return SparseVector(**self._pedir("/palabras", [text], es_consulta=True)[0])
