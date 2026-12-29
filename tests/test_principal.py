from fastapi.testclient import TestClient

from janus.principal.api import crear_api


def test_salud():
    with TestClient(crear_api()) as cliente:
        assert cliente.get("/salud").json() == {"estado": "ok"}
