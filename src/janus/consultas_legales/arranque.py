"""Conecta cada puerto con su adaptador. Es el único lugar que conoce las claves y los modelos."""

import os

from dotenv import load_dotenv
from langchain_nvidia_ai_endpoints import ChatNVIDIA, NVIDIAEmbeddings
from qdrant_client import QdrantClient

from .adaptadores.codigo_civil import CodigoCivilYComercial
from .adaptadores.nvidia import RedactorConModelo
from .adaptadores.qdrant import NormasEnQdrant
from .grafo import armar_grafo

# El plan de prueba de NVIDIA admite unas 40 llamadas por minuto.
PAUSA_ENTRE_LOTES = 1.6

FUENTES = [CodigoCivilYComercial()]


def configurar() -> None:
    load_dotenv()  # También activa LangSmith, que lee sus variables del entorno.
    if not os.environ.get("NVIDIA_API_KEY"):
        raise SystemExit("Falta NVIDIA_API_KEY. Copiá .env.example como .env y completala.")


def normas() -> NormasEnQdrant:
    return NormasEnQdrant(
        # Con "localhost", Windows prueba primero IPv6 y cada búsqueda tarda 2 segundos más.
        QdrantClient(url=os.environ.get("QDRANT_URL", "http://127.0.0.1:6333"), timeout=30),
        NVIDIAEmbeddings(
            model=os.environ.get("MODELO_EMBEDDINGS", "nvidia/nemotron-3.5-embed-1b"),
            truncate="END",
            usage_telemetry_enabled=False,
        ),
        pausa_entre_lotes=PAUSA_ENTRE_LOTES,
    )


def consultas():
    modelo = ChatNVIDIA(
        model=os.environ.get("MODELO_CHAT", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
        temperature=0,
        max_tokens=700,
        timeout=60,
        usage_telemetry_enabled=False,
        # Sin razonamiento previo: retrasa la primera palabra.
        model_kwargs={"chat_template_kwargs": {"enable_thinking": False}},
    )
    return armar_grafo(normas(), RedactorConModelo(modelo))
