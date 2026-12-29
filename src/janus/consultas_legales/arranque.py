"""Conecta cada puerto con su adaptador. Es el único lugar que conoce las claves y los modelos."""

import os

import httpx
from dotenv import load_dotenv
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from qdrant_client import QdrantClient

from .adaptadores.codigo_civil import CodigoCivilYComercial
from .adaptadores.embeddings import EmbeddingsDePalabras, EmbeddingsDeSignificado
from .adaptadores.nvidia import RedactorConModelo
from .adaptadores.postgres import ConversacionesEnPostgres
from .adaptadores.qdrant import NormasEnQdrant
from .grafo import armar_grafo
from .puertos import Conversaciones

FUENTES = [CodigoCivilYComercial()]


def configurar() -> None:
    load_dotenv()  # También activa LangSmith, que lee sus variables del entorno.
    if not os.environ.get("NVIDIA_API_KEY"):
        raise SystemExit("Falta NVIDIA_API_KEY. Copiá .env.example como .env y completala.")


def normas() -> NormasEnQdrant:
    # Al indexar, un lote de 50 artículos puede tardar más de 10 segundos.
    motor = httpx.Client(base_url=os.environ.get("EMBEDDINGS_URL", "http://127.0.0.1:8200"), timeout=120)
    return NormasEnQdrant(
        # Con "localhost", Windows prueba primero IPv6 y cada búsqueda tarda 2 segundos más.
        QdrantClient(url=os.environ.get("QDRANT_URL", "http://127.0.0.1:6333"), timeout=30),
        EmbeddingsDeSignificado(motor),
        EmbeddingsDePalabras(motor),
    )


def conversaciones() -> ConversacionesEnPostgres:
    return ConversacionesEnPostgres(os.environ.get("POSTGRES_URL", "postgresql://janus:janus@127.0.0.1:5433/janus"))


def consultas(conversaciones: Conversaciones):
    modelo = ChatNVIDIA(
        model=os.environ.get("MODELO_CHAT", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
        temperature=0,
        max_tokens=700,
        timeout=60,
        usage_telemetry_enabled=False,
        # Sin razonamiento previo: retrasa la primera palabra.
        model_kwargs={"chat_template_kwargs": {"enable_thinking": False}},
    )
    return armar_grafo(normas(), RedactorConModelo(modelo), conversaciones)
