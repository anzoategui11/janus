# Janus

Infraestructura de IA para los procesos internos de InmoPlus. Tiene una página web con el chatbot de consultas legales (historia #1) y un programa principal todavía vacío, donde se van a sumar las demás historias.

## Consultas legales

Un abogado pregunta en lenguaje natural y Janus responde con artículos del Código Civil y Comercial vigente, citados y con su texto. Cada consulta sigue siempre los mismos pasos:

1. **Preparar.** Si hay preguntas anteriores, prepara dos búsquedas: la pregunta sola, por si cambió de tema, y unida a las anteriores, por si lo sigue. Si responde a una repregunta, el código la une a la pregunta original.
2. **Buscar.** El motor de embeddings convierte la pregunta en vectores. Qdrant combina la búsqueda por significado con la de palabras exactas y devuelve 12 artículos por búsqueda, que se unen sin repetir. Antes, el código suma términos legales a las palabras comunes ("inquilino" suma "locatario").
3. **Redactar.** El modelo elige una etiqueta y escribe la respuesta, que se muestra a medida que llega.
4. **Guardar.** El turno queda en PostgreSQL con la pregunta, el filtro, la etiqueta, la respuesta y los artículos, con su texto de ese día. Si algo falla, no se guarda.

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
    navegador["Navegador"] --> web
    cli["janus-chat (terminal)"] --> api
    indexar["janus-indexar (a mano)"] --> embeddings & qdrant
    ley["argentina.gob.ar"] --> indexar
    subgraph docker["Docker, en esta computadora"]
        web["web :8080<br/>entrega la página y reenvía"] --> api
        web --> principal["principal :8000<br/>otras historias"]
        api["api :8100<br/>pasos de la consulta"] --> embeddings["embeddings :8200<br/>textos a vectores"]
        api --> postgres[("postgres :5433<br/>conversaciones")]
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
```

La página queda en <http://127.0.0.1:8080>. También se puede consultar desde la terminal, con `uv run janus-chat`.

`janus-indexar` también sirve para actualizar el Código cuando cambia. Para seguir las consultas en [LangSmith](https://smith.langchain.com), completar `LANGSMITH_API_KEY` y poner `LANGSMITH_TRACING=true` en `.env`.

Para probar cambios sin reconstruir la imagen: `docker compose stop api` y `uv run janus-api`.

Si se cambia el modelo en `embeddings/servicio.py`, hay que reconstruir la imagen, borrar la colección `normas` y volver a indexar.

En la terminal, `/filtro` limita la búsqueda a un artículo, capítulo o libro. Janus nunca filtra por su cuenta. `/ayuda` muestra los comandos.

## Código

La página está en `web/`, sin framework ni compilación. `nginx.conf` la entrega y reenvía `/api/legal/` al chatbot y `/api/principal/` al programa principal, así el navegador habla con una sola dirección. `src/janus/principal` es ese programa: cada historia nueva va en su propia carpeta ahí adentro.

`src/janus/embeddings` es el motor de embeddings: no sabe de leyes, así lo puede usar otra historia. El chatbot está en `src/janus/consultas_legales`:

- `dominio.py`: artículos, etiquetas, filtro y revisión de citas. No depende de nada externo.
- `puertos.py`: lo que el servicio necesita de afuera.
- `grafo.py`: los cuatro pasos, en LangGraph.
- `adaptadores/`: Qdrant, PostgreSQL, el motor de embeddings, NVIDIA y la lectura del Código.
- `arranque.py`: conecta los puertos con los adaptadores.
- `api.py`, `cli.py` e `indexar.py`: las entradas.

Para sumar otra norma, se escribe una clase con `norma` y `leer()`, como `CodigoCivilYComercial`, y se agrega a `FUENTES` en `arranque.py`. Antes hay que cambiar las citas, que hoy identifican un artículo solo por su número.

Pruebas: `uv run pytest`. No usan la clave de NVIDIA ni el servidor de Qdrant. La de PostgreSQL usa el de Docker y se saltea si no está. Además, la primera vez descargan un archivo de Hugging Face.

## Límites de esta versión

- La lista de conversaciones es una sola para quien use esta computadora. Todavía no se pueden borrar, renombrar ni buscar.
- Solo ley vigente: no contempla contratos que sigan reglas anteriores.
- Solo datos ficticios. Los [términos de prueba de NVIDIA](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) prohíben datos personales y uso en producción, y LangSmith guarda las consultas.
- No hay usuarios ni permisos: la página y las API solo escuchan en esta computadora.
