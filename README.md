# Janus

Infraestructura de IA para los procesos internos de InmoPlus. Tiene una página web con el chatbot de consultas legales (historia #1) y un programa principal, donde se van a sumar las demás historias. Por ahora, ese programa solo importa las políticas y los comentarios sobre clientes de InmoPlus.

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

## Importar políticas

Las políticas de InmoPlus están sueltas en su Google Drive, en .docx, .txt y .pdf. Janus guarda una copia propia, tal como están escritas: interpretarlas es tarea de la historia #2.

```powershell
docker compose up -d postgres-principal
uv run janus-importar-politicas
```

- **Qué se importa.** Lo que se comparta, como lector, con la cuenta de servicio de Janus. Compartir un archivo es la forma de elegirlo, y Janus no puede modificarlo. Un archivo recién compartido puede tardar unos minutos en aparecer.
- **Qué informa.** Los documentos nuevos, los modificados y los retirados (borrados o que se dejaron de compartir). Solo lo nota al correrlo.
- **Qué guarda.** Cada versión queda en PostgreSQL. Las anteriores se conservan, para poder mostrar en qué texto se basó una alerta.
- **Si algo falla, no cambia nada.** Pasa si un archivo no se puede leer, como un escaneo sin texto, o si Drive no devuelve ninguno.

Hace falta `DRIVE_CLAVE` en `.env`: la ruta de la clave .json de la cuenta de servicio. Conviene guardarla fuera del repositorio y de carpetas que se sincronicen con la nube.

## Importar interacciones

Los comentarios que los vendedores dejan en las cotizaciones de Odoo son la materia prima del Profiler (historia #5). Janus guarda una copia con el cliente, la cotización, la fecha y el autor.

```powershell
uv run janus-importar-interacciones
```

Cada corrida reemplaza la copia completa, sin guardar versiones. Si algo falla, queda la anterior.

Hace falta `ODOO_CLAVE` en `.env`: la clave de API del usuario `janus` de Odoo. Es de solo lectura y dura 90 días como máximo. Se renueva con `odoo/seed/seed_janus.py`, en la carpeta de InmoPlus.

Ese usuario tiene otra clave, `ODOO_CLAVE_COMENTARIOS`, para comentar en las cotizaciones. Todavía no la usa ninguna historia, y las importaciones no la reciben.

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
        principal ~~~ basep[("postgres-principal :5434<br/>políticas e interacciones")]
        api["api :8100<br/>pasos de la consulta"] --> embeddings["embeddings :8200<br/>textos a vectores"]
        api --> postgres[("postgres :5433<br/>conversaciones")]
        api --> qdrant[("qdrant :6333<br/>artículos y vectores")]
    end
    drive["Google Drive"] --> importar["janus-importar-politicas (a mano)"] --> basep
    odoo["Odoo"] --> interacciones["janus-importar-interacciones (a mano)"] --> basep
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

`src/janus/fuentes` entra a Google Drive y a Odoo y devuelve texto y registros, sin saber para qué se usan. Cada historia declara en sus `puertos.py` qué necesita y tiene su propio adaptador. La primera es `src/janus/principal/politicas`:

- `dominio.py`: el documento y la comparación entre lo leído y lo guardado.
- `puertos.py`: `FuenteDePoliticas`, que solo lee, y `RepositorioDeDocumentos`, la copia de Janus.
- `servicio.py`: el caso de uso, `importar`. No conoce Drive ni PostgreSQL.
- `adaptadores/`, `arranque.py` e `importar.py`: Drive y PostgreSQL, la conexión entre las partes y el comando.

`src/janus/principal/perfiles` repite esa forma con las interacciones de Odoo.

`src/janus/embeddings` es el motor de embeddings: no sabe de leyes, así lo puede usar otra historia. El chatbot está en `src/janus/consultas_legales`:

- `dominio.py`: artículos, etiquetas, filtro y revisión de citas. No depende de nada externo.
- `puertos.py`: lo que el servicio necesita de afuera.
- `grafo.py`: los cuatro pasos, en LangGraph.
- `adaptadores/`: Qdrant, PostgreSQL, el motor de embeddings, NVIDIA y la lectura del Código.
- `arranque.py`: conecta los puertos con los adaptadores.
- `api.py`, `cli.py` e `indexar.py`: las entradas.

Para sumar otra norma, se escribe una clase con `norma` y `leer()`, como `CodigoCivilYComercial`, y se agrega a `FUENTES` en `arranque.py`. Antes hay que cambiar las citas, que hoy identifican un artículo solo por su número.

Pruebas: `uv run pytest`. No usan la clave de NVIDIA ni el servidor de Qdrant. Las de PostgreSQL usan los de Docker y se saltean si no están. Además, la primera vez descargan un archivo de Hugging Face.

## Límites de esta versión

- La lista de conversaciones es una sola para quien use esta computadora. Todavía no se pueden borrar, renombrar ni buscar.
- Solo ley vigente: no contempla contratos que sigan reglas anteriores.
- Solo datos ficticios. Los [términos de prueba de NVIDIA](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) prohíben datos personales y uso en producción, y LangSmith guarda las consultas.
- No hay usuarios ni permisos: la página y las API solo escuchan en esta computadora.
