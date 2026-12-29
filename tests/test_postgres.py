"""Corre solo si está el PostgreSQL de docker compose. Usa un esquema propio y lo borra al terminar."""

import asyncio
import os
import uuid

import asyncpg
import pytest
from dobles import articulo

from janus.consultas_legales.adaptadores.postgres import ConversacionesEnPostgres
from janus.consultas_legales.dominio import Etiqueta, Filtro, Turno

URL = os.environ.get("POSTGRES_URL", "postgresql://janus:janus@127.0.0.1:5433/janus")


def test_guarda_y_recupera_igual_despues_de_reiniciar():
    esquema = f"prueba_{uuid.uuid4().hex}"
    url = f"{URL}?options=-csearch_path%3D{esquema}"

    def turno(pregunta):
        art = articulo("1198", "Plazo.\nDos años.", ubicacion=("Libro Tercero", "Título IV"))
        return Turno(pregunta, Filtro(libro="3"), Etiqueta.RESPUESTA, "Dos años [art. 1198].", True, (art,))

    async def correr():
        try:
            base = await asyncpg.connect(URL, timeout=3)
        except (OSError, TimeoutError):
            pytest.skip("No está el PostgreSQL de docker compose.")
        await base.execute(f"CREATE SCHEMA {esquema}")
        try:
            antes = ConversacionesEnPostgres(url)
            async with antes.abiertas():
                await antes.agregar("a", turno("¿Plazo?"))
                await antes.agregar("b", turno("¿Garantía?"))
                await antes.agregar("a", turno("¿Y si no?"))
            despues = ConversacionesEnPostgres(url)
            async with despues.abiertas():
                assert await despues.turnos("a") == [turno("¿Plazo?"), turno("¿Y si no?")]
                assert await despues.turnos("otra") == []
                assert [(c.id, c.titulo) for c in await despues.listar()] == [("a", "¿Plazo?"), ("b", "¿Garantía?")]
        finally:
            await base.execute(f"DROP SCHEMA {esquema} CASCADE")
            await base.close()

    asyncio.run(correr())
