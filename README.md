# Janus

Infraestructura de IA para los procesos internos de InmoPlus. Tiene una página web con el chatbot de consultas legales (historia #1) y un programa principal con las demás. Ese programa avisa cuando una oferta no cumple una política interna (historia #2), busca operaciones parecidas a la de una cotización (historia #3), arma el reporte de marketing para Wonder (historia #4) e importa los comentarios sobre clientes (historia #5).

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

## Políticas y alertas

La dirección escribe sus políticas como siempre, en documentos de Drive. Janus propone reglas exactas a partir de ellos, un socio o un director las aprueba, y cada oferta que no las cumple genera una alerta.

1. **Leer.** `janus-importar-politicas` trae los documentos y el modelo separa lo que se puede comprobar de lo que no. Recibe solo el texto de la política, nunca datos de clientes ni de ofertas.
2. **Aprobar.** En la página Políticas cada regla aparece en una frase exacta, al lado de la cita de la que salió. Ninguna se aplica sin aprobación. Si el documento cambia, la regla aprobada sigue vigente hasta que se apruebe la nueva.
3. **Revisar.** Cada hora, de lunes a viernes de 9 a 18 de Argentina, Janus lee de Odoo las cotizaciones de Ventas enviadas y las compara con las reglas. En esta parte no interviene ningún modelo.
4. **Avisar.** Si la oferta sigue sin cumplir en la revisión siguiente, crea la alerta y deja una nota interna en la cotización, que el cliente no ve.

**Janus avisa después del envío, no antes, a propósito.** Quienes venden no quieren que se meta demasiado en su trabajo: no frena ofertas ni pide permiso, y da al menos una hora para corregir un error sin que quede registrado.

### Qué puede ser una regla

La lista es cerrada, y está en `politicas/dominio/reglas.py`. Lo que no entra queda como "no automatizable", con la cita y el motivo. "Dentro de lo razonable" no se convierte en un número.

| Dato de la oferta | Ejemplo |
|---|---|
| Honorarios | Distintos del 4% del precio, en compraventa comercial |
| Meses de validez | Más de 2 |
| Asesor de licencia el día del envío | Sí |
| Asesor del equipo que corresponde a la operación | No |

El código rechaza una regla mal armada, con una cita que no está en el documento o con un número cuando la cita no dice ninguno. No puede saber si el modelo entendió bien la frase: para eso está la aprobación.

### Quién ve cada alerta

- **El asesor de la oferta**, desde el principio. La puede cerrar con un motivo escrito, como "Excepción a la tabla de fees aprobada por Ernesto".
- **Su subdirector y su director**, a los dos días hábiles si sigue abierta. También la pueden cerrar, con motivo. Las que cerró el asesor las ven enseguida, en la lista de cerradas.
- **Los socios**, nunca.

Si la oferta no tiene asesor, o ya no está en el organigrama, la ve enseguida la dirección de Ventas.

El motivo se copia como nota interna en la cotización.

### Cuando algo cambia

- **La oferta se corrige.** La alerta se cierra sola.
- **Se modifica y sigue sin cumplir la misma política.** Se actualiza la misma alerta.
- **Se modifica y no cumple otra política.** Se crea otra alerta, también con su hora de margen.
- **Se cancela.** Sus alertas se cierran. Si se vuelve a enviar, se revisa de nuevo.
- **Cambia una regla.** Vale para las ofertas nuevas o modificadas. Las ya revisadas no se vuelven a mirar por eso. Una política que se aprueba por primera vez sí se aplica a todas las que siguen enviadas.
- **Se retira una regla.** Sus alertas siguen abiertas mientras la oferta no cambie, y se cierran cuando cambia.
- **Falta un dato.** Queda como "No se pudo comprobar", nunca como correcta.

De cada oferta se guarda solo la última versión. La alerta conserva los valores que no cumplían.

### Ponerlo en marcha

Hacen falta `NVIDIA_API_KEY`, `DRIVE_CLAVE`, `ODOO_CLAVE` y `ODOO_CLAVE_COMENTARIOS` en `.env`. El usuario `janus` de Odoo tiene que poder leer los renglones de las cotizaciones y las licencias.

```powershell
docker compose up -d --build principal
uv run janus-importar-politicas
```

Después se aprueban las reglas en <http://127.0.0.1:8080/politicas.html>. Para no esperar a la próxima hora está `uv run janus-revisar-ofertas`, que respeta el mismo margen.

## Presupuestos

Un asesor quiere una idea de cuánto cerró una propiedad como la suya. Janus le muestra hasta cinco operaciones confirmadas, las más parecidas, con el precio real de cada una. No interviene ningún modelo de lenguaje.

Se puede pedir de dos formas:

- **En la web.** En <http://127.0.0.1:8080/presupuestos.html> se escribe el número de la cotización.
- **En Odoo.** Se etiqueta a Janus en una nota de la cotización. Contesta con otra nota interna, que le avisa a quien preguntó. Alcanza con la etiqueta: no lee lo que dice la nota.

### Cómo elige

1. Lee de Odoo las operaciones confirmadas del mismo tipo: venta o alquiler, residencial o comercial.
2. Entrena con ellas una regresión múltiple sobre el precio. Así aprende cuánto lo cambia cada variable: superficie, barrio, tipo de propiedad, antigüedad y fecha.
3. Compara la propiedad con cada operación, variable por variable, y suma las diferencias. Las cinco sumas más chicas son las que muestra, de la más parecida a la menos parecida.

Ninguna variable tiene que coincidir, y no hay fecha límite. Se entrena de nuevo en cada pedido, que tarda alrededor de medio segundo, así que siempre usa los datos del momento. Cómo se eligió el modelo está en el repositorio `janus-experiments`. Para cambiarlo alcanza con otra clase que cumpla `ModeloDeParecido`.

- **No sugiere un precio.** Tampoco muestra promedios, rangos ni el precio que estima la regresión.
- **No ajusta los alquileres por inflación.** Son los de cada fecha.
- **Si a la ficha le falta un dato**, compara con los demás y lo dice.
- **Si una operación pasada no dice el precio de cierre**, queda afuera. El publicado en la ficha no es lo que se pagó.
- **Los casos legales y las tasaciones** quedan afuera, y lo dice.

### El aviso de Odoo

Una regla de Odoo le avisa a Janus apenas alguien lo etiqueta. Janus busca entonces todas las etiquetas sin responder que un usuario interno haya puesto en una cotización, y las contesta. También lo hace al arrancar, porque Odoo no repite un aviso que falló. Si algo no se pudo responder, vuelve a probar durante unos veinte minutos y después con el próximo aviso.

La regla se crea con `odoo/seed/seed_aviso_janus.py`, en la carpeta de InmoPlus. Usa las mismas claves que las alertas, `ODOO_CLAVE` y `ODOO_CLAVE_COMENTARIOS`.

## Reporte de marketing

Wonder, la consultora de marketing, necesita saber cuántas consultas trae cada campaña y cuántas se concretan. En <http://127.0.0.1:8080/marketing.html> cualquier usuario elige un mes, revisa los resultados y descarga un PDF y tres CSV para mandarle. Janus no manda nada.

1. **Copiar.** Todos los días desde las 6 de la mañana, Janus lee de Odoo las consultas de los cuatro equipos de Ventas, sus cotizaciones y la pauta de Wonder. Si a esa hora estaba apagado, copia al arrancar. Si falla, conserva la copia anterior y reintenta cada 15 minutos. `uv run janus-copiar-marketing` la hace en el momento.
2. **Calcular.** El tablero, el PDF y los CSV salen del mismo cálculo, en `marketing/dominio.py`.
3. **Resumir.** Si la persona lo pide, un modelo propone un párrafo para el PDF. Recibe solo totales.

### Cómo se cuenta

- **Conversión** es una consulta con la cotización confirmada, aunque en Odoo figure como perdida. La **tasa de cotización** mide aparte las que recibieron una cotización. Un borrador no cuenta y una cancelada sí, porque Odoo no dice si se canceló antes de enviarla.
- **La campaña de la consulta se lleva todo el crédito.** Eso no prueba que la consulta haya llegado por ella.
- **Cuenta en el mes en que llegó la consulta.** Los meses recientes suben a medida que se cierran operaciones.
- **El costo usa solo la pauta**, sin el abono ni IVA. Las compras no dicen de qué campaña son: se suman los meses de la estación que dice el nombre, y "Wonder - Verano 2027" va de diciembre de 2026 a febrero de 2027. Si el nombre no dice estación y año, no hay costo.

### Qué no ve Wonder

El título de la consulta, el contacto, las notas, el vendedor y los importes de las cotizaciones no se le piden a Odoo, así que no pueden aparecer por error. El número de la consulta se cambia por un identificador calculado con `MARKETING_CLAVE`. Es el mismo en todos los reportes, mientras no cambie esa clave.

### El control del resumen

El código rechaza un resumen con una cantidad que no está en los totales. No detecta una cifra correcta usada mal. Por eso los extremos y si el mes puede seguir subiendo los calcula el código, y el texto se puede editar antes de descargar.

### Ponerlo en marcha

Hace falta `MARKETING_CLAVE` en `.env`; `.env.example` dice cómo crearla. Con `NVIDIA_API_KEY` se puede pedir el resumen. El usuario `janus` de Odoo tiene que poder leer las consultas de Ventas y las compras a Wonder.

## Importar políticas

Las políticas de InmoPlus están sueltas en su Google Drive, en .docx, .txt y .pdf. Janus guarda una copia propia, tal como están escritas, y después propone reglas para las que cambiaron. El modelo tarda unos segundos por documento.

```powershell
docker compose up -d postgres-principal
uv run janus-importar-politicas
```

- **Qué se importa.** Lo que se comparta, como lector, con la cuenta de servicio de Janus. Compartir un archivo es la forma de elegirlo, y Janus no puede modificarlo. Un archivo recién compartido puede tardar unos minutos en aparecer.
- **Qué informa.** Los documentos nuevos, los modificados y los retirados (borrados o que se dejaron de compartir). Solo lo nota al correrlo.
- **Qué guarda.** Cada versión queda en PostgreSQL. Las anteriores se conservan, para poder mostrar en qué texto se basó una alerta.
- **Si falla la lectura de Drive, no cambia nada.** Pasa si un archivo no se puede leer, como un escaneo sin texto, o si Drive no devuelve ninguno. Si falla el modelo con un documento, se reintenta en la importación siguiente.

Hace falta `DRIVE_CLAVE` en `.env`: la ruta de la clave .json de la cuenta de servicio. Conviene guardarla fuera del repositorio y de carpetas que se sincronicen con la nube.

## Importar interacciones

Los comentarios que los vendedores dejan en las cotizaciones de Odoo son la materia prima del Profiler (historia #5). Janus guarda una copia con el cliente, la cotización, la fecha y el autor.

```powershell
uv run janus-importar-interacciones
```

Cada corrida reemplaza la copia completa, sin guardar versiones. Si algo falla, queda la anterior.

Hace falta `ODOO_CLAVE` en `.env`: la clave de API del usuario `janus` de Odoo. Es de solo lectura y dura 90 días como máximo. Se renueva con `odoo/seed/seed_janus.py`, en la carpeta de InmoPlus.

Ese usuario tiene otra clave, `ODOO_CLAVE_COMENTARIOS`, que permite escribir. Odoo no la puede limitar a los comentarios, así que el límite está en el código: solo la usan `NotasEnOdoo` y `EtiquetasEnOdoo`, que agregan notas internas y nada más.

## Contenedores

```mermaid
flowchart LR
    navegador["Navegador"] --> web
    cli["janus-chat (terminal)"] --> api
    indexar["janus-indexar (a mano)"] --> embeddings & qdrant
    ley["argentina.gob.ar"] --> indexar
    subgraph docker["Docker, en esta computadora"]
        web["web :8080<br/>entrega la página y reenvía"] --> api
        web --> principal["principal :8000<br/>políticas, alertas<br/>y presupuestos"]
        principal --> basep[("postgres-principal :5434<br/>políticas, ofertas,<br/>alertas e interacciones")]
        api["api :8100<br/>pasos de la consulta"] --> embeddings["embeddings :8200<br/>textos a vectores"]
        api --> basel[("postgres-legales :5433<br/>conversaciones")]
        api --> qdrant[("qdrant :6333<br/>artículos y vectores")]
    end
    drive["Google Drive"] --> importar["janus-importar-politicas (a mano)"] --> basep
    principal -- "lee ofertas, deja notas internas" --> odoo["Odoo"]
    odoo -- "avisa cuando etiquetan a Janus" --> principal
    importar --> nvidia
    odoo --> interacciones["janus-importar-interacciones (a mano)"] --> basep
    api --> nvidia["NVIDIA: redacta"]
    api -.-> langsmith["LangSmith: trazas"]
```

Cada imagen instala solo lo que usa. El modelo de embeddings viaja dentro de la suya y la clave de NVIDIA llega solo a la API del chatbot. Los puertos se abren únicamente para esta computadora.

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

La página está en `web/`, sin framework ni compilación. `nginx.conf` la entrega y reenvía `/api/legal/` al chatbot y `/api/principal/` al programa principal, así el navegador habla con una sola dirección.

Cada historia tiene su carpeta en `src/janus` y no importa nada de las otras. En qué contenedor corre lo dice el `Dockerfile`, no la carpeta. `src/janus/principal` solo arranca el programa principal con sus historias, y `src/janus/base.py` dice dónde está la base de ese programa.

`src/janus/fuentes` entra a Google Drive y a Odoo y devuelve texto y registros, sin saber para qué se usan. Cada historia declara en sus `puertos.py` qué necesita y tiene su propio adaptador. La más completa es `src/janus/politicas`:

- `dominio/`: las decisiones, sin nada externo.
  - `politica.py` y `ofertas.py`: los dos agregados, que cuidan sus propias reglas. Uno es la política, con el documento del que sale, su propuesta y lo vigente. El otro es la oferta con sus alertas.
  - `reglas.py`: la lista cerrada de datos y comparaciones, y cómo una regla mira una oferta.
  - `personas.py` y `calendario.py`: quién aprueba y quién conduce a quién, y el horario de Argentina.
  - `mensajes.py`: los comandos y los eventos.
- `servicio/`: los casos de uso. No conoce Drive, Odoo ni PostgreSQL.
  - `bus.py` y `manejadores.py`: quién atiende cada mensaje. Si falla un comando, se entera quien lo pidió. Si falla un evento, como publicar una nota, lo ya guardado queda y se reintenta.
  - `casos_de_uso.py`: `importar`, `interpretar` y `revisar_ofertas`.
  - `consultas.py`: qué alertas ve cada persona.
- `puertos.py`: lo que necesita de afuera, incluida la unidad de trabajo: una transacción por agregado.
- `adaptadores/` y `arranque.py`: Drive, Odoo, NVIDIA y PostgreSQL, y la conexión entre las partes.
- `api.py`, `importar.py` y `revisar.py`: las entradas.

`src/janus/perfiles` repite esa forma con las interacciones de Odoo. Como es chica, el dominio y el servicio son un archivo cada uno.

`src/janus/presupuestos` también es chica. El modelo que mide el parecido es un puerto del dominio, y la regresión está en `adaptadores/regresion.py`.

`src/janus/marketing` sigue la misma forma. `presentacion.py` escribe los totales que recibe el modelo y controla lo que devuelve. El PDF y los CSV están en `adaptadores/`.

`src/janus/embeddings` es el motor de embeddings: no sabe de leyes, así lo puede usar otra historia. El chatbot está en `src/janus/consultas_legales`:

- `dominio.py`: artículos, etiquetas, filtro y revisión de citas. No depende de nada externo.
- `puertos.py`: lo que el servicio necesita de afuera.
- `grafo.py`: los cuatro pasos, en LangGraph.
- `adaptadores/`: Qdrant, PostgreSQL, el motor de embeddings, NVIDIA y la lectura del Código.
- `arranque.py`: conecta los puertos con los adaptadores.
- `api.py`, `cli.py` e `indexar.py`: las entradas.

Para sumar otra norma, se escribe una clase con `norma` y `leer()`, como `CodigoCivilYComercial`, y se agrega a `FUENTES` en `arranque.py`. Antes hay que cambiar las citas, que hoy identifican un artículo solo por su número.

Pruebas: `uv run pytest`. No usan la clave de NVIDIA ni el servidor de Qdrant. Las de PostgreSQL usan los de Docker y se saltean si no están. Además, la primera vez descargan un archivo de Hugging Face. Queda en `.cache/fastembed`, que se puede borrar: se vuelve a descargar.

## Límites de esta versión

- La lista de conversaciones es una sola para quien use esta computadora. Todavía no se pueden borrar, renombrar ni buscar.
- Solo ley vigente: no contempla contratos que sigan reglas anteriores.
- Solo datos ficticios. Los [términos de prueba de NVIDIA](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) prohíben datos personales y uso en producción, y LangSmith guarda las consultas.
- En Políticas y Alertas se elige "Ver como" en una lista. No es seguridad: cualquiera puede elegir a otra persona, y ese nombre queda registrado en aprobaciones y motivos.
- Janus no guarda los reportes que se descargan. Si se pide otra vez el mismo mes, los números pueden haber cambiado.
- Solo se revisan las cotizaciones de Ventas. Las de Legales quedan para más adelante.
- Odoo no guarda cuándo se envió una cotización. Janus toma su última modificación cuando la ve enviada por primera vez, así que puede ser unas horas posterior al envío. Para las que ya estaban enviadas al empezar usa la fecha de la cotización.
- Si una cotización tiene varios servicios de Ventas, se revisa solo el primero.
- En Presupuestos, cualquiera que abra la página ve los nombres de todos los clientes, como ya pasa en Odoo.
- Si una cotización tiene varias propiedades, se buscan operaciones parecidas a la primera.
- Los feriados cuentan como días hábiles.
- Si una cotización en dólares no dice el tipo de cambio, se usa el de `PESOS_POR_DOLAR`, que es inventado.
- No hay usuarios ni permisos: la página y las API solo escuchan en esta computadora.
