"""Corre solo si está el PostgreSQL del programa principal. Usa un esquema propio y lo borra al terminar."""

import asyncio
import os
import uuid
from dataclasses import replace
from datetime import UTC, datetime

import asyncpg
import pytest

from test_ofertas import HORA, HONORARIOS, LUNES, MAL, SOCIA
from test_reglas import CUATRO, OFERTA

from janus.principal.politicas.adaptadores.postgres import DocumentosEnPostgres, unidades
from janus.principal.politicas.dominio import Cambio, DocumentoDePolitica, Tipo
from janus.principal.politicas.ofertas import OfertaRevisada, ReglaVigente
from janus.principal.politicas.politica import NoAutomatizable, Politica

URL = os.environ.get("PRINCIPAL_POSTGRES_URL", "postgresql://janus:janus@127.0.0.1:5434/principal")
UNO = DocumentoDePolitica("1", "gastos.txt", "Estamos gastando\nmucho.", datetime(2026, 12, 1, tzinfo=UTC), "https://a")
DOS = replace(UNO, id="2", titulo="Horarios.txt")
UNO_NUEVO = replace(UNO, texto="Ya no.")


def con_base(prueba):
    async def correr():
        try:
            base = await asyncpg.connect(URL, timeout=3)
        except (OSError, TimeoutError):
            pytest.skip("No está el PostgreSQL del programa principal.")
        esquema = f"prueba_{uuid.uuid4().hex}"
        await base.execute(f"CREATE SCHEMA {esquema}; SET search_path TO {esquema}")
        try:
            await prueba(f"{URL}?options=-csearch_path%3D{esquema}", base)
        finally:
            await base.execute(f"DROP SCHEMA {esquema} CASCADE")
            await base.close()

    asyncio.run(correr())


def test_guarda_versiones_y_las_conserva():
    async def prueba(url, base):
        repositorio = DocumentosEnPostgres(url)
        async with repositorio.abierto():
            await repositorio.guardar([Cambio(Tipo.NUEVO, UNO), Cambio(Tipo.NUEVO, DOS)])
            assert await repositorio.vigentes() == [DOS, UNO]
            await repositorio.guardar([Cambio(Tipo.MODIFICADO, UNO_NUEVO), Cambio(Tipo.RETIRADO, DOS)])
        async with repositorio.abierto():  # otra conexión
            assert await repositorio.vigentes() == [UNO_NUEVO]
            await repositorio.guardar([Cambio(Tipo.NUEVO, DOS)])  # se volvió a compartir
            assert await repositorio.vigentes() == [DOS, UNO_NUEVO]
        textos = await base.fetch("SELECT texto, hasta IS NULL AS vigente FROM documentos_de_politicas ORDER BY version")
        assert [tuple(f) for f in textos] == [
            (UNO.texto, False), (DOS.texto, False), (UNO_NUEVO.texto, True), (DOS.texto, True),
        ]

    con_base(prueba)


def test_si_un_cambio_falla_no_se_guarda_ninguno():
    async def prueba(url, base):
        repositorio = DocumentosEnPostgres(url)
        async with repositorio.abierto():
            await repositorio.guardar([Cambio(Tipo.NUEVO, UNO)])
            with pytest.raises(asyncpg.UniqueViolationError):
                await repositorio.guardar([Cambio(Tipo.NUEVO, DOS), Cambio(Tipo.NUEVO, UNO_NUEVO)])
            assert await repositorio.vigentes() == [UNO]

    con_base(prueba)


def test_los_agregados_vuelven_iguales():
    politica = Politica("h", "Honorarios", "https://h")
    politica.proponer(HONORARIOS, [CUATRO], [NoAutomatizable("a", "b")])
    politica.aprobar(1, [0], SOCIA, LUNES)
    vigentes = [ReglaVigente("h", "Honorarios", "https://h", CUATRO)]
    revisada = OfertaRevisada(MAL)
    revisada.revisar(MAL, vigentes, LUNES)
    revisada.revisar(MAL, vigentes, LUNES + HORA)

    async def prueba(url, base):
        async with unidades(url) as unidad:
            async with unidad() as u:
                await u.politicas.guardar(politica)
                await u.ofertas.guardar(revisada)
                await u.anotar_revision(LUNES)
                assert u.eventos == []  # antes de confirmar no pasó nada
                await u.confirmar()
            assert len(u.eventos) == 1
            async with unidad() as u:
                assert await u.politicas.obtener("h") == politica
                assert await u.politicas.obtener("no está") is None
                assert await u.ofertas.todas() == [revisada]
                [leida] = await u.ofertas.todas()
                assert list(leida.alertas[0].valores) == list(revisada.alertas[0].valores)  # en el mismo orden
                assert await u.ultima_revision() == LUNES

    con_base(prueba)


def test_sin_confirmar_no_queda_nada():
    async def prueba(url, base):
        async with unidades(url) as unidad:
            async with unidad() as u:
                await u.ofertas.guardar(OfertaRevisada(OFERTA))
            with pytest.raises(RuntimeError):
                async with unidad() as u:
                    await u.ofertas.guardar(OfertaRevisada(OFERTA))
                    raise RuntimeError
            async with unidad() as u:
                assert await u.ofertas.todas() == []

    con_base(prueba)
