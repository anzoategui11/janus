"""Versiones falsas de los puertos: las pruebas corren sin NVIDIA."""

import hashlib

import numpy as np

from janus.consultas_legales.dominio import Articulo


def articulo(numero: str, texto: str = "Título. Texto.", **otros) -> Articulo:
    datos = {"norma": "Código Civil y Comercial", "titulo": "Título", "url": "https://ejemplo.test"} | otros
    return Articulo(numero=numero, texto=texto, **datos)


class BuscadorFalso:
    def __init__(self, *articulos: Articulo):
        self.articulos, self.consultas = list(articulos), []

    async def buscar(self, consulta, filtro):
        self.consultas.append((consulta, filtro))
        return self.articulos


class RedactorFalso:
    """Devuelve las respuestas en orden, de a tres letras, como llegan de un modelo."""

    def __init__(self, *respuestas: str):
        self.respuestas, self.pedidos, self.reformuladas = list(respuestas), [], []

    async def reformular(self, historial, pregunta):
        self.reformuladas.append(pregunta)
        return f"reformulada: {pregunta}"

    async def redactar(self, historial, pregunta, articulos, etiquetas):
        self.pedidos.append((pregunta, etiquetas))
        respuesta = self.respuestas.pop(0)
        for i in range(0, len(respuesta), 3):
            yield respuesta[i : i + 3]


class ModeloFalso:
    """Ocupa el lugar del modelo de significado, que pesa 0,64 GB."""

    def embed(self, textos, batch_size=None):
        for texto in textos:
            yield np.frombuffer(hashlib.sha256(texto.encode()).digest()[:16], np.uint8) / 255

    query_embed = embed
