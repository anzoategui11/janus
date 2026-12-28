# Janus

Infraestructura de IA para los procesos internos de InmoPlus. Por ahora tiene un solo servicio: el chatbot de consultas legales (historia #1).

## Consultas legales

Un abogado pregunta en lenguaje natural y Janus responde con artículos del Código Civil y Comercial vigente, citados y con su texto. Cada consulta sigue siempre los mismos pasos:

1. **Preparar.** Si es una pregunta de seguimiento, una llamada corta al modelo la reescribe para que se entienda sola. Si responde a una repregunta, el código la une a la pregunta original.
2. **Buscar.** El motor de embeddings convierte la pregunta en vectores. Qdrant combina la búsqueda por significado con la de palabras exactas y devuelve 12 artículos. Antes, el código suma términos legales a las palabras comunes ("inquilino" suma "locatario").
3. **Redactar.** El modelo elige una etiqueta y escribe la respuesta, que se muestra a medida que llega.

| Etiqueta | Qué hace Janus |
|---|---|
| `RESPUESTA` | Responde y cita los artículos. |
| `FALTA_DATO` | Hace una sola pregunta corta. En el turno siguiente esta etiqueta no está disponible. |
| `LEY_ABIERTA` | Muestra los artículos y qué queda sin definir. Decide el abogado. |
| `NO_CUBIERTA` | Dice que no encontró artículos que respondan, sin suponer nada. |

El código muestra una cita solo si el artículo estaba entre los que recibió el modelo. Eso evita citas inventadas, pero no asegura que el modelo haya interpretado bien el artículo.

## Contenedores

```mermaid
flowchart LR
    cli["janus-chat (terminal)"] --> api
    indexar["janus-indexar (a mano)"] --> embeddings & qdrant
    ley["argentina.gob.ar"] --> indexar
    subgraph docker["Docker, en esta computadora"]
        api["api :8100<br/>pasos de la consulta"] --> embeddings["embeddings :8200<br/>textos a vectores"]
        api --> qdrant[("qdrant :6333<br/>artículos y vectores")]
    end
    api --> nvidia["NVIDIA: redacta"]
    api -.-> langsmith["LangSmith: trazas"]
```

Cada imagen instala solo lo que usa. El modelo de embeddings viaja dentro de la suya y la clave de NVIDIA llega solo a la API. Los puertos se abren únicamente para esta computadora.

## Puesta en marcha

Hacen falta Docker Desktop, [uv](https://docs.astral.sh/uv/) y una clave de [NVIDIA](https://build.nvidia.com).

```powershell
Copy-Item .env.example .env   # y completar NVIDIA_API_KEY
docker compose up -d --build  # la primera vez baja el modelo de embeddings (0,64 GB)
uv run janus-indexar          # solo la primera vez: descarga y carga el Código (más de 10 minutos)
uv run janus-chat
```

`janus-indexar` también sirve para actualizar el Código cuando cambia. Para seguir las consultas en [LangSmith](https://smith.langchain.com), completar `LANGSMITH_API_KEY` y poner `LANGSMITH_TRACING=true` en `.env`.

Para probar cambios sin reconstruir la imagen: `docker compose stop api` y `uv run janus-api`.

Si se cambia el modelo en `embeddings/servicio.py`, hay que reconstruir la imagen, borrar la colección `normas` y volver a indexar.

En el chat, `/filtro` limita la búsqueda a un artículo, capítulo o libro. Janus nunca filtra por su cuenta. `/ayuda` muestra los comandos.

## Código

`src/janus/embeddings` es el motor de embeddings: no sabe de leyes, así lo puede usar otra historia. El resto está en `src/janus/consultas_legales`:

- `dominio.py`: artículos, etiquetas, filtro y revisión de citas. No depende de nada externo.
- `puertos.py`: lo que el servicio necesita de afuera.
- `grafo.py`: los tres pasos, en LangGraph.
- `adaptadores/`: Qdrant, el motor de embeddings, NVIDIA y la lectura del Código.
- `arranque.py`: conecta los puertos con los adaptadores.
- `api.py`, `cli.py` e `indexar.py`: las entradas.

Para sumar otra norma, se escribe una clase con `norma` y `leer()`, como `CodigoCivilYComercial`, y se agrega a `FUENTES` en `arranque.py`. Antes hay que cambiar las citas, que hoy identifican un artículo solo por su número.

Pruebas: `uv run pytest`. No usan la clave de NVIDIA ni el servidor de Qdrant, pero la primera vez descargan un archivo de Hugging Face.

## Límites de esta versión

- Las conversaciones están en memoria y se pierden al reiniciar.
- Solo ley vigente: no contempla contratos que sigan reglas anteriores.
- Solo datos ficticios. Los [términos de prueba de NVIDIA](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) prohíben datos personales y uso en producción, y LangSmith guarda las consultas.
- No hay usuarios ni permisos: la API solo escucha en esta computadora.
