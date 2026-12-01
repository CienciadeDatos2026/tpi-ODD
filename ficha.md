## Equipo

- **Nombre del equipo:** ODD · O'Reilly-Driven Decision.
- **Equipo:** 9.
- **Situación:** 9 · Avisos a unificar o corregir.
- **Área:** Calidad del catálogo.

## 1. El problema en nuestras palabras

La responsable del catálogo tiene que decidir qué avisos son la misma propiedad y conviene unificar, qué inmobiliarias republican avisos para que parezcan nuevos y qué avisos tienen datos que se contradicen. Entran avisos todos los días por tres caminos (carga manual, feed automático de las inmobiliarias grandes y planillas de la red del NEA). El control de republicaciones es mensual.

Hoy el área es un equipo de pocas personas frente a cientos de miles de avisos: revisa denuncias de usuarios y no puede revisar todo a mano. Ningún camino de ingreso verifica si la propiedad ya estaba publicada. Entonces el comprador ve la misma propiedad repetida con precios distintos, las inmobiliarias que publican bien quedan abajo, y si se unifica mal una inmobiliaria pierde una publicación por la que paga. Tampoco hay pruebas sólidas para sancionar, y el área legal las exige.

## 2. El problema como problema de datos

El pedido combina tres problemas: resolución de entidades (identificar la misma propiedad), detección de secuencias de republicación y detección de contradicciones entre los campos y el texto. El principal es el de duplicados, porque los otros dos dependen de saber qué avisos son la misma propiedad.

| Problema | Entidad | Qué queremos estimar o descubrir |
| --- | --- | --- |
| **Duplicados** | Par de avisos (después se agrupan en una propiedad) | Si ambos avisos son la misma unidad física, con la evidencia que lo respalda |
| **Republicación** | Secuencia de baja y alta de una propiedad por una misma inmobiliaria | Si es una republicación, y si hay un motivo legítimo que la explique. La intención de engañar se verifica aparte |
| **Contradicciones** | Un aviso y sus afirmaciones sobre cada atributo | Qué afirmaciones son incompatibles, dónde aparecen y qué dato hay que verificar |

**"Misma propiedad" = la misma unidad inmobiliaria física.** Compartir edificio, dirección o coordenadas es evidencia parcial: no alcanza para decir que dos departamentos son la misma unidad. Casos que tratamos con cuidado: la misma unidad en venta y en alquiler (se relacionan, pero no se unifican), unidades parecidas dentro de un mismo edificio y lotes (nunca se unifican de forma automática).

**Momento de la predicción.** Los tres controles se hacen cuando el aviso entra (se registra una nueva alta), con lo que se sabe hasta ese momento:

- **Duplicados:** el aviso nuevo se compara contra los avisos activos. No necesita ventana de tiempo.
- **Republicación:** se mira si la misma propiedad fue dada de baja antes por la misma inmobiliaria, dentro de una ventana sospechosa que calibramos con el historial de publicación (valor provisorio: 30 días).
- **Contradicciones:** se revisa el aviso contra sí mismo (título, ficha y descripción). No necesita ventana de tiempo.

## 3. El costo de equivocarse

- **Falso positivo (unificar avisos distintos):** la inmobiliaria pierde una publicación paga y reclama. Es el error más caro.
- **Falso negativo (dejar duplicados):** el comprador sigue viendo repetidos. Pesa menos por caso.
- **Señalar como republicación algo legítimo:** riesgo legal. Una alerta no prueba una infracción; sancionar requiere evidencia que resista una discusión.

Priorizamos evitar que se unifiquen propiedades distintas, aunque queden duplicados sin resolver. Trabajamos con tres zonas: unificación automática (solo con confianza muy alta), revisión humana de los casos dudosos y no unificar. El primer prototipo no automatiza: manda las sugerencias a revisión, hasta validar el umbral.

**Cómo medimos si funciona** (las metas numéricas las acordamos con el área):

| Objetivo | Medida |
| --- | --- |
| Evitar unificaciones incorrectas | Precisión: de los pares que damos por iguales, cuántos lo son según la revisión |
| No ocultar duplicados omitidos | Recall sobre un conjunto de evaluación delimitado (no sobre todos los duplicados del país) |
| Encontrar contradicciones útiles | Proporción de alertas confirmadas, por atributo |
| Reconocer republicaciones | Proporción de secuencias señaladas que se confirman, separando los motivos legítimos |
| Ayudar a un equipo chico | Casos que llegan a revisión humana y casos confirmados por cada 100 revisados |

**Cómo obtenemos la evidencia.** No hay una lista de duplicados correctos, así que armamos una hoja de respuestas con técnicas distintas, y reportamos los resultados por separado:

- **Etiquetado a mano (base):** dos integrantes revisan pares de avisos parecidos por separado y resuelven las diferencias. Incluimos casos fáciles, difíciles (como unidades distintas del mismo edificio) y de los tres caminos de ingreso.
- **Copias fabricadas (complemento):** alteramos un poco avisos reales y vemos cuántas copias encuentra el método.
- **Pares trampa (complemento):** unidades distintas que se parecen, para ver cuántas veces se unifican por error.
- **Regla estricta (opcional):** si hace falta más volumen, marcamos como duplicados los pares casi idénticos. No se usa como única fuente para evaluar.

El recall se mide sobre los pares que revisamos, no sobre todos los duplicados reales del catálogo: los que el método nunca propone como candidatos no los vemos.

## 4. Hipótesis

Estas afirmaciones guían el reconocimiento y deberán contrastarse con los datos; no son resultados.

- La misma propiedad publicada por varias inmobiliarias comparte zona, superficie y ambientes, aunque el precio difiera algo.
- Existen avisos de una misma unidad con identificadores diferentes entre vías de ingreso. Lo verificaríamos revisando pares de fuentes distintas con evidencia de que corresponden a la misma unidad física.
- Los duplicados entre fuentes distintas son más difíciles de detectar que los de una misma fuente, por formatos y calidad distintos.
- Algunas altas posteriores a una baja corresponden a la misma unidad e inmobiliaria, aunque cambie el identificador del aviso. Lo contrastaríamos con las secuencias del historial y la identidad de la propiedad.
- Quien republica para subir en los resultados baja y vuelve a subir el mismo aviso en pocos días, con el mismo precio y de forma repetida. Un cambio real de precio o una corrección suele ser un motivo legítimo.
- La republicación se concentra en pocas inmobiliarias.
- Los errores más frecuentes en los avisos son los ambientes y la superficie.

**Qué esperamos encontrar en los textos:**

- Dirección, calle o nombre del edificio, piso o unidad, que ayudan a distinguir dos unidades del mismo edificio o a confirmar que dos avisos son el mismo.
- Ambientes, superficie y precio mencionados en la descripción, que pueden contradecir la ficha.
- Atributos ausentes en los campos estructurados que sí aparecen explícitamente en el título o la descripción. Lo verificaríamos comparando los campos incompletos con sus fragmentos de texto.
- Descripciones copiadas casi textuales entre avisos de distintas inmobiliarias, o reescritas con pocos cambios en una republicación.
- Expresiones como "reservado" o "precio rebajado" que explican bajas o cambios de precio.

**Supuestos que necesitamos verificar para avanzar:**

| Supuesto | Qué lo confirmaría o refutaría |
| --- | --- |
| Habrá atributos compartidos suficientes para comparar avisos de distintas fuentes | Esquemas, completitud de los campos y revisión de ejemplos del catálogo, el feed y la red del NEA |
| Será posible relacionar al menos parte de los eventos del historial con los avisos | Correspondencias verificadas entre identificadores y fechas; registrar también los eventos que no se puedan vincular |

## 5. Datos que no podemos usar

Usarlos sería hacer trampa sin darnos cuenta, porque no existen en el momento en que el aviso entra:

- Resultados de revisión humana, sanciones y descargos.
- Reclamos posteriores, consultas, visitas, reservas, operaciones y navegación: ocurren después de publicar.
- Bajas, altas y cambios de precio posteriores al momento de la predicción.
- Los mismos campos con los que armamos etiquetas por reglas, como única señal del modelo: sería circular.
- Al partir entrenamiento y evaluación, los avisos de un mismo grupo de duplicados deben quedar del mismo lado, o el modelo "ve" la respuesta.


## 6. Alcance

**Alcance establecido por el caso:** todo el país, integrando catálogo, feed de inmobiliarias y red del NEA. Se conservará la procedencia de cada registro y se documentarán las diferencias de cobertura entre fuentes.

**Fuentes complementarias propuestas:** historial de publicación para reconstruir bajas, altas y cambios; CRM si sus tablas permiten relacionar publicaciones e inmobiliarias. Se confirmarán las claves y la utilidad real al abrirlas.

**Recorte temporal E1:** se verificaron mínimos, máximos y fechas no interpretables por fuente en el [análisis de datos](docs/E1-ingenieria-datos/analisis-fuentes.md). El corte analítico de los sistemas internos es el 31 de julio de 2026; el catálogo también contiene bajas posteriores que no se consideran ocurridas al corte. Las fuentes conservan sus períodos y fechas de exportación diferentes.


## 7. Preguntas que todavía no sabemos responder

- ¿Qué campos permiten distinguir unidades dentro de un edificio? ¿Hay identificadores estables entre fuentes?
- ¿Qué variaciones de tipo de operación, unidad o publicación se consideran duplicado para el área?
- ¿Cómo se relacionan las fechas del catálogo, el feed, el NEA y el historial? ¿Una fila es un aviso, una versión o una observación?
- ¿Qué hechos distinguen una republicación legítima de un intento de aparentar novedad?
- Si dos inmobiliarias ofrecen la misma unidad, ¿se agrupan los avisos, se elige uno o se muestran ambas ofertas?
- ¿Qué contradicciones tienen prioridad y quién valida el valor correcto?
- ¿Qué tamaño y cobertura tendrá la muestra de evaluación? ¿Quién revisa y resuelve desacuerdos?
- ¿Qué precisión mínima, carga de revisión y costo de error acepta el área?
- ¿Cuándo estará disponible la política de publicación y qué evidencia exige para una intervención?


## 8. Qué datos necesitamos

**Estado de inspección E1:** se analizaron catálogo, feed, NEA, historial, las siete tablas CRM y reclamos. El [análisis y diccionario de fuentes reales](docs/E1-ingenieria-datos/analisis-fuentes.md) registra columnas, conteos, fechas, calidad y relaciones. El resto de fuentes sigue sin descargarse. La [ejecución de capas](docs/E1-ingenieria-datos/ejecucion-capas.md) registra resultados técnicos y límites de negocio.

| Fuente | Archivo o carpeta en `data/0-raw/` | Qué información necesitamos |
| --- | --- | --- |
| Catálogo de avisos | `catalogo_avisos.csv` | Identificadores, ubicación, superficie, ambientes, precio y moneda, tipo de propiedad, operación, título y descripción |
| Avisos del sistema anterior, si existen como fuente separada | Archivo por confirmar: el inventario no anuncia un CSV separado de avisos históricos | Los mismos atributos del catálogo y su correspondencia con el esquema actual |
| Feed de inmobiliarias | `feed_inmobiliarias/`; nombres de archivos mensuales por confirmar | Atributos comparables a los del catálogo, identificador original e inmobiliaria de origen |
| Red regional del NEA | `red_nea/`; nombres de planillas por confirmar | Atributos comparables a los del catálogo, ubicación y procedencia regional |
| Historial de publicación | `historial_publicacion.csv` | Identificador del aviso, tipos de evento, altas, bajas, cambios de precio y fechas; vínculo con la inmobiliaria si está disponible |
| Inmobiliarias y publicaciones del CRM | `crm_properati.sqlite`; nombres de tablas por confirmar | Identificadores y vínculos entre publicaciones e inmobiliarias; plan y fechas de alta y baja si están disponibles |

Todos los avisos pasan a un esquema común que conserva la fuente de origen y el identificador original. No damos por confirmada una clave de unión por tener el mismo nombre en dos fuentes. Para comparar precios y superficies también verificamos moneda, unidades, tipo de operación y fecha de observación.

**A evaluar:** captaciones en `crm_properati.sqlite` (si permiten vincular propiedades captadas por distintas inmobiliarias) y `reclamos.csv` (solo para medir si bajan las quejas relacionadas con el catálogo, nunca como variable de entrada al publicar).

**Descartadas inicialmente del modelo:** `usuarios.csv`, `navegacion/`, `campanias.csv`, `emprendimientos/` y `plan_obras_nea.csv`, sin uso directo previsto en este prototipo; `consultas/` y las tablas de visitas, reservas y operaciones de `crm_properati.sqlite`, porque sus eventos posteriores no están disponibles al dar de alta un aviso. Se hará igualmente un reconocimiento básico de todas las fuentes del paquete, como pide E0, y se justificará su inclusión o descarte en el inventario.

**Documentos internos y fuentes externas:** la política de publicación, los protocolos y el manual de tasación se anuncian para antes de la entrega 4; sus archivos y ubicación están pendientes de publicación. La política se incorporaría al RAG para recuperar reglas, sanciones y derecho a descargo. Tras la inspección de los datos en V1, se incorporó como fuente externa complementaria la serie histórica diaria del dólar oficial de venta de ArgentinaDatos (no MEP) (ingestada en Bronze con caché local y archivo de respaldo offline) para normalizar y comparar de forma homogénea los precios publicados en ARS y USD a la fecha de alta del aviso mediante un cruce por fecha hábil disponible (forward fill / ASOF join).

**Gold esperada:**

| Tabla | Una fila por |
| --- | --- |
| `avisos_unificados` | Aviso, con su fuente, grupo y propiedad canónica |
| `pares_candidatos` | Par de avisos, con score y zona de decisión |
| `eventos_republicacion` | Secuencia baja → alta, con inmobiliaria, fechas, diferencia de precio y evidencia |
| `flags_contradiccion` | Aviso y atributo, con fragmento de texto y severidad |
| `resumen_inmobiliaria_mes` | Inmobiliaria y mes, con republicaciones y duplicados |

## 9. Cinco preguntas de la gerencia

1. ¿Qué inmobiliarias republicaron más de cinco avisos este mes?
2. ¿Cuántos avisos activos son la misma propiedad publicada más de una vez, y de qué fuente vienen?
3. ¿Qué avisos tienen cantidades de ambientes o superficies contradictorias entre el título, la ficha y la descripción?
4. ¿Qué avisos de esta semana necesitan que los revise una persona?
5. ¿Qué inmobiliarias llegaron a riesgo de sanción ALTO, en qué mes, y cuántas de sus republicaciones de ese mes fueron dentro de los 30 días?

## 10. Qué aprendimos en E1 y E2 (actualización del 27/11/2026)

**Datos y pipeline (E1).** Corregimos errores de lectura de precios, fechas, textos e inmobiliarias del NEA ([detalle](docs/E1-ingenieria-datos/ejecucion-capas.md)). Siguen pendientes las coordenadas invertidas de parte del sur, algunos textos del feed, los grupos de propiedad (todavía heurísticos) y, sobre todo, que no se proponen pares entre catálogo y feed en CABA ni entre la red NEA y las otras fuentes.

**Evidencia (cambios respecto del plan).** Etiquetamos 400 pares: 100 revisados por dos personas (acuerdo 90 %, kappa 0,84 antes de resolver los desacuerdos) y 300 por una. Quedaron 314 utilizables y 86 `no_se`. No implementamos las copias fabricadas ni los pares trampa automáticos de la sección 3.

**Modelo (E2).** El modelo elegido (E11) logra un AP de 0,91 contra 0,71 de la regla del puntaje. Con probabilidad ≥ 0,78 la precisión es 0,96 y el recall 0,74, sobre estos candidatos y con el umbral elegido en los mismos datos. Una versión anterior usaba los días que ambos avisos estuvieron publicados a la vez, que dependen de bajas futuras (sección 5): se quitó esa variable. Mantenemos la revisión humana: todavía no hay unificación automática ([notebook](notebooks/E2-features-modelos/04_features_modelos.ipynb)).

**Sobre las hipótesis de la sección 4:**

| Hipótesis | Qué vimos |
| --- | --- |
| La misma propiedad comparte zona, superficie y ambientes, aunque el precio difiera algo | La distancia y la diferencia de precio son lo que más separa; muchos pares no informan superficie |
| Los duplicados entre fuentes son más difíciles | Indicio a favor: con probabilidad ≥ 0,78, 10 de los 23 duplicados no detectados son cruces entre fuentes, contra 18 de los 64 detectados. La muestra es chica |
| La republicación se concentra en pocas inmobiliarias | No la probamos. Sumar volumen y republicaciones previas al modelo de duplicados no lo mejoró (E07), pero responde otra pregunta |
| El texto distingue unidades del mismo edificio | En parte (E3): su probabilidad media bajó de 0,28 a 0,20, pero siguen siendo los falsos positivos al umbral propuesto, porque muchas copian el texto |

**Texto (E3, 28/11/2026).** Agregando al modelo comparaciones de descripciones, TF-IDF y pistas extraídas con reglas (piso, lote, códigos), el AP pasa de 0,91 (E2) a 0,96; con la misma familia de modelo y sin texto era 0,90. Con al menos 95 % de precisión en la muestra se encuentran 75 de 87 duplicados en lugar de 64, pero eligiendo el umbral sin mirar los pares donde se mide son unos 75 contra 55, con 5,1 pares distintos marcados como iguales contra 3,7. Como unificar mal es el error caro, sigue haciendo falta revisión humana. Probamos además embeddings con un modelo local: sobre E2 mejoran con poco margen (AP 0,94) y sobre el modelo con texto no aportan, porque casi todos los textos le parecen similares, incluso los de unidades distintas de un mismo edificio. La mejora es probablemente optimista: quienes etiquetaron leyeron esos mismos textos. Antes de usar los textos se ocultan los datos personales ([guía E3](docs/E3-nlp/README.md)).

## 11. Qué aprendimos en E4 (actualización del 28/11/2026)

**Qué hicimos.** Un asistente Text-to-SQL que responde en castellano sobre el modelo estrella, muestra el SQL y las filas, y se abstiene cuando los datos no alcanzan ([informe](docs/E4-text-to-sql/asistente.md)). No hicimos RAG: la política de publicación, que iba a alimentarlo (sección 8), no llegó con el paquete de datos. Si alguien pregunta por la política, el asistente responde que no está en los datos.

**Resultados.** Sobre 26 preguntas, incluidas las cinco de la gerencia, respondió bien entre el 96 % y el 100 %, según la corrida y el modelo. Detectó siempre las preguntas sin respuesta en los datos.

**Qué cambió respecto del plan.**
- El contexto del modelo sale del contrato de datos, que sumó un glosario del negocio y convenciones ("este mes" es julio de 2026, porque los datos terminan el 31/07).
- Dos errores del asistente vinieron de definiciones que no habíamos escrito: qué es `SIN_DATO` y si "publicada más de una vez" se mira entre avisos activos o en toda la historia. La pregunta 2 de la gerencia tenía dos lecturas posibles y no lo habíamos notado.

**Pendiente.** Sumar preguntas reales del área al conjunto de prueba, y el RAG cuando se publique la política.

## 12. Qué aprendimos en E5 (actualización del 01/12/2026)

**Qué hicimos.** Un agente para el área de catálogo ([guía](docs/E5-agentes/README.md)). Ante un pedido o un evento (el cierre de un mes, la llegada de avisos) usa el asistente Text-to-SQL de E4 o el modelo de duplicados de E3 y propone tareas de revisión o alertas de posible sanción. Qué acción corresponde a cada inmobiliaria lo fija una **matriz de criterios** escrita como reglas, con dos líneas que no se mezclan: **sanción**, que mira solo las republicaciones (C0 sin acción, C1 seguimiento, C2 revisión, C3 alerta, C4 alerta por reincidencia), y **calidad de datos**, que mira solo las contradicciones y como mucho pide a la inmobiliaria que corrija sus avisos (D0 sin acción, D1 corrección, D2 corrección prioritaria). El agente la cita, no la decide. Las alertas esperan la aprobación de una persona y, si se aprueban, solo abren el plazo de descargo. No unifica avisos ni sanciona. Cuando llega un lote de avisos nuevos, el código retiene los posibles duplicados (probabilidad de 0,73 o más según el modelo de E3) y una persona decide si son el mismo inmueble: el duplicado confirmado no se publica, pero no se borra, y cada decisión queda como etiqueta nueva para reentrenar el modelo. Ese estado se guarda aparte, no en Gold, porque Gold se recalcula y una decisión humana no. Se usa desde una página web local, que decide sola si resuelve cada pedido con reglas fijas o con el agente.

**Resultados.** En 31 casos, el modo automático acertó los 31, igual que el agente solo, con 44 llamadas al modelo en lugar de 80. Las reglas fijas solas acertaron 16: lo mismo en los eventos, pero fallaron los pedidos que hay que interpretar, y ante "no propongas una alerta…" propusieron una igual. Es el resultado después de corregir lo que mostró una primera corrida (30/31).

**Qué cambió respecto del plan.**
- El agente quedó para lo que no se puede programar de antemano: entender pedidos escritos por personas, encadenar pasos, respetar una negación y explicar. Para los eventos alcanza un flujo fijo.
- La pregunta de la sección 7 sobre qué distingue una republicación legítima tomó forma de criterio: evidencia fuerte si al menos el 80 % de las republicaciones del mes ocurren dentro de los 30 días, y reincidencia si hubo riesgo en los 3 meses anteriores. La política real no llegó: la matriz es una propuesta del equipo que tiene que validar el área.
- El agente afirmó una vez haber creado una tarea que no creó. Ahora el código compara la respuesta con el registro de acciones.
- La primera matriz usaba el riesgo MEDIO de Gold, que también sale de las contradicciones: Grupo Peralta estaba en MEDIO 12 de 13 meses con una sola republicación y entraba en el seguimiento como si republicara. Nadie validó esas alertas y suelen ser errores de carga, así que pasaron a la línea de calidad de datos. Con la sanción mirando solo republicaciones, el seguimiento C1 en 2026 aparece únicamente en mayo (14 inmobiliarias), mientras que en julio hay 134 en calidad de datos (50 prioritarias).

**Pendiente.** Validar la matriz con el área, medir la precisión de las alertas de contradicción, decidir si sus umbrales se ajustan por el tamaño de la inmobiliaria y sumar casos reales a la evaluación.

---

## Diagrama de flujo de datos

El diagrama representa el flujo previsto para las siguientes entregas. El primer prototipo envía las sugerencias a revisión humana; la unificación automática queda sujeta a validar los umbrales. La entrada del sistema anterior requiere confirmar si existe un archivo separado y los documentos internos se incorporarán cuando la cátedra los publique, antes de E4. La evidencia para una eventual sanción deberá revisarse según la política de publicación.

![Diagrama de flujo de datos: fuentes de avisos, historial e inmobiliarias hacia bronze, silver y gold, con salidas de unificación, revisión humana y evidencia para sanción](docs/imagenes/diagrama-flujo-datos.jpeg)
