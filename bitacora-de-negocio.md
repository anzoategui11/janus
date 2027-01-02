# Bitácora de negocio

Decisiones de InmoPlus sobre qué tiene que hacer Janus: qué opciones se le presentaron, cuál eligió y qué implica. Las decisiones técnicas no van acá.

La más reciente va arriba. Si una decisión cambia, se agrega una entrada nueva que nombra a la anterior, y la anterior no se borra.

## 02/01/2027 · Reporte para Wonder: todo en un .zip

**Historia:** #4, Sharing info with Wonder. Completa la entrada «Reporte para Wonder: qué lleva el reporte», del mismo día.

| Pregunta | Decisión de InmoPlus |
|---|---|
| ¿Cómo se descarga lo que se le manda a Wonder? | En un solo .zip, con el PDF del mes y los tres CSV. Reemplaza a la descarga del PDF solo |

## 02/01/2027 · Reporte para Wonder: sin resumen con IA

**Historia:** #4, Sharing info with Wonder. Cambia una decisión de la entrada «Reporte para Wonder: qué lleva el reporte», del mismo día.

| Pregunta | Decisión de InmoPlus |
|---|---|
| ¿Lleva un resumen escrito por IA? | No. Se saca después de haberlo probado |

**Qué implica:**

- El PDF empieza directamente por las cifras del mes. Lo demás del reporte no cambia.
- Ningún modelo de lenguaje recibe datos de este reporte.

## 02/01/2027 · Reporte para Wonder: qué lleva el reporte

**Historia:** #4, Sharing info with Wonder. Completa la entrada del mismo día sobre qué se mide y qué se comparte.

| Pregunta | Decisión de InmoPlus |
|---|---|
| ¿Cómo se llama la métrica de las consultas que reciben una cotización? | Tasa de cotización. Va al lado de la tasa de conversión |
| ¿Se muestra cuánto cuesta cada conversión? | Sí, por campaña. También cuánto cuesta cada consulta. Solo con el gasto en pauta, sin el abono de Wonder |
| ¿Qué se hace con "Portal web" y "Portal web 2"? | Se muestran separados, como están en Odoo, con una aclaración |
| ¿Cada cuánto se actualizan los datos? | Una vez por día. El tablero y los archivos dicen de cuándo son |
| ¿Qué se le manda a Wonder? | Un PDF de una o dos páginas sobre el mes elegido y tres CSV con los últimos 12 meses: consultas, campañas y orígenes |
| ¿Lleva un resumen escrito por IA? | Sí, un párrafo corto en el PDF. La persona lo puede editar antes de descargarlo |

**Qué implica:**

- Los costos están en pesos de cada fecha. Por la inflación, no conviene comparar los de años distintos, y el reporte lo aclara.
- El modelo que escribe el resumen recibe solo totales, nunca consultas individuales.
- Cada consulta conserva su identificador anónimo todos los meses, así Wonder puede ver cuándo se cierra una vieja.

## 02/01/2027 · Reporte para Wonder: qué se mide y qué se comparte

**Historia:** #4, Sharing info with Wonder.

| Pregunta | Decisión de InmoPlus |
|---|---|
| ¿Qué es una conversión? | Una consulta con la cotización confirmada. Las consultas que reciben una cotización se miden aparte |
| ¿Entran los casos legales? | No. Solo ventas y alquileres de propiedades |
| ¿A quién se le atribuye? | A la campaña que tiene la consulta. El origen se muestra como segundo desglose |
| ¿A qué mes corresponde? | Al mes en que llegó la consulta. Aparte se muestran las operaciones cerradas en el mes |
| ¿Qué puede ver Wonder? | Cantidades, porcentajes y lo que se gasta en su pauta. En los CSV, una fila por consulta con un identificador anónimo |
| ¿Quién usa el tablero? | Cualquier usuario de Janus, no solo el director de Ventas |
| ¿Quién manda los archivos? | Una persona de InmoPlus los descarga y los envía. Wonder no entra a Janus y Janus no manda correos |

**Motivo:** las consultas legales nunca tienen campaña, así que harían ver peores los resultados de Wonder. La Política de confidencialidad pide compartir con la consultora de marketing solo lo indispensable.

**Qué implica:**

- Los archivos no llevan nombres, datos de contacto, vendedores ni honorarios.
- Las consultas sin campaña figuran como "Sin campaña", y el reporte dice qué parte de las conversiones se puede atribuir.
- Los meses recientes siguen cambiando mientras haya consultas sin cerrar, y el reporte lo aclara.

## 30/12/2026 · Presupuestos: un buscador de propiedades similares, no un predictor de precios

**Historia:** #3, Budgeting.

**Pregunta:** ¿InmoPlus busca que Janus prediga el precio de una propiedad o que encuentre otras similares?

**Decisión de InmoPlus:** prefiere un buscador de propiedades similares. No apunta precisamente a un predictor de precios.

**Qué implica:** esa diferencia llevó a elegir la regresión lineal. Janus la usa para saber cuánto influye cada característica, y con eso busca las operaciones más similares.

## 30/12/2026 · Presupuestos: la similitud se mide característica por característica

**Historia:** #3, Budgeting. Precisa la entrada del 29/12/2026 sobre qué operaciones se muestran como similares.

**Pregunta:** ¿cómo se decide que dos operaciones son similares?

**Decisión de InmoPlus:** se compara cada característica y se suman las diferencias.

**Motivo:** al asesor no le sirve saber qué propiedades distintas valen lo mismo. Sí puede mirar un rango amplio de precios si cada opción se parece a la propiedad que está presupuestando.

**Qué implica:** que las operaciones mostradas tengan precios muy distintos entre sí no es un error.

## 30/12/2026 · Presupuestos: mostrar el nombre del cliente a todos los asesores

**Historia:** #3, Budgeting.

**Pregunta:** ¿un asesor puede ver el nombre de los clientes de otros asesores en las operaciones similares?

| Opción | Resultado |
|---|---|
| A. Sí, todos los clientes | **Elegida por InmoPlus** |
| B. No | Descartada |

**Motivo:** en Odoo ya es así. Todos los equipos de Ventas y de Legales tienen permiso para ver las cotizaciones de los demás.

**Qué implica:** Janus no muestra nada que el asesor no pueda buscar en Odoo. Si InmoPlus cambia ese permiso, hay que revisar esta decisión. La Política de confidencialidad pide que cada persona acceda solo a la información que necesita para su trabajo.

## 29/12/2026 · Presupuestos: qué operaciones se muestran como similares

**Historia:** #3, Budgeting. Completa la entrada del 28/12/2026, que dejó por definir qué es similar y qué es reciente.

| Pregunta | Decisión de InmoPlus |
|---|---|
| ¿Qué operaciones cubre? | Ventas y alquileres de propiedades. Los casos legales quedan afuera |
| ¿Contra qué se compara? | Solo contra operaciones del mismo tipo que se confirmaron |
| ¿Qué las hace similares? | Lo que más influye en el precio según los datos. Ninguna característica tiene que coincidir exacto |
| ¿Hasta cuándo es reciente? | No hay fecha límite: la fecha es una característica más |
| ¿Cuántas se muestran? | Hasta 5 |

**Motivo:** las canceladas quedan afuera porque pueden ser señal de que el precio estaba mal orientado.

**Qué implica:** Janus muestra el precio de cierre o el alquiler real de cada operación. No calcula promedios, rangos ni importes sugeridos, y no ajusta por inflación los alquileres viejos.

## 29/12/2026 · Alertas de políticas: primero las ve solo el asesor

**Historia:** #2, Internal policies.

**Pregunta:** ¿quién ve una alerta y desde cuándo?

| Quién | Cuándo la ve |
|---|---|
| Asesor | Desde que se genera |
| Subdirector y director | Si sigue abierta después de dos días hábiles. Si el asesor la cerró con un motivo, enseguida y en una lista aparte |
| Socios | Nunca |

**Motivo:** darle un voto de confianza al asesor.

**Qué implica:**

- El asesor tiene dos días hábiles para corregir la oferta antes de que la alerta les aparezca en Janus a sus superiores.
- También puede cerrarla con un motivo escrito, que se copia como nota interna en la cotización de Odoo.
- La alerta también se publica como nota interna en la cotización, en el mismo momento en que se genera. El cliente no la ve, pero sí cualquiera de InmoPlus que abra la cotización, incluidos los directores y los socios. Los plazos de la tabla valen para Janus, no para Odoo.

Se había propuesto que a los dos días hábiles la vieran los socios, e InmoPlus lo descartó.

## 29/12/2026 · Alertas de políticas: avisar recién en la segunda revisión

**Historia:** #2, Internal policies.

**Pregunta:** ¿cuánto tiempo tiene el asesor para corregir una oferta antes de que se genere la alerta?

**Decisión:** hasta la revisión siguiente. Janus genera la alerta solo si la oferta sigue sin cumplir la política en esa segunda revisión.

**Motivo:** dos horas no es demasiado si hay que enmendar una oferta.

**Qué implica:** la alerta llega dentro de unas dos horas hábiles desde el envío. Si el asesor corrige la oferta antes, no hay alerta.

## 29/12/2026 · Alertas de políticas: revisar las ofertas una vez por hora

**Historia:** #2, Internal policies.

**Pregunta:** ¿cada cuánto revisa Janus las ofertas enviadas?

| Opción | Resultado |
|---|---|
| A. Cada pocos minutos | Descartada |
| B. Una vez por hora, solo en horario laboral | **Elegida por InmoPlus** |

**Motivo:** evitar una alerta apresurada cuando el asesor cometió un error chico y está por corregirlo.

**Qué implica:** Janus revisa de lunes a viernes de 9 a 18, hora de Argentina, según el horario del Reglamento interno. Una oferta enviada fuera de ese horario espera hasta que Janus vuelva a revisar.

## 29/12/2026 · Alertas de políticas: avisar después de enviar la oferta, no antes

**Historia:** #2, Internal policies.

**Pregunta:** ¿Janus avisa que una oferta no cumple una política antes o después de que el cliente la recibe?

| Opción | Resultado |
|---|---|
| A. Antes | Descartada |
| B. Después | **Elegida por InmoPlus** |

**Motivo:** los usuarios no quieren que Janus interfiera demasiado.

**Qué implica:** Janus no frena ninguna oferta. El cliente puede recibir una que no cumple, y el asesor la corrige después.

## 28/12/2026 · Presupuestos: mostrar operaciones similares, no predecir

**Historia:** #3, Budgeting. El ejecutivo de cuentas pide ayuda para presupuestar a partir de operaciones pasadas similares.

**Pregunta:** cuando el ejecutivo arma un presupuesto, ¿qué le da Janus?

| Opción | Qué recibe el ejecutivo | Resultado |
|---|---|---|
| A. Predecir | Números calculados por Janus | Descartada |
| B. Mostrar antecedentes | Operaciones recientes y similares | **Elegida por InmoPlus** |

**Qué implica:** Janus no propone montos. Muestra los antecedentes y el ejecutivo define el presupuesto.

**Por definir:** qué hace que dos operaciones sean similares y hasta cuándo una operación cuenta como reciente.
