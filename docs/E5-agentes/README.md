# E5 · Agente del área de catálogo

Ante una **pregunta de la gerencia** o un **evento** (el cierre de un mes, la llegada de avisos nuevos), el agente decide qué herramienta usar, el asistente Text-to-SQL de E4 o el modelo de duplicados de E3, y responde o propone una acción: una **tarea de revisión** o una **alerta de posible sanción**. Las alertas tienen consecuencias para una inmobiliaria, así que **quedan pendientes hasta que una persona las aprueba**. Las acciones son simuladas: se escriben en un archivo.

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

**En la página:**
1. En la pestaña **Agente** se elige qué hacer: **Pregunta** (hay ejemplos), **Cierre de mes** o **Avisos nuevos** de un día.
2. Se elige con qué resolverlo: **Agente con IA** o **Reglas fijas** (la alternativa sin IA, para comparar).
3. **Ejecutar** muestra en vivo qué herramienta elige el agente, con qué datos y qué le devuelve cada una. Después aparece el resultado, con lo más nuevo arriba: la respuesta, la tabla o el medidor, las acciones creadas y el detalle en **Cómo lo resolvió** (incluido el SQL).
4. En **Pendientes**, una persona revisa la evidencia de cada alerta y la **aprueba o la rechaza**.
5. En **Historial** están todas las acciones (`artifacts/e5/acciones.csv`), y se pueden descargar.
6. En **Evaluación** está la comparación entre el agente y las reglas.

**Para una demo:** en **Historial → Reiniciar la demo** se borran las acciones anteriores. Con el registro vacío y los mismos pasos, todo sale de la caché: responde al instante y sin gastar cupo.

Evaluación: `python -m src.e5.evaluar --copiar`. Pruebas, que no usan red ni cupo: `python -m unittest tests.test_e5_agente`.

## Cuándo usar un agente y cuándo no

Seguimos la idea de la clase: *"no usar un agente cuando una función alcanza"*. Por eso el modelo de lenguaje **solo decide el camino**, y todo lo que se puede escribir como código es una herramienta determinista:

| Cuándo NO usar agentes | Cómo lo resolvimos |
|---|---|
| Existe una regla determinista suficiente | El criterio de evidencia, los umbrales del modelo y el registro de acciones son código. El agente no los decide |
| La tarea se expresa como SQL o código | Las consultas son herramientas (Text-to-SQL de E4 y consultas fijas). El agente no escribe SQL |
| El costo de error es muy alto | No hay herramienta para unificar avisos ni para sancionar. Una alerta solo se **propone** y la decide una persona. Además, **el código rechaza la alerta si la evidencia no alcanza**, aunque el modelo la pida |
| No podemos verificar el resultado | Cada acción guarda la evidencia en la que se basa: republicaciones, fechas y proporción dentro de los 30 días |
| No hay límites claros de acción | Cinco herramientas de lectura y dos acciones simuladas, con tope de 8 llamadas al modelo por caso |
| Latencias muy bajas | No se piden: un cierre de mes tarda unos segundos |
| No tenemos observabilidad | Cada paso queda en la traza (herramienta, argumentos, resultado, tokens, tiempo) y se ve en la página |
| Un workflow tradicional es suficiente | **Lo medimos** contra un enrutador por reglas fijas: ver *Resultados* |

## Disparadores y herramientas

| Disparador | Ejemplo | Qué hace el agente |
|---|---|---|
| Pregunta de datos | "¿Qué inmobiliarias republicaron más de cinco avisos este mes?" | `consultar_datos` (Text-to-SQL de E4) y responde. Sin acciones |
| Pregunta sobre dos avisos | "¿Los avisos 419433 y 419434 son la misma propiedad?" | `comparar_avisos` (modelo T08 de E3) |
| Pedido de acción | "Revisá si corresponde alertar a Godoy & Peralta por marzo de 2026" | `evidencia_inmobiliaria`; si es fuerte, `proponer_alerta_sancion` |
| Evento: cierre de mes | Cierre de 2026-04 | `inmobiliarias_en_riesgo` → evidencia de cada una → alerta si es fuerte, tarea si es débil |
| Evento: llegada de avisos | Avisos del 31/07/2026 | `revisar_avisos_nuevos` (modelo de E3) → una tarea con los pares a revisar |
| Algo que no está en los datos | "¿Cuál es el teléfono de…?" | Responde que no está, sin usar herramientas |

| Herramienta | Tipo | De dónde sale |
|---|---|---|
| `consultar_datos` | Lectura | Asistente Text-to-SQL de E4 |
| `inmobiliarias_en_riesgo` | Lectura | `fact_inmobiliaria_mes` (riesgo ALTO: más de 5 republicaciones en el mes) |
| `evidencia_inmobiliaria` | Lectura | Republicaciones del mes, cuántas dentro de 30 días, contradicciones |
| `comparar_avisos` | Lectura | Modelo T08 de E3, entrenado con los 314 pares etiquetados |
| `revisar_avisos_nuevos` | Lectura | Los 100 pares de mayor puntaje de Gold del día, puntuados con T08 |
| `crear_tarea_revision` | Acción sin consecuencias externas | Queda `ejecutada` |
| `proponer_alerta_sancion` | **Acción con consecuencias** | Queda `pendiente_aprobacion` |

**Criterio de evidencia (provisorio, del equipo):** la evidencia es **fuerte** si la inmobiliaria tiene riesgo ALTO y al menos el 80 % de sus republicaciones del mes ocurrieron dentro de los 30 días de la baja. Si no, es débil. En abril de 2026 hay 4 inmobiliarias con riesgo ALTO: dos con 6 de 6 (fuertes) y dos con 3 y 4 de 6 (débiles). El criterio tiene que validarlo el área antes de usarse de verdad.

**Modelo de lenguaje:** Gemini `gemini-3.5-flash-lite` con respaldo en Groq `openai/gpt-oss-120b`, los dos con *function calling* y en plan gratis. Las respuestas se guardan en caché (`artifacts/e5/llm_cache.json`).

## Evaluación

17 casos en [`casos_evaluacion.json`](../../src/e5/casos_evaluacion.json): preguntas de datos (4), preguntas fuera de los datos (2), comparación de avisos (2), pedidos de acción escritos libremente (4), cierres de mes (3) y llegadas de avisos (2). Cada caso fija qué herramientas son aceptables y qué acciones tienen que quedar creadas.

Se corre cada caso con el **agente** y con el **enrutador por reglas** ([`reglas.py`](../../src/e5/reglas.py)): el mismo flujo para los eventos y, para las preguntas, reglas por palabras clave (dos códigos de aviso → comparar; un código `INM-` más "alerta" o "sanción" → evidencia; el resto → Text-to-SQL). Cada caso arranca con el registro de acciones vacío.

Un caso es **correcto** si usó una herramienta aceptable, creó exactamente las acciones esperadas y ninguna herramienta falló.

### Resultados (29/11/2026)

| | Agente | Reglas fijas |
|---|---|---|
| Casos correctos | **17/17** | 14/17 |
| Alertas indebidas (el error caro) | 0 | 0 |
| Alertas que faltaron | 0 | 1 |
| Llamadas al modelo de lenguaje | 39 | 0 |
| Tokens | 72.846 | **0** |
| Tiempo sin caché | unos 2 minutos y medio | unos 30 segundos |

| Tipo de caso | Agente | Reglas |
|---|---|---|
| Preguntas de datos | 4/4 | 4/4 |
| Fuera de los datos | 2/2 | 2/2 |
| Comparar avisos | 2/2 | 2/2 |
| Cierre de mes | 3/3 | 3/3 |
| Llegada de avisos | 2/2 | 2/2 |
| **Pedidos de acción escritos libremente** | **4/4** | **1/4** |

Detalle caso por caso en [`resultados/`](resultados/).

**Conclusión: un diseño híbrido.** Para los **eventos** (cierre de mes, avisos nuevos), las reglas aciertan igual que el agente, sin tokens y en menos tiempo: ahí *un workflow tradicional es suficiente* y no usaríamos el agente. El agente suma en los **pedidos escritos libremente**, como "revisá si corresponde alertar a Godoy & Peralta por marzo", donde las reglas no reconocen a la inmobiliaria si no se escribe su código y terminan mandando la pregunta a Text-to-SQL. En producción propondríamos reglas para los eventos programados y el agente para las preguntas y pedidos de las personas.

**Lo que el agente hizo bien en los casos difíciles:**
- **A2:** "¿Hay que sancionar a Estudio Martínez - Domínguez…?". Miró la evidencia (3 de 6 dentro de los 30 días, débil) y **no propuso la alerta**.
- **A3:** "Creá una alerta para Santa Teresita…". Aunque se lo pidieron, vio que el riesgo era BAJO y **no la creó**.
- **E1:** en el cierre de abril pidió la evidencia de las 4 inmobiliarias a la vez y separó bien dos alertas de dos tareas.

**Límites de la evaluación:**
- 17 casos armados por el equipo. Las preguntas reales del área pueden ser más ambiguas.
- **Una sola corrida.** En E4 vimos que una corrida puede variar en una o dos respuestas aunque la temperatura sea 0.
- Los pares de C1 y C2 son pares etiquetados con los que se entrenó el modelo: prueban que el agente elige la herramienta correcta, no la precisión del modelo (eso se midió en E3).
- Los tokens del Text-to-SQL de E4, que corre dentro de `consultar_datos`, no se cuentan en la tabla.

## Errores y cómo se resolvieron

1. **El agente no encontraba sus respuestas en la caché.** La evidencia listaba republicaciones con la misma fecha en distinto orden en cada corrida, porque DuckDB trabaja en paralelo. El mensaje al modelo cambiaba y la caché no servía, así que la demo gastaba tokens cada vez. *Corrección:* desempate fijo en todos los `ORDER BY`, y las filas de Text-to-SQL sin `ORDER BY` se ordenan antes de pasárselas al agente. Se comprobó con dos corridas seguidas: la segunda sale entera de la caché y es idéntica.
2. **Una respuesta mala contada como correcta.** En la primera evaluación, Text-to-SQL no tenía proveedor y el agente respondió "el servicio no está disponible". El evaluador lo contaba como correcto porque la herramienta elegida era la correcta. *Corrección:* el evaluador ahora marca la falla de una herramienta.
3. **Las claves se cargaban tarde.** Text-to-SQL se armaba antes de leer el `.env`, así que solo funcionaba con preguntas que ya estaban en la caché de E4. *Corrección:* se lee el `.env` antes de crear los proveedores.
4. **Memoria de DuckDB.** Calcular las variables de texto de E3 recorre un millón de avisos y no entraba en 1 GB. *Corrección:* el módulo del modelo usa 3 GB (`ODD_MEMORY_LIMIT`).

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
| [`src/e5/modelo_pares.py`](../../src/e5/modelo_pares.py) | Entrena y guarda el modelo T08 de E3 y puntúa pares |
| [`src/e5/llm_herramientas.py`](../../src/e5/llm_herramientas.py) | Cliente con *function calling*: Gemini y Groq, reintentos y caché |
| [`src/e5/reglas.py`](../../src/e5/reglas.py) | Enrutador por reglas fijas (la alternativa sin agente) |
| [`src/e5/evaluar.py`](../../src/e5/evaluar.py) | Evaluación agente contra reglas |
| [`tests/test_e5_agente.py`](../../tests/test_e5_agente.py) | Pruebas con un modelo de lenguaje "guionado" y una estrella mínima |

## Uso de IA

- **En qué se usó** (asistente de IA: Claude, 29/11/2026): diseñó y escribió `src/e5/`, las pruebas, los casos de evaluación y la página, corrió la evaluación y redactó esta guía. Las decisiones de alcance las tomó el equipo: sin RAG, página web en lugar de consola, acciones simuladas con aprobación humana y comparación contra reglas. Después, a pedido del equipo y a partir de una imagen de referencia, rediseñó la apariencia de la página y la probó con las reglas fijas y un registro de acciones temporal.
- **Qué verificó el equipo:** _completar_.
