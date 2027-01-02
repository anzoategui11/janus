# Una imagen por servicio: cada una instala solo lo que usa.
FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy PYTHONUNBUFFERED=1 JANUS_HOST=0.0.0.0 PATH=/app/.venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml uv.lock ./

FROM base AS embeddings
RUN uv sync --frozen --no-cache --no-default-groups --group embeddings --no-install-project
COPY src/janus/__init__.py src/janus/__init__.py
COPY src/janus/embeddings src/janus/embeddings
RUN uv sync --frozen --no-cache --no-default-groups --group embeddings
# Los modelos quedan en la imagen: al arrancar no se descarga nada.
RUN python -c "from janus.embeddings.servicio import modelo_palabras, modelo_significado; modelo_palabras(); modelo_significado()"
ENV HF_HUB_OFFLINE=1
USER nobody
EXPOSE 8200
CMD ["janus-embeddings"]

FROM base AS api
RUN uv sync --frozen --no-cache --no-default-groups --group consultas --no-install-project
COPY src/janus/__init__.py src/janus/__init__.py
COPY src/janus/consultas_legales src/janus/consultas_legales
RUN uv sync --frozen --no-cache --no-default-groups --group consultas
USER nobody
EXPOSE 8100
CMD ["janus-api"]

FROM base AS principal
RUN uv sync --frozen --no-cache --no-default-groups --group principal --no-install-project
COPY src/janus/__init__.py src/janus/__init__.py
COPY src/janus/fuentes src/janus/fuentes
COPY src/janus/base.py src/janus/base.py
COPY src/janus/marketing src/janus/marketing
COPY src/janus/politicas src/janus/politicas
COPY src/janus/perfiles src/janus/perfiles
COPY src/janus/presupuestos src/janus/presupuestos
COPY src/janus/principal src/janus/principal
RUN uv sync --frozen --no-cache --no-default-groups --group principal
USER nobody
EXPOSE 8000
CMD ["janus-principal"]
