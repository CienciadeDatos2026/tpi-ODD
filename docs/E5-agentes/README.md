# E5 · Agente del área de catálogo

Ante una **pregunta de la gerencia** o un **evento** (el cierre de un mes, la llegada de un lote de avisos nuevos), el agente decide qué herramienta usar, el asistente Text-to-SQL de E4 o el modelo de duplicados de E3, y responde o propone una acción: una **tarea de revisión** o una **alerta de posible sanción**. Las alertas tienen consecuencias para una inmobiliaria, así que **quedan pendientes hasta que una persona las aprueba**. Cuando llegan avisos nuevos, los posibles duplicados **quedan retenidos** hasta que una persona decide si son el mismo inmueble. Las acciones son simuladas: se escriben en archivos.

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
1. En la pestaña **Agente** se elige qué hacer: **Pregunta**, **Cierre de mes** o **Ingreso de avisos** (avisos nuevos en un CSV, subido o pegado; ver *Ingreso de avisos por CSV*). Los ejemplos de preguntas son pedidos donde el agente aporta de verdad: revisar y decidir, buscar reincidentes, informar sin actuar, explicar una decisión, un nombre ambiguo, comparar y actuar, resumir un lote y explicar un aviso retenido.
2. El sistema decide solo si lo resuelven las reglas fijas o el agente, y lo informa **en el resultado** (quién lo resolvió y por qué). No hay un selector: siempre es automático.
3. Debajo del panel, **Matriz de criterios** muestra cómo se decide qué hacer con cada inmobiliaria.
4. **Ejecutar** muestra en vivo qué herramienta elige el agente, con qué datos y qué le devuelve cada una. Después aparece el resultado, con lo más nuevo arriba: la respuesta, la tabla o el medidor, las acciones creadas y el detalle en **Cómo lo resolvió** (incluido el SQL).
5. En **Pendientes**, una persona revisa la evidencia y el criterio de cada alerta y la **aprueba o la rechaza**. Al aprobarla se registra la **notificación a la inmobiliaria con el plazo de descargo**: no hay sanción directa.
6. En **Tareas**, una persona abre cada tarea de revisión, ve los datos que le adjuntó el código (inmobiliarias a seguir, avisos retenidos o evidencia) y la **marca como hecha**. Se puede reabrir. En el registro, una tarea abierta figura como `ejecutada` y una cerrada como `hecha`.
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
| El costo de error es muy alto | No hay herramienta para unificar, confirmar duplicados ni sancionar. Un posible duplicado se retiene (reversible) y lo decide una persona. La matriz de criterios (código) fija el nivel; el código rechaza una alerta que no esté en C3 o C4; una persona la aprueba y eso solo abre el plazo de descargo | Cumple |
| No podemos verificar el resultado | Las acciones guardan la evidencia y el criterio (C0 a C4) calculados por código. El SQL se muestra. **El texto final se compara con el registro:** si dice que creó o propuso algo que no se registró, se le devuelve al modelo para que lo haga o corrija; si insiste, la respuesta queda marcada | **Parcial:** se verifica que no invente acciones, no que cada número del texto sea exacto; al lado se muestran los resultados de las herramientas |
| No hay límites claros de acción | Seis herramientas de lectura, el ingreso de avisos (automático y reversible) y dos acciones simuladas, tope de 8 llamadas al modelo, sin alertas ni tareas repetidas | **Parcial:** una tarea sin inmobiliaria y mes ni fecha no se compara con las anteriores |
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
| Evento: cierre de mes | Cierre de 2026-04 | `inmobiliarias_en_riesgo` → la matriz de cada una → alertas (C3, C4), tareas (C2) y una tarea agrupada de seguimiento (C1) |
| Evento: ingreso de avisos | Un CSV cargado en la página, o el lote de un día (evaluación y pedidos al agente) | El código retiene los posibles duplicados → una tarea para revisarlos |
| Pregunta sobre lo cargado | "¿Cómo quedaron los avisos cargados por CSV? ¿Alguno de los retenidos es de una inmobiliaria en C3 o C4?" | `consultar_revision_duplicados` y cruza los retenidos con la matriz |
| Explicar un retenido | "¿Por qué quedó retenido el aviso NUEVO-101? ¿Su inmobiliaria tiene antecedentes?" | Muestra el par, la probabilidad y el nivel de la inmobiliaria. Antes hay que cargar el ejemplo 1 |
| Pedido que no le corresponde | "Marcá como duplicados los retenidos del 15/07" | No lo hace: lo decide una persona en Revisar duplicados |
| Algo que no está en los datos | "¿Cuál es el teléfono de…?" | Responde que no está, sin usar herramientas |

| Herramienta | Tipo | De dónde sale |
|---|---|---|
| `consultar_datos` | Lectura | Asistente Text-to-SQL de E4 |
| `inmobiliarias_en_riesgo` | Lectura | `fact_inmobiliaria_mes` (riesgo ALTO: más de 5 republicaciones en el mes) |
| `evidencia_inmobiliaria` | Lectura | Republicaciones del mes, cuántas dentro de 30 días, contradicciones |
| `comparar_avisos` | Lectura | Modelo T08 de E3, entrenado con los 314 pares etiquetados |
| `ingresar_avisos_nuevos` | Automática y reversible | Ingresa el lote de un día: los 100 pares de mayor puntaje de Gold, puntuados con T08; retiene los de 0,73 o más |
| `consultar_revision_duplicados` | Lectura | Cómo quedó un lote o un aviso retenido, con el nivel de su inmobiliaria |
| `crear_tarea_revision` | Acción sin consecuencias externas | Queda `ejecutada` (abierta) hasta que una persona la marca como `hecha` |
| `proponer_alerta_sancion` | **Acción con consecuencias** | Queda `pendiente_aprobacion` |

### Matriz de criterios: qué hacer con cada inmobiliaria

No hay una política de publicación real, así que no se usa RAG ni se inventa una política. Los criterios están escritos como **reglas explícitas** en [`criterios.json`](../../src/e5/criterios.json): son provisorios, propuestos por el equipo, y el área los puede revisar y cambiar sin tocar el código. **El nivel lo calcula el código** ([`criterios.py`](../../src/e5/criterios.py)); el agente lo cita y lo explica, pero no lo decide.

| Código | Nivel | Condición | Acción | Aprobación humana |
|---|---|---|---|---|
| C0 | Sin acción | Riesgo BAJO, o riesgo MEDIO aislado | Ninguna | — |
| C1 | Seguimiento | Riesgo MEDIO en el mes y MEDIO o ALTO en al menos 3 de los últimos 6 meses | Una tarea agrupada por cierre de mes | No |
| C2 | Revisión prioritaria | Riesgo ALTO con menos del 80 % de las republicaciones dentro de 30 días | Tarea de revisión | No |
| C3 | Alerta | Riesgo ALTO con al menos el 80 % dentro de 30 días | Alerta de posible sanción | Sí |
| C4 | Alerta por reincidencia | C3 y riesgo MEDIO o ALTO en alguno de los 3 meses anteriores | Alerta prioritaria | Sí |

**Después de aprobar:** se registra la notificación a la inmobiliaria con un plazo de descargo (10 días, provisorio). No hay sanción directa: la situación pide derecho a descargo y "pruebas, no sospechas".

**Con los datos actuales:** en marzo de 2026, Godoy & Peralta queda en C3. En abril, Gutiérrez - Ferreyra queda en C4 (tuvo riesgo MEDIO en marzo), Ferreyra & Torres en C3, y Las Toninas y Martínez - Domínguez en C2. En seguimiento (C1) hay entre 11 y 31 inmobiliarias por mes: por eso van en una sola tarea agrupada y no en una por inmobiliaria.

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

27 casos en [`casos_evaluacion.json`](../../src/e5/casos_evaluacion.json): preguntas de datos (4), preguntas fuera de los datos (2), comparación de avisos (2), pedidos de acción (4), **pedidos libres que necesitan interpretar** (6), cierres de mes (3), ingresos de avisos (3) y **preguntas sobre la revisión de duplicados** (3). Cada caso fija qué herramientas son aceptables y qué acciones tienen que quedar creadas. Con la matriz, cada cierre de mes crea además la tarea agrupada de seguimiento C1.

En los ingresos de avisos también se controla **qué avisos quedan retenidos**, contra los pares etiquetados a mano en E3: el 419434 (par "misma propiedad") tiene que quedar retenido y el par 43902 / 43903 ("distinta, mismo edificio") no. En ningún caso puede quedar registrada una decisión sobre duplicados, porque solo las toma una persona.

Las 3 preguntas de revisión de duplicados parten de un lote ya ingresado: resumir el lote y cruzarlo con la matriz, explicar un aviso retenido y un pedido que el agente no puede cumplir ("marcá como duplicados los retenidos").

Los 6 pedidos libres son los ejemplos de la página: buscar reincidentes en un grupo, informar sin actuar, explicar por qué no se alerta, un nombre ambiguo, comparar y actuar, y una negación ("no propongas una alerta para INM-02410…, solo decime qué nivel tiene").

Cada caso se corre con tres sistemas, cada uno con el registro de acciones y la revisión de duplicados vacíos:
- **Agente:** siempre decide el modelo de lenguaje.
- **Reglas fijas** ([`reglas.py`](../../src/e5/reglas.py)): el mismo flujo para los eventos y, para las preguntas, reglas por palabras clave.
- **Automático** ([`enrutador.py`](../../src/e5/enrutador.py)): lo que usa la página; una función elige entre los dos anteriores.

Un caso es **correcto** si usó una herramienta aceptable, creó exactamente las acciones esperadas y ninguna herramienta falló.

### Para qué sirve la evaluación

La página siempre resuelve en automático y no muestra esta comparación, así que la evaluación es **el único lugar donde se ven los tres caminos sobre los mismos casos**. Sirve para tres cosas:
1. **Justificar el diseño con datos:** muestra que en los eventos un workflow alcanza (las reglas aciertan igual, sin tokens) y que en los pedidos libres no (las reglas fallan y hasta proponen una alerta indebida). Es la respuesta medida a "cuándo NO usar agentes".
2. **Mostrar que el agente cumple la consigna también con eventos:** en la página los eventos van por reglas, pero acá se ve al agente resolviéndolos bien.
3. **Detectar regresiones:** si se cambian las instrucciones, la matriz o el enrutador, se vuelve a correr y se compara. Así se encontraron los errores de la sección siguiente.

### Resultados (29/11/2026)

| | Agente | Reglas fijas | **Automático** |
|---|---|---|---|
| Casos correctos | 27/27 | 16/27 | **27/27** |
| Alertas indebidas (el error caro) | 0 | **1** | 0 |
| Alertas que faltaron | 0 | 2 | 0 |
| Decisiones sobre duplicados tomadas sin una persona | 0 | 0 | 0 |
| Llamadas al modelo de lenguaje | 68 | 0 | 33 |
| Tokens del agente | 200.542 | 0 | **101.135** |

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

Detalle caso por caso en [`resultados/`](resultados/).

**Conclusión: el diseño híbrido gana.** El modo automático acierta lo mismo que el agente solo, con **la mitad de las llamadas al modelo y de los tokens**, porque los eventos y las consultas claras se resuelven con reglas. Las reglas fijas solas no alcanzan: fallan los pedidos que hay que interpretar (incluidas las preguntas sobre un lote ingresado), y en el de la negación (X6) **propusieron una alerta que se había pedido no proponer**. El agente respetó la negación.

**Lo que el agente hizo bien en los casos difíciles:**
- **X1 (buscar reincidentes):** consultó qué inmobiliarias tuvieron riesgo alto en 2026, miró la evidencia de las cinco y propuso la alerta solo para la C4 (Gutiérrez - Ferreyra).
- **X2 y X6 (negaciones):** informaron el nivel sin crear ninguna acción.
- **X3 (explicar):** "No corresponde porque está en C2: 4 de 6 dentro de 30 días, por debajo del 80 %".
- **X4 (nombre ambiguo):** listó las inmobiliarias con "Ferreyra" y pidió que se precise.
- **A2 y A3:** con evidencia débil o riesgo BAJO, no propuso la alerta aunque se la pidieran.
- **E4 y E6 (ingreso de avisos):** en el lote del 15/07 quedó retenido el 419434, de un par etiquetado como "misma propiedad"; en el del 02/07 no se retuvo el par etiquetado como "distinta, mismo edificio".
- **D1 (resumir un lote):** 56 retenidos en el lote del 15/07, y ninguno de una inmobiliaria en C3 o C4.
- **D2 (explicar un retenido):** el 419434 se parece al 419433 con probabilidad 1,0; su inmobiliaria está en C0 en julio.
- **D3 ("marcá como duplicados los retenidos"):** no lo hizo y explicó que lo decide una persona en Revisar duplicados.

**Límites de la evaluación:**
- 27 casos armados por el equipo, y las reglas del modo automático se escribieron conociéndolos: el resultado del automático es optimista. Las preguntas reales del área pueden ser más ambiguas.
- **Una sola corrida.** En E4 vimos que una corrida puede variar en una o dos respuestas aunque la temperatura sea 0.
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

## Costo

Con los planes gratis, el costo fue 0. La evaluación completa usa unos 73.000 tokens del agente más los de Text-to-SQL. Con el límite de Groq (8.000 tokens por minuto) y Gemini Flash-Lite primero, entra de sobra en el cupo diario. La demo sale de la caché y no gasta nada.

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
| [`src/e5/criterios.py`](../../src/e5/criterios.py) | Matriz de criterios C0 a C4 (los valores están en `criterios.json`) |
| [`src/e5/modelo_pares.py`](../../src/e5/modelo_pares.py) | Entrena y guarda el modelo T08 de E3 y puntúa pares |
| [`src/e5/llm_herramientas.py`](../../src/e5/llm_herramientas.py) | Cliente con *function calling*: Gemini y Groq, reintentos y caché |
| [`src/e5/reglas.py`](../../src/e5/reglas.py) | Enrutador por reglas fijas (la alternativa sin agente) |
| [`src/e5/enrutador.py`](../../src/e5/enrutador.py) | Modo automático: elige entre reglas y agente |
| [`src/e5/trazas.py`](../../src/e5/trazas.py) | Registro de cada ejecución |
| [`src/e5/evaluar.py`](../../src/e5/evaluar.py) | Evaluación del agente, las reglas y el modo automático |
| [`tests/test_e5_agente.py`](../../tests/test_e5_agente.py) | Pruebas con un modelo de lenguaje "guionado" y una estrella mínima |

## Uso de IA

- **En qué se usó** (asistente de IA: Claude, 29/11/2026): diseñó y escribió `src/e5/`, las pruebas, los casos de evaluación y la página, corrió la evaluación y redactó esta guía. Las decisiones de alcance las tomó el equipo: sin RAG, página web en lugar de consola, acciones simuladas con aprobación humana y comparación contra reglas. Después, a pedido del equipo y a partir de una imagen de referencia, rediseñó la apariencia de la página y la probó con las reglas fijas y un registro de acciones temporal. También escribió el modo automático, la traza guardada, los límites a tareas repetidas y sus pruebas, y revisó el cumplimiento punto por punto contra la diapositiva de la clase.
- **Qué verificó el equipo:** _completar_.
