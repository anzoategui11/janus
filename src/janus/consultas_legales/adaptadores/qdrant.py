"""Búsqueda por significado y por palabras exactas en Qdrant."""

import asyncio
import time
import uuid
from datetime import UTC, datetime

from langchain_core.embeddings import Embeddings
from langchain_qdrant import FastEmbedSparse, QdrantVectorStore, RetrievalMode
from qdrant_client import QdrantClient, models

from ..dominio import Articulo, Filtro, clave
from ..puertos import FuenteNormativa

COLECCION = "normas"
CANDIDATOS = 20  # por cada tipo de búsqueda, antes de combinarlas
RESULTADOS = 8  # los que lee el modelo
LOTE = 50
_DENSO, _PALABRAS = "significado", "palabras"
_INDICES = ("norma", "articulo_clave", "capitulo_clave", "libro", "carga")


class NormasEnQdrant:
    def __init__(self, cliente: QdrantClient, embeddings: Embeddings, pausa_entre_lotes: float = 0):
        self._cliente = cliente
        self._embeddings = embeddings
        self._pausa = pausa_entre_lotes
        self._almacen = QdrantVectorStore(
            client=cliente,
            collection_name=COLECCION,
            embedding=embeddings,
            sparse_embedding=FastEmbedSparse(model_name="Qdrant/bm25", language="spanish"),
            retrieval_mode=RetrievalMode.HYBRID,
            vector_name=_DENSO,
            sparse_vector_name=_PALABRAS,
            validate_collection_config=False,
        )

    async def buscar(self, consulta: str, filtro: Filtro) -> list[Articulo]:
        documentos = await asyncio.to_thread(
            self._almacen.similarity_search, consulta, k=CANDIDATOS, filter=_condiciones(filtro)
        )
        return [_a_articulo(d.metadata) for d in documentos[:RESULTADOS]]

    def cargar(self, fuente: FuenteNormativa, avisar=lambda hechos, total: None) -> int:
        """Reemplaza una norma. Lo viejo se borra al final, así un corte no deja la base vacía."""
        articulos = fuente.leer()
        self._crear_si_falta()
        carga = datetime.now(UTC).isoformat()
        for i in range(0, len(articulos), LOTE):
            if i and self._pausa:
                time.sleep(self._pausa)
            lote = articulos[i : i + LOTE]
            self._almacen.add_texts(
                [_texto_para_buscar(a) for a in lote],
                [_a_metadatos(a, carga) for a in lote],
                ids=[str(uuid.uuid5(uuid.NAMESPACE_URL, f"{a.norma}/{a.numero}")) for a in lote],
                batch_size=LOTE,
            )
            avisar(i + len(lote), len(articulos))
        self._cliente.delete(
            COLECCION,
            models.FilterSelector(
                filter=models.Filter(must=[_igual("norma", fuente.norma)], must_not=[_igual("carga", carga)])
            ),
        )
        return len(articulos)

    def _crear_si_falta(self) -> None:
        if self._cliente.collection_exists(COLECCION):
            return
        dimension = len(self._embeddings.embed_query("prueba"))
        self._cliente.create_collection(
            COLECCION,
            vectors_config={_DENSO: models.VectorParams(size=dimension, distance=models.Distance.COSINE)},
            sparse_vectors_config={_PALABRAS: models.SparseVectorParams(modifier=models.Modifier.IDF)},
        )
        for campo in _INDICES:
            self._cliente.create_payload_index(COLECCION, f"metadata.{campo}", models.PayloadSchemaType.KEYWORD)


def _igual(campo: str, valor: str) -> models.FieldCondition:
    return models.FieldCondition(key=f"metadata.{campo}", match=models.MatchValue(value=valor))


def _condiciones(filtro: Filtro) -> models.Filter | None:
    condiciones = []
    if filtro.articulo:
        condiciones.append(_igual("articulo_clave", clave(filtro.articulo)))
    if filtro.capitulo:
        condiciones.append(_igual("capitulo_clave", clave(filtro.capitulo)))
    if filtro.libro:
        condiciones.append(_igual("libro", filtro.libro.strip()))
    return models.Filter(must=condiciones) if condiciones else None


def _texto_para_buscar(a: Articulo) -> str:
    return "\n".join([f"Artículo {a.numero}. {a.norma}.", ". ".join(a.ubicacion), a.texto])


def _a_metadatos(a: Articulo, carga: str) -> dict:
    return {
        "norma": a.norma,
        "numero": a.numero,
        "titulo": a.titulo,
        "texto": a.texto,
        "libro": a.libro,
        "ubicacion": list(a.ubicacion),
        "capitulo": a.capitulo,
        "ultima_modificacion": a.ultima_modificacion,
        "url": a.url,
        "articulo_clave": clave(a.numero),
        "capitulo_clave": clave(a.capitulo),
        "carga": carga,
    }


def _a_articulo(m: dict) -> Articulo:
    campos = ("norma", "numero", "titulo", "texto", "libro", "capitulo", "ultima_modificacion", "url")
    return Articulo(**{c: m[c] for c in campos}, ubicacion=tuple(m["ubicacion"]))
