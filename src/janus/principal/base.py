"""La base del programa principal. Cada historia usa solo sus tablas."""

import os


def url_de_la_base() -> str:
    return os.environ.get("PRINCIPAL_POSTGRES_URL", "postgresql://janus:janus@127.0.0.1:5434/principal")
