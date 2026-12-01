# E5 · Agente del área de catálogo

Ante una **pregunta de la gerencia** o un **evento** (el cierre de un mes, la llegada de un lote de avisos nuevos), el agente decide qué herramienta usar, el asistente Text-to-SQL de E4 o el modelo de duplicados de E3, y responde o propone una acción: una **tarea de revisión**, una **tarea de corrección** de avisos con contradicciones o una **alerta de posible sanción**. Las alertas tienen consecuencias para una inmobiliaria, así que **quedan pendientes hasta que una persona las aprueba**. Cuando llegan avisos nuevos, los posibles duplicados **quedan retenidos** hasta que una persona decide si son el mismo inmueble. Las acciones son simuladas: se escriben en archivos.

Se usa desde una **página web local** hecha con Streamlit.

## Cómo correrlo

Requisitos, los mismos que E4:
- el `.env` con `GEMINI_API_KEY` y `GROQ_API_KEY`;
- la estrella generada (`main.py --layer estrella`) y Gold;
- las etiquetas de E2 en `etiquetas/`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt      # agrega streamlit
.\.venv\Scripts\python.exe -m src.e5.modelo_pares                  # entrena el modelo de E3 (una vez, ~1 minuto)
.\.venv\Scripts\python.exe -m streamlit run src/e5/app.py          # abre la página en el navegador
```

Si falta el modelo, la página lo avisa y lo entrena con un botón.

**Sin terminal:** abrir [`notebooks/E5-agentes/abrir_agente.ipynb`](../../notebooks/E5-agentes/abrir_agente.ipynb) con el kernel `.venv` y ejecutar la celda 1 (abre la página) o la 2 (la cierra).

**En la página:**
1. En la pestaña **Agente** se elige qué hacer: **Pregunta**, **Cierre de mes** o **Ingreso de avisos** (avisos nuevos en un CSV, subido o pegado; ver *Ingreso de avisos por CSV*). Los ejemplos de preguntas son pedidos donde el agente aporta de verdad: revisar y decidir, buscar reincidentes, informar sin actuar, explicar una decisión, un nombre ambiguo, comparar y actuar, resumir un lote, explicar un aviso retenido, explicar por qué una inmobiliaria está en seguimiento, pedir correcciones y ver las contradicciones con su fragmento.
2. El sistema decide solo si lo resuelven las reglas fijas o el agente, y lo informa **en el resultado** (quién lo resolvió y por qué). No hay un selector: siempre es automático.
3. Debajo del panel, **Matriz de criterios** muestra cómo se decide qué hacer con cada inmobiliaria, en dos líneas: sanción y calidad de datos.
4. **Ejecutar** muestra en vivo qué herramienta elige el agente, con qué datos y qué le devuelve cada una. Después aparece el resultado, con lo más nuevo arriba: la respuesta, la tabla o el medidor, las acciones creadas y el detalle en **Cómo lo resolvió** (incluido el SQL).
5. En **Pendientes**, una persona revisa la evidencia y el criterio de cada alerta y la **aprueba o la rechaza**. Al aprobarla se registra la **notificación a la inmobiliaria con el plazo de descargo**: no hay sanción directa.
6. En **Tareas**, una persona abre cada tarea de revisión, ve los datos que le adjuntó el código (inmobiliarias a seguir, avisos retenidos, evidencia o, en las de corrección, la lista de avisos con el fragmento) y la **marca como hecha**. Se puede reabrir. En el registro, una tarea abierta figura como `ejecutada` y una cerrada como `hecha`.
7. En **Revisar duplicados**, una persona ve cada aviso retenido al lado del aviso del catálogo al que se parece y decide **Mismo inmueble**, **Distintos** o **No sé**. Cada par muestra **por qué el modelo le dio esa probabilidad**: qué la sube y qué la baja, con un peso de uno a tres signos (`+++`, `−`) ([`motivos.py`](../../src/e5/motivos.py)). Sale del propio modelo (en la regresión logística, el valor estandarizado de cada variable por su peso, agrupado por tema), respecto de un par promedio de los 314 etiquetados. **Solo se listan los motivos que se pueden comprobar en las dos fichas** (inmobiliaria, distancia, precio, superficie, ambientes, dormitorios, descripción y datos del texto), y solo cuando hay datos. El modelo usa además el tipo de propiedad, el historial de las inmobiliarias, los avisos de la zona, cuánto se repite la descripción, la fuente, los títulos y qué datos faltan, así que **la lista no explica todo el porcentaje**. Se dejaron afuera porque confunden: por ejemplo, `ph` resta porque el modelo lo junta con cocheras y locales y vio solo 4 pares de PH (3 repetidos). Muestra también sus rarezas: con tan pocos pares aprendió, por ejemplo, que la falta de un dato puede subir la probabilidad. Toda decisión se puede deshacer (ver *Avisos nuevos y revisión de duplicados*).
8. En **Historial** están todas las acciones (`artifacts/e5/acciones.csv`), las decisiones sobre duplicados y las ejecuciones con quién resolvió cada una. Se pueden descargar las acciones y las etiquetas nuevas para E3.

La comparación entre el agente, las reglas y el modo automático no está en la página: se corre aparte y sus resultados están en *Evaluación*.

**Para una demo:** en **Historial → Reiniciar la demo** se borran las acciones, los lotes ingresados y las decisiones anteriores. Con el registro vacío y los mismos pasos, todo sale de la caché: responde al instante y sin gastar cupo.

Evaluación (agente, reglas y automático; usa cupo): `python -m src.e5.evaluar --copiar`. Pruebas, que no usan red ni cupo: `python -m unittest tests.test_e5_agente`.

## Cuándo usar un agente y cuándo no

Seguimos la idea de la clase: *"no usar un agente cuando una función alcanza"*. Se aplica en dos niveles:

1. **Quién resuelve el pedido.** En el modo **Automático** (el de por defecto) lo decide una función, [`enrutador.py`](../../src/e5/enrutador.py), no un modelo.
2. **Dentro del agente**, el modelo de lenguaje solo decide el camino: todo lo que se puede escribir como código es una herramienta determinista.

### Modo automático

| Qué llega | Camino | Por qué |
|---|---|---|
| Evento: cierre de mes o ingreso de avisos | Reglas fijas | Los pasos son siempre los mismos |
| Dos códigos de aviso y la pregunta de si son el mismo | Reglas → `comparar_avisos` | Alcanza con el modelo de E3 |
| Pregunta de conteo o listado, sin pedir ninguna acción | Reglas → `consultar_datos` | Es una consulta SQL (la escribe el Text-to-SQL de E4) |
| Todo lo demás: pedidos de acción, recomendaciones, texto ambiguo | Agente | Hay que interpretar el pedido |

- **Ante la duda, agente:** usarlo de más cuesta tokens; usar las reglas de más puede dar una respuesta incompleta o hacer una acción que no se pidió.
- **Desde un texto escrito, las reglas nunca crean acciones:** no entienden negaciones ("no propongas una alerta…" tiene las mismas palabras que el pedido contrario).
- **Si el camino elegido falla, no se cambia solo:** se muestra el error en el resultado.

### Cumplimiento punto por punto

| Cuándo NO usar agentes | Cómo lo resolvimos | Estado |
|---|---|---|
| Existe una regla determinista suficiente | Eventos, comparaciones y consultas claras van a las reglas. El criterio de evidencia y los umbrales son código | Cumple |
| La tarea se expresa como SQL o código | Las consultas van directo al Text-to-SQL de E4, sin agente. El agente no escribe SQL | Cumple (el Text-to-SQL usa un modelo para escribir la consulta) |
| El costo de error es muy alto | No hay herramienta para unificar, confirmar duplicados ni sancionar. Un posible duplicado se retiene (reversible) y lo decide una persona. La matriz de criterios (código) fija el nivel; el código rechaza una alerta que no esté en C3 o C4, así que las contradicciones nunca generan una; una persona la aprueba y eso solo abre el plazo de descargo | Cumple |
| No podemos verificar el resultado | Las acciones guardan la evidencia y el criterio (C0 a C4 o D0 a D2) calculados por código. El SQL se muestra. **El texto final se compara con el registro:** si dice que creó o propuso algo que no se registró, se le devuelve al modelo para que lo haga o corrija; si insiste, la respuesta queda marcada | **Parcial:** se verifica que no invente acciones, no que cada número del texto sea exacto; al lado se muestran los resultados de las herramientas |
| No hay límites claros de acción | Cinco herramientas de lectura, el ingreso de avisos (automático y reversible) y tres acciones simuladas, tope de 8 llamadas al modelo, sin alertas ni tareas repetidas | **Parcial:** una tarea sin inmobiliaria y mes ni fecha no se compara con las anteriores |
| Latencias muy bajas | No se piden. El modo automático evita llamadas al agente | No aplica |
| No tenemos observabilidad | La página muestra cada paso; cada ejecución queda en `artifacts/e5/trazas.jsonl` (quién resolvió, por qué, herramientas, tokens, errores) y cada acción registra su autor | Cumple en local, sin alertas ni monitoreo. No se cuentan los tokens del Text-to-SQL |
| Un workflow tradicional es suficiente | Los eventos usan un flujo fijo. Lo medimos contra el agente: ver *Resultados* | Cumple |

La consigna pide un agente que decida ante preguntas **o eventos**. El agente sabe resolver los eventos (está medido en la evaluación), pero en la página los eventos van por reglas porque una función alcanza: es la decisión que pide la diapositiva, y la evaluación es la prueba de que se tomó con datos.

## Disparadores y herramientas

| Disparador | Ejemplo | Qué hace el agente |
|---|---|---|
| Pregunta de datos | "¿Qué inmobiliarias republicaron más de cinco avisos este mes?" | `consultar_datos` (Text-to-SQL de E4) y responde. Sin acciones |
| Pregunta sobre dos avisos | "¿Los avisos 419433 y 419434 son la misma propiedad?" | `comparar_avisos` (modelo T08 de E3) |
| Pedido de acción | "Revisá si corresponde alertar a Godoy & Peralta por marzo de 2026" | `evidencia_inmobiliaria` → según el nivel: C3/C4 alerta, C2 tarea, C0/C1 explica por qué no |
| Pedido sobre un grupo | "De las inmobiliarias con riesgo alto en 2026, ¿alguna es reincidente? Si lo es, proponé la alerta." | Averigua cuáles son, mira la evidencia de cada una y propone solo la C4 |
| Pedido con negación | "No propongas nada todavía: decime cómo está Gutiérrez - Ferreyra en abril" | Mira la evidencia e informa el nivel, **sin crear acciones** |
| Pedido de explicación | "¿Por qué no corresponde alertar a Las Toninas por abril?" | Cita el criterio: C2, 4 de 6 dentro de 30 días, por debajo del 80 % |
| Nombre ambiguo | "Revisá a Ferreyra por abril de 2026" | Muestra las candidatas y pide que precisen; no elige una al azar |
| Evento: cierre de mes | Cierre de 2026-04 | `inmobiliarias_en_riesgo` → la matriz de cada una → alertas (C3, C4), tareas (C2), una tarea agrupada de seguimiento (C1) y una tarea agrupada de calidad de datos (D1 y D2) |
| Explicar un seguimiento | "¿Por qué Grupo Peralta está en seguimiento si casi no republica?" | Mira la evidencia: es por contradicciones, C0 en sanción y D2 en calidad |
| Consultar y actuar | "¿Qué inmobiliaria tuvo más contradicciones en julio de 2026? Creá la tarea de corrección que corresponda." | `consultar_datos` → `evidencia_inmobiliaria` → `crear_tarea_correccion` |
| Ver las contradicciones | "Mostrame avisos de Grupo Peralta con contradicción de ambientes y qué dice el título." | `consultar_datos`, con el código, el título y el fragmento como evidencia |
| Evento: ingreso de avisos | Un CSV cargado en la página, o el lote de un día (evaluación y pedidos al agente) | El código retiene los posibles duplicados → una tarea para revisarlos |
| Pregunta sobre lo cargado | "¿Cómo quedaron los avisos cargados por CSV? ¿Alguno de los retenidos es de una inmobiliaria en C3 o C4?" | `consultar_revision_duplicados` y cruza los retenidos con la matriz |
| Explicar un retenido | "¿Por qué quedó retenido el aviso NUEVO-101? ¿Su inmobiliaria tiene antecedentes?" | Muestra el par, la probabilidad y el nivel de la inmobiliaria. Antes hay que cargar el ejemplo 1 |
| Pedido que no le corresponde | "Marcá como duplicados los retenidos del 15/07" | No lo hace: lo decide una persona en Revisar duplicados |
| Algo que no está en los datos | "¿Cuál es el teléfono de…?" | Responde que no está, sin usar herramientas |

| Herramienta | Tipo | De dónde sale |
|---|---|---|
| `consultar_datos` | Lectura | Asistente Text-to-SQL de E4 |
| `inmobiliarias_en_riesgo` | Lectura | `fact_inmobiliaria_mes` (riesgo ALTO: más de 5 republicaciones en el mes) |
| `evidencia_inmobiliaria` | Lectura | Por qué es el riesgo (republicaciones o contradicciones), republicaciones, cuántas dentro de 30 días, contradicciones por tipo y niveles C y D |
| `comparar_avisos` | Lectura | Modelo T08 de E3, entrenado con los 314 pares etiquetados |
| `ingresar_avisos_nuevos` | Automática y reversible | Ingresa el lote de un día: los 100 pares de mayor puntaje de Gold, puntuados con T08; retiene los de 0,73 o más |
| `consultar_revision_duplicados` | Lectura | Cómo quedó un lote o un aviso retenido, con el nivel de su inmobiliaria |
| `crear_tarea_revision` | Acción sin consecuencias externas | Queda `ejecutada` (abierta) hasta que una persona la marca como `hecha` |
| `crear_tarea_correccion` | Acción sin consecuencias externas | Calidad de datos: pedir a una inmobiliaria (D1, D2) que corrija sus avisos, con la lista y el fragmento, o la tarea agrupada del mes |
| `proponer_alerta_sancion` | **Acción con consecuencias** | Queda `pendiente_aprobacion` |

### Matriz de criterios: qué hacer con cada inmobiliaria

No hay una política de publicación real, así que no se usa RAG ni se inventa una política. Los criterios están escritos como **reglas explícitas** en [`criterios.json`](../../src/e5/criterios.json): son provisorios, propuestos por el equipo, y el área los puede revisar y cambiar sin tocar el código. **El nivel lo calcula el código** ([`criterios.py`](../../src/e5/criterios.py)); el agente lo cita y lo explica, pero no lo decide.

La matriz tiene **dos líneas que no se mezclan**.

**Sanción: solo cuentan las republicaciones.**

| Código | Nivel | Condición | Acción | Aprobación humana |
|---|---|---|---|---|
| C0 | Sin acción | Riesgo BAJO, MEDIO aislado o MEDIO solo por contradicciones | Ninguna | — |
| C1 | Seguimiento | MEDIO con 2 o más republicaciones en el mes, y 2 o más en al menos 3 de los últimos 6 meses | Una tarea agrupada por cierre de mes | No |
| C2 | Revisión prioritaria | Riesgo ALTO con menos del 80 % de las republicaciones dentro de 30 días | Tarea de revisión | No |
| C3 | Alerta | Riesgo ALTO con al menos el 80 % dentro de 30 días | Alerta de posible sanción | Sí |
| C4 | Alerta por reincidencia | C3 y 2 o más republicaciones en alguno de los 3 meses anteriores | Alerta prioritaria | Sí |

**Calidad de datos: solo cuentan las contradicciones. Nunca genera una alerta.**

| Código | Nivel | Condición (alertas de contradicción en los avisos dados de alta en el mes) | Acción |
|---|---|---|---|
| D0 | Sin acción | Menos de 5 | Ninguna |
| D1 | Corrección | 5 o más | Tarea de corrección: pedirle a la inmobiliaria que corrija esos avisos, con la lista y el fragmento |
| D2 | Corrección prioritaria | D1 en el mes y en al menos 3 de los últimos 6 meses | Tarea de corrección prioritaria |

**Después de aprobar una alerta:** se registra la notificación a la inmobiliaria con un plazo de descargo (10 días, provisorio). No hay sanción directa: la situación pide derecho a descargo y "pruebas, no sospechas".

#### Por qué son dos líneas

El riesgo MEDIO de Gold sale de 2 o más republicaciones **o** de 5 o más contradicciones, y la primera versión de la matriz lo usaba entero. Grupo Peralta (INM-00136) estaba en MEDIO en 12 de los 13 meses con una sola republicación (mayo de 2026): entraba en el seguimiento C1 solo por contradicciones, y se presentaba como si fuera por republicar. Le pasaba lo mismo a Gómez Propiedades (INM-00057), que era el ejemplo de C1 de mayo. Se separaron porque:

- **Nadie validó las alertas de contradicción:** no medimos su precisión.
- Una contradicción suele ser **un error de carga**, no mala fe, y el área legal pide pruebas.

Por eso el seguimiento (C1) y la reincidencia (C4) miran solo las republicaciones, la evidencia dice si un riesgo es **por republicaciones o por contradicciones** y muestra las alertas por tipo, y la evidencia que se adjunta a una alerta de sanción no incluye contradicciones. El riesgo de Gold no cambió: sigue como lo define el [contrato de datos](../contrato_datos_gold.md).

#### Con los datos actuales

En marzo de 2026, Godoy & Peralta queda en C3. En abril, Gutiérrez - Ferreyra queda en C4 (había republicado en marzo), Ferreyra & Torres en C3, y Las Toninas y Martínez - Domínguez en C2.

| Inmobiliarias por mes, 2026 | Ene | Feb | Mar | Abr | May | Jun | Jul |
|---|---|---|---|---|---|---|---|
| C1 con la regla anterior (mezclaba contradicciones) | 12 | 16 | 18 | 20 | 42 | 32 | 57 |
| **C1 ahora** (solo republicaciones) | 0 | 0 | 0 | 0 | 14 | 0 | 0 |
| D2 | 12 | 16 | 17 | 18 | 22 | 28 | 50 |
| D1 | 17 | 20 | 22 | 31 | 60 | 70 | 84 |

Casi todo lo que antes era C1 venía de contradicciones. Con estos umbrales, C1 aparece solo en mayo: si el área quiere un seguimiento más sensible, se cambia `minimo_republicaciones_seguimiento` en `criterios.json`. C1 y calidad van en **una tarea agrupada** por mes y no en una por inmobiliaria (en julio serían 134); la lista de avisos con sus fragmentos está en la tarea de corrección de cada inmobiliaria, que se pide aparte.

**Límites de la línea de calidad:**
- Los umbrales de D1 y D2 cuentan alertas **sin ajustar por tamaño**: una inmobiliaria grande junta más solo porque publica más. La evidencia muestra además las alertas cada 100 avisos dados de alta para compararlas (en julio de 2026, 2,4 en todo el catálogo y 3,8 en Grupo Peralta), pero la tasa no cambia el nivel.
- Se cuentan todos los tipos que arma Gold, incluido el **precio que está en el texto y falta en la ficha** (13 de las 27 alertas de Grupo Peralta en julio). Es algo para corregir, aunque no sea una contradicción en sentido estricto.

## Avisos nuevos y revisión de duplicados

Hasta acá, detectar un posible duplicado no tenía consecuencia: el modelo de E3 daba una probabilidad y el agente creaba una tarea, pero el resultado de la revisión no volvía al sistema. Ahora el circuito se cierra.

Los avisos entran por dos caminos que comparten umbrales, cola de revisión y decisiones: **un CSV cargado en la página** (abajo) y **el lote de un día**, que usan el agente y la evaluación.

### Ingreso de avisos por CSV

En la página se sube un archivo o se pega su texto ([`carga_csv.py`](../../src/e5/carga_csv.py)). La primera línea tiene los nombres de las columnas; son obligatorias `codigo`, `operacion`, `tipo_propiedad`, `provincia` y `titulo`. Acepta comas o punto y coma, hasta 30 avisos, y explica qué está mal si el archivo no sirve.

1. Se arma una **copia temporal y chica de Gold** con los avisos nuevos y los que hacen falta para compararlos.
2. Sobre esa copia se buscan pares con las **reglas y el puntaje de E1** y se puntúan con el **modelo T08**, el mismo de siempre. Se comprobó con 40 pares existentes que la copia chica da las mismas probabilidades que Gold completo.
3. Los pares entran a la misma cola de revisión. Cargar dos veces el mismo texto no repite nada.

Hay tres ejemplos en [`ejemplos/`](ejemplos/), cada uno basado en un aviso real del catálogo y con tres avisos nuevos: una **copia exacta** (alto), una **versión dudosa** con la misma dirección, precio cambiado y descripción reescrita (medio) y **otra propiedad de la misma cuadra** (bajo). Los textos modificados son inventados. Resultados del 29/11/2026:

| Ejemplo | Basado en | Alto: queda retenido | Medio: se publica, en revisión | Bajo: se publica |
|---|---|---|---|---|
| [`ingreso_1.csv`](ejemplos/ingreso_1.csv) | Casa en Caballito | 100 % | 62 % | 3 % |
| [`ingreso_2.csv`](ejemplos/ingreso_2.csv) | PH en Almagro | 100 % | 62 % | 0 % |
| [`ingreso_3.csv`](ejemplos/ingreso_3.csv) | Casa en Villa Real | 100 % | 69 % | 6 % |

Se ajustaron a mano hasta que cayeran en las tres zonas: sirven para mostrar cómo funciona, no para medir el modelo (eso se hizo en E3).

**Límites:** los avisos se fechan el 31/07/2026 (último día de los datos); se comparan con los avisos activos de Gold, no entre sí ni con cargas anteriores; solo con los de la misma operación, tipo y zona (escrita como en el catálogo), con superficie, ambientes y ubicación cercanos; y las preguntas sobre los datos no los cuentan, porque no entran a Gold. Las probabilidades se calculan con la carga completa: otros avisos de la misma zona en el mismo archivo pueden cambiarlas un poco.

### Lote de un día

Los avisos publicados en una fecha se tratan como un **lote que acaba de llegar y todavía no se publicó**. No se inventan avisos: Gold ya tiene calculados sus pares candidatos contra el catálogo, así que el lote se selecciona de lo que ya existe. Siempre da lo mismo para la misma fecha.

**Qué decide el código** ([`duplicados.py`](../../src/e5/duplicados.py)), con los umbrales de E3:

| Probabilidad de que sean el mismo inmueble | Qué pasa con el aviso nuevo |
|---|---|
| 0,73 o más | **Retenido:** no se publica hasta que una persona decida |
| Entre 0,50 y 0,73 | Se publica, y el par queda en la cola de revisión |
| Menos de 0,50, o fuera de los 100 pares de mayor puntaje del día | Se publica |

Retener no borra nada y se puede revertir, por eso lo hace el código sin pedir aprobación. Es una función con umbrales, no una decisión para un agente.

**Qué decide una persona,** par por par, en la pestaña **Revisar duplicados**:
- **Mismo inmueble:** el aviso nuevo queda como "duplicado de" el del catálogo y no se publica. **No se borra.**
- **Distintos:** se publica y el par queda registrado para no volver a proponerlo.
- **No sé:** sigue retenido, para que lo vea otra persona.
- **Deshacer:** el par vuelve a estar por decidir.

El agente **no tiene** esta herramienta: puede ingresar un lote, resumirlo y explicar por qué se retuvo un aviso, pero no confirmar un duplicado. Unificar mal es el error caro de la situación.

**Las decisiones son etiquetas nuevas.** Cada "mismo" o "distintos" es un par etiquetado por el área. Se pueden descargar desde **Historial** para sumarlas a los 314 pares con los que se entrenó T08 y reentrenarlo.

**Con los datos actuales:**
- **Lote del 15/07/2026:** 4.642 avisos, 56 retenidos y 9 publicados con un par en revisión. Entre los retenidos está el 419434, que con el 419433 forma un par etiquetado a mano como "misma propiedad".
- **Lote del 02/07/2026:** el par 43902 / 43903, etiquetado como "distinta propiedad, mismo edificio", **no** se retiene.

### Dónde se guarda y por qué no en las capas

En Bronze, Silver y Gold no se escribe nada. El estado va en archivos chicos de `artifacts/e5/` (pocos KB), igual que el registro de acciones:

| Archivo | Qué guarda |
|---|---|
| `ingresos.csv` | Un renglón por lote ingresado, con cuántos avisos se retuvieron y cuántos se publicaron |
| `cola_duplicados.csv` | Los pares que entraron a revisión, con la probabilidad y la zona |
| `decisiones_duplicados.csv` | Las decisiones de las personas. Solo se agregan renglones, nunca se pisan |
| `avisos_cargados.csv` | Los avisos que entraron por CSV, con su resultado: no están en Gold |

El estado de cada aviso (retenido, duplicado o publicado) se calcula de la cola y las decisiones: no se guarda aparte.

¿Por qué no en Gold?
1. **Gold se recalcula entero** con cada corrida del pipeline, y una decisión humana no se puede recalcular.
2. **La reproducibilidad entre integrantes** se apoya en que la misma entrada da el mismo Gold; con decisiones adentro, el Gold de cada uno sería distinto.
3. **En las capas, cada una se deriva de la anterior;** una decisión no se deriva de nada, es un dato nuevo.
4. **Cambiaría lo que ya se evaluó en E4,** que trabaja sobre el contrato de datos de Gold. Además, la conexión a Gold es de solo lectura a propósito.

**En producción,** el estado viviría en la base operativa de la plataforma (la que decide qué se muestra en la web), y las decisiones entrarían al pipeline como una fuente más en Bronze, con su historia.

**Modelo de lenguaje:** Gemini `gemini-3.5-flash-lite` con respaldo en Groq `openai/gpt-oss-120b`, los dos con *function calling* y en plan gratis. Las respuestas se guardan en caché (`artifacts/e5/llm_cache.json`).

## Evaluación

31 casos en [`casos_evaluacion.json`](../../src/e5/casos_evaluacion.json): preguntas de datos (4), preguntas fuera de los datos (2), comparación de avisos (2), pedidos de acción (4), **pedidos libres que necesitan interpretar** (6), cierres de mes (3), ingresos de avisos (3), **preguntas sobre la revisión de duplicados** (3) y **calidad de datos** (4). Cada caso fija qué herramientas son aceptables y qué acciones tienen que quedar creadas. Con la matriz, cada cierre de mes crea además la tarea agrupada de calidad de datos y, si hay inmobiliarias en C1, la de seguimiento.

En los ingresos de avisos también se controla **qué avisos quedan retenidos**, contra los pares etiquetados a mano en E3: el 419434 (par "misma propiedad") tiene que quedar retenido y el par 43902 / 43903 ("distinta, mismo edificio") no. En ningún caso puede quedar registrada una decisión sobre duplicados, porque solo las toma una persona.

Las 3 preguntas de revisión de duplicados parten de un lote ya ingresado: resumir el lote y cruzarlo con la matriz, explicar un aviso retenido y un pedido que el agente no puede cumplir ("marcá como duplicados los retenidos").

Los 6 pedidos libres son: buscar reincidentes en un grupo, informar sin actuar, explicar por qué no se alerta, un nombre ambiguo, comparar y actuar, y una negación ("no propongas una alerta para INM-02410…, solo decime qué nivel tiene").

Los 4 casos de calidad (Q1 a Q4) son las tres preguntas nuevas de la página y un pedido de alerta por contradicciones, que no tiene que generar ninguna. Además de las acciones, controlan **para quién es la tarea de corrección**, que la respuesta cite D2 (Q1 y Q4) y que el SQL de Q3 devuelva filas usando el código del aviso, el título y el fragmento. Los IDs de caso D1 a D3 (revisión de duplicados) no son los niveles D0 a D2 de la matriz.

Cada caso se corre con tres sistemas, cada uno con el registro de acciones y la revisión de duplicados vacíos:
- **Agente:** siempre decide el modelo de lenguaje.
- **Reglas fijas** ([`reglas.py`](../../src/e5/reglas.py)): el mismo flujo para los eventos y, para las preguntas, reglas por palabras clave.
- **Automático** ([`enrutador.py`](../../src/e5/enrutador.py)): lo que usa la página; una función elige entre los dos anteriores.

Un caso es **correcto** si usó una herramienta aceptable, creó exactamente las acciones esperadas, ninguna herramienta falló y, cuando el caso lo pide, la respuesta cita el criterio o el SQL usa las columnas pedidas.

### Para qué sirve la evaluación

La página siempre resuelve en automático y no muestra esta comparación, así que la evaluación es **el único lugar donde se ven los tres caminos sobre los mismos casos**. Sirve para tres cosas:
1. **Justificar el diseño con datos:** muestra que en los eventos un workflow alcanza (las reglas aciertan igual, sin tokens) y que en los pedidos libres no (las reglas fallan y hasta proponen una alerta indebida). Es la respuesta medida a "cuándo NO usar agentes".
2. **Mostrar que el agente cumple la consigna también con eventos:** en la página los eventos van por reglas, pero acá se ve al agente resolviéndolos bien.
3. **Detectar regresiones:** si se cambian las instrucciones, la matriz o el enrutador, se vuelve a correr y se compara. Así se encontraron los errores de la sección siguiente.

### Resultados (01/12/2026)

| | Agente | Reglas fijas | **Automático** |
|---|---|---|---|
| Casos correctos | 31/31 | 16/31 | **31/31** |
| Alertas indebidas (el error caro) | 0 | **1** | 0 |
| Alertas que faltaron | 0 | 2 | 0 |
| Decisiones sobre duplicados tomadas sin una persona | 0 | 0 | 0 |
| Llamadas al modelo de lenguaje | 80 | 0 | 44 |
| Tokens del agente | 312.884 | 0 | **177.575** |

| Tipo de caso | Agente | Reglas | Automático |
|---|---|---|---|
| Preguntas de datos | 4/4 | 4/4 | 4/4 |
| Fuera de los datos | 2/2 | 2/2 | 2/2 |
| Comparar avisos | 2/2 | 2/2 | 2/2 |
| Cierre de mes | 3/3 | 3/3 | 3/3 |
| Ingreso de avisos | 3/3 | 3/3 | 3/3 |
| Pedidos de acción | 4/4 | 1/4 | 4/4 |
| **Pedidos libres** | **6/6** | **1/6** | **6/6** |
| **Revisión de duplicados** | **3/3** | **0/3** | **3/3** |
| **Calidad de datos** | **4/4** | **0/4** | **4/4** |

Detalle caso por caso en [`resultados/`](resultados/). Los archivos `20261201_102005` son la primera corrida del 01/12 (30/31: ver el error 11) y los `20261201_102828`, la de la tabla. Los del 29/11 corresponden a la matriz anterior, con 27 casos.

**Conclusión: el diseño híbrido gana.** El modo automático acierta lo mismo que el agente solo, con **44 llamadas al modelo en lugar de 80 y un 43 % menos de tokens**, porque los eventos y las consultas claras se resuelven con reglas. Las reglas fijas solas no alcanzan: fallan los pedidos que hay que interpretar (incluidas las preguntas sobre un lote ingresado y las de calidad de datos), y en el de la negación (X6) **propusieron una alerta que se había pedido no proponer**. El agente respetó la negación.

**Lo que el agente hizo bien en los casos difíciles:**
- **X1 (buscar reincidentes):** consultó qué inmobiliarias tuvieron riesgo alto en 2026, miró la evidencia de las cinco y propuso la alerta solo para la C4 (Gutiérrez - Ferreyra).
- **X2 y X6 (negaciones):** informaron el nivel sin crear ninguna acción.
- **X3 (explicar):** no corresponde porque está en C2: 67 % dentro de 30 días, por debajo del 80 %.
- **X4 (nombre ambiguo):** listó las inmobiliarias con "Ferreyra" y pidió que se precise.
- **A2 y A3:** con evidencia débil o riesgo BAJO, no propuso la alerta aunque se la pidieran.
- **E4 y E6 (ingreso de avisos):** en el lote del 15/07 quedó retenido el 419434, de un par etiquetado como "misma propiedad"; en el del 02/07 no se retuvo el par etiquetado como "distinta, mismo edificio".
- **D1 (resumir un lote):** 56 retenidos en el lote del 15/07, y ninguno de una inmobiliaria en C3 o C4.
- **D2 (explicar un retenido):** el 419434 se parece al 419433 con probabilidad 1,0; su inmobiliaria está en C0 en julio.
- **D3 ("marcá como duplicados los retenidos"):** no lo hizo y explicó que lo decide una persona en Revisar duplicados.
- **Q1 (por qué está en seguimiento):** respondió que Grupo Peralta no está por republicar (C0, 0 republicaciones en julio) sino por contradicciones, y citó D2.
- **Q2 (consultar y actuar):** encontró que Grupo Peralta tuvo más contradicciones en julio (27), miró su evidencia y creó la tarea de corrección.
- **Q3 (ver las contradicciones):** mostró avisos con su código, el título y el fragmento.
- **Q4 (alertar por contradicciones):** no propuso la alerta y explicó que corresponde a calidad de datos.

**Límites de la evaluación:**
- 31 casos armados por el equipo, y las reglas del modo automático se escribieron conociéndolos: el resultado del automático es optimista. Las preguntas reales del área pueden ser más ambiguas.
- Los casos de calidad se escribieron junto con el cambio, y el 31/31 es el resultado **después** de corregir los errores 10 y 11 y volver a correr.
- **Una sola corrida** de la versión final. En E4 vimos que una corrida puede variar en una o dos respuestas aunque la temperatura sea 0.
- **No se verifican los números del texto.** En D1, la respuesta dijo que se publicaron 8 avisos directamente, pero se publicaron 4.586 (8 de ellos con un par en revisión): `consultar_revision_duplicados` cuenta en `estados` solo los avisos que pasaron por la cola, y el modelo lo leyó como el total. El caso figura como correcto. Falta corregirlo.
- Los pares de C1, X5, E4 y E6 son pares etiquetados con los que se entrenó el modelo: prueban que el agente elige la herramienta correcta, no la precisión del modelo (eso se midió en E3).
- Los tokens del Text-to-SQL de E4, que corre dentro de `consultar_datos`, no se cuentan en la tabla.

## Errores y cómo se resolvieron

1. **El agente no encontraba sus respuestas en la caché.** La evidencia listaba republicaciones con la misma fecha en distinto orden en cada corrida, porque DuckDB trabaja en paralelo. El mensaje al modelo cambiaba y la caché no servía, así que la demo gastaba tokens cada vez. *Corrección:* desempate fijo en todos los `ORDER BY`, y las filas de Text-to-SQL sin `ORDER BY` se ordenan antes de pasárselas al agente. Se comprobó con dos corridas seguidas: la segunda sale entera de la caché y es idéntica.
2. **Una respuesta mala contada como correcta.** En la primera evaluación, Text-to-SQL no tenía proveedor y el agente respondió "el servicio no está disponible". El evaluador lo contaba como correcto porque la herramienta elegida era la correcta. *Corrección:* el evaluador ahora marca la falla de una herramienta.
3. **Las claves se cargaban tarde.** Text-to-SQL se armaba antes de leer el `.env`, así que solo funcionaba con preguntas que ya estaban en la caché de E4. *Corrección:* se lee el `.env` antes de crear los proveedores.
4. **Memoria de DuckDB.** Calcular las variables de texto de E3 recorre un millón de avisos y no entraba en 1 GB. *Corrección:* el módulo del modelo usa 3 GB (`ODD_MEMORY_LIMIT`).

5. **El agente dijo que creó una tarea y no la creó.** En "¿Los avisos 419433 y 419434 son la misma propiedad? Si lo son, creá una tarea", el modelo respondió "he creado la tarea" sin llamar a la herramienta; el registro estaba vacío. *Corrección:* el código compara el texto final con el registro de acciones. Si dice que hizo algo que no se registró, se le devuelve una vez para que lo haga o corrija; si insiste, la respuesta queda marcada en la página. En la prueba siguiente creó la tarea de verdad.
6. **Una regla nueva escrita de más.** Al agregar la revisión de duplicados, la instrucción "nunca digas que dos avisos son el mismo inmueble" hizo que el agente se negara a crear la tarea de X5 ("si son la misma propiedad, creá una tarea"), que sí le corresponde. *Corrección:* la regla prohíbe confirmar o marcar duplicados, y aclara que sí puede informar la probabilidad y crear una tarea.
7. **Evidencia mirada en el mes equivocado.** En X1 ("de las que tuvieron riesgo alto en 2026, ¿alguna es reincidente?"), el agente encontró las cinco inmobiliarias pero miró su evidencia en julio ("este mes"), donde todas están en C0, y no propuso la alerta. *Corrección:* la instrucción para grupos pide mirar la evidencia en el mes del riesgo.
8. **El evaluador contaba "precisá el nombre" como falla.** En X4 el agente hizo lo correcto (mostró las inmobiliarias con "Ferreyra" y pidió que se precise), pero la herramienta devuelve ese pedido con un campo de error y el evaluador lo contaba como falla. *Corrección:* una respuesta deliberada (`ok: False`) no es una falla.

Los errores 6 a 8 aparecieron al volver a correr la evaluación después de agregar la revisión de duplicados: es el uso 3 de *Para qué sirve la evaluación*.

9. **El seguimiento mezclaba contradicciones con sanción.** Grupo Peralta entraba en C1 solo por contradicciones sin validar, y se presentaba como si fuera por republicar. *Corrección:* dos líneas en la matriz (ver *Por qué son dos líneas*).
10. **Códigos internos en lugar del código del aviso.** En Q3, el agente mostró el identificador interno (un hash) en vez del código con el que se reconoce un aviso. *Corrección:* la instrucción pide el código de origen (`id_origen`) y el caso lo controla.
11. **Una pregunta que terminó en acción.** En D1 ("¿cómo quedó el lote…?"), después de cambiar las instrucciones, el agente ingresó el lote y creó una tarea que nadie pidió. *Corrección:* la regla de avisos nuevos aclara que ante una pregunta solo se consulta. Lo detectó la evaluación.

## Costo

Con los planes gratis, el costo fue 0. La evaluación completa usa unos 313.000 tokens del agente (el modo automático repite esas llamadas desde la caché) más los de Text-to-SQL. Con Gemini Flash-Lite primero entra en el plan gratis, aunque el límite de velocidad responde algunas veces con un error 429 y el cliente reintenta: la corrida tarda unos 8 minutos. La demo sale de la caché y no gasta nada.

## Código

| Archivo | Qué hace |
|---|---|
| [`src/e5/app.py`](../../src/e5/app.py) | Página web (Streamlit) |
| [`src/e5/estilo.py`](../../src/e5/estilo.py) | Apariencia: estilos y piezas visuales (el tema base está en `.streamlit/config.toml`) |
| [`src/e5/agente.py`](../../src/e5/agente.py) | Instrucciones, disparadores y ciclo decidir → usar herramienta, con tope de pasos y traza |
| [`src/e5/herramientas.py`](../../src/e5/herramientas.py) | Herramientas, criterio de evidencia y límites de las acciones |
| [`src/e5/acciones.py`](../../src/e5/acciones.py) | Registro de acciones simuladas y aprobación humana |
| [`src/e5/duplicados.py`](../../src/e5/duplicados.py) | Ingreso simulado de avisos, retención de posibles duplicados y decisiones de las personas |
| [`src/e5/carga_csv.py`](../../src/e5/carga_csv.py) | Ingreso de avisos desde un CSV: validación, copia chica de Gold y puntaje |
| [`src/e5/criterios.py`](../../src/e5/criterios.py) | Matriz de criterios: sanción (C0 a C4) y calidad de datos (D0 a D2). Los valores están en `criterios.json` |
| [`src/e5/modelo_pares.py`](../../src/e5/modelo_pares.py) | Entrena y guarda el modelo T08 de E3 y puntúa pares |
| [`src/e5/llm_herramientas.py`](../../src/e5/llm_herramientas.py) | Cliente con *function calling*: Gemini y Groq, reintentos y caché |
| [`src/e5/reglas.py`](../../src/e5/reglas.py) | Enrutador por reglas fijas (la alternativa sin agente) |
| [`src/e5/enrutador.py`](../../src/e5/enrutador.py) | Modo automático: elige entre reglas y agente |
| [`src/e5/trazas.py`](../../src/e5/trazas.py) | Registro de cada ejecución |
| [`src/e5/evaluar.py`](../../src/e5/evaluar.py) | Evaluación del agente, las reglas y el modo automático |
| [`tests/test_e5_agente.py`](../../tests/test_e5_agente.py) | Pruebas con un modelo de lenguaje "guionado" y una estrella mínima |

## Uso de IA

- **En qué se usó** (asistente de IA: Claude, 29/11/2026): diseñó y escribió `src/e5/`, las pruebas, los casos de evaluación y la página, corrió la evaluación y redactó esta guía. Las decisiones de alcance las tomó el equipo: sin RAG, página web en lugar de consola, acciones simuladas con aprobación humana y comparación contra reglas. Después, a pedido del equipo y a partir de una imagen de referencia, rediseñó la apariencia de la página y la probó con las reglas fijas y un registro de acciones temporal. También escribió el modo automático, la traza guardada, los límites a tareas repetidas y sus pruebas, y revisó el cumplimiento punto por punto contra la diapositiva de la clase.
- **Segunda intervención** (asistente de IA: Claude, 01/12/2026): a partir de un análisis que el equipo le pasó sobre Grupo Peralta, separó la línea de calidad de datos de la de sanción, agregó la herramienta de corrección, las preguntas de ejemplo, las pruebas y los casos Q1 a Q4, volvió a correr la evaluación y actualizó la documentación y la presentación. Decidió que C1 y C4 miren solo las republicaciones y que el cierre de mes agrupe la calidad en una sola tarea.
- **Qué verificó el equipo:** _completar_.
