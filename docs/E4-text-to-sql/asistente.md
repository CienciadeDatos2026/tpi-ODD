# E4 · Asistente de consultas: informe

Equipo 9 ODD · Situación 9 (Properati: duplicados, republicaciones y contradicciones).
Detalle técnico, preparación y uso: [README de la entrega](README.md).

## 1. Qué construimos

Un asistente que responde preguntas en castellano sobre nuestro Gold. La persona escribe, por ejemplo, *"¿Qué inmobiliarias republicaron más de cinco avisos este mes?"*. El asistente genera una consulta SQL sobre el [modelo estrella](../E1-ingenieria-datos/modelo-estrella.md), la valida, la ejecuta en solo lectura y muestra **el SQL usado y las filas** en las que se basa. Si la pregunta no se puede responder con estos datos, lo dice en lugar de inventar.

## 2. Por qué solo Text-to-SQL y no RAG

La consigna permite elegir una de las dos piezas. Elegimos Text-to-SQL por tres razones:

1. **No hay documentos para recuperar.** El RAG de nuestra situación tendría que responder sobre la política de publicación, las sanciones y el derecho a descargo. Esos documentos se anunciaron para antes de E4, pero no están en el paquete de datos: en `data/0-raw` no hay ningún PDF, manual ni protocolo. Inventar una política para tener algo que recuperar daría un asistente que cita reglas falsas.
2. **El dolor diario del área es con los datos.** Las cinco preguntas de la gerencia de la [ficha](../../ficha.md#9-cinco-preguntas-de-la-gerencia) se responden con datos: republicaciones del mes, duplicados activos, contradicciones, avisos para revisar e inmobiliarias con riesgo de sanción alto. Hoy cada una necesita que alguien arme la consulta.
3. **Las preguntas sobre documentos se tratan con honestidad.** A *"¿Qué dice la política de publicación sobre las sanciones…?"* el asistente responde `NO_RESPONDIBLE`, y lo evaluamos así (N3). Cuando la cátedra publique la política, el RAG se puede sumar como una segunda pieza sin cambiar esta.

## 3. Decisiones

| Decisión | Qué elegimos | Por qué |
|---|---|---|
| Sobre qué consulta | El modelo estrella (`gold_estrella.duckdb`), no las tablas Gold planas | Nombres de columna claros, una sola clave de fecha y el miembro `SIN_DATO`: menos lugar para que el modelo se confunda |
| De dónde sale el contexto | Del [contrato de datos](../contrato_datos_gold.md#5-capa-de-consumo-esquema-estrella), sección 5: glosario, convenciones y diccionario, más los tipos y valores de ejemplo que se leen de la base | La consigna lo pide, y así una interpretación se corrige en el contrato y no en el código. Una prueba falla si una columna de la estrella no está descrita |
| Modelo de lenguaje | Gemini (`gemini-3.5-flash`) con respaldo automático en Groq (`openai/gpt-oss-120b`) | Los dos tienen plan gratis. Si uno agota el cupo o está saturado, responde el otro |
| Temperatura | 0 | Buscamos la misma consulta para la misma pregunta, no variedad |
| Ciclo | Generar → validar → ejecutar → corregir, hasta 3 intentos | Si DuckDB da error, el modelo recibe el mensaje y corrige |
| Abstención | `NO_RESPONDIBLE` cuando los datos no alcanzan | Mejor no responder que inventar una columna |
| Caché | Las respuestas del modelo se guardan localmente | Repetir una pregunta no gasta cupo y la evaluación es repetible |

**Seguridad en capas.** No dependemos del prompt:

| Capa | Qué evita |
|---|---|
| Se acepta una sola sentencia y tiene que ser `SELECT` (lo verifica el analizador de DuckDB, no una búsqueda de texto) | Escrituras, borrados y varias sentencias encadenadas |
| Lista de funciones y palabras prohibidas: `read_csv`, `glob`, `FROM 'archivo'`, `ATTACH`, `PRAGMA`, `COPY`, `INSTALL`, `LOAD` | Leer archivos del disco o abrir otras bases |
| La base se abre en **solo lectura** | Cualquier escritura que pase las capas anteriores falla igual |
| Tope de 200 filas y de 60 segundos | Consultas enormes o que no terminan |
| Las claves de la API viven en `.env`, ignorado por Git | Que se publiquen en el repo |

## 4. Conjunto de prueba

26 preguntas con su SQL de referencia, en [`preguntas_evaluacion.json`](../../src/e4/preguntas_evaluacion.json). Incluyen las **cinco de la gerencia** tal como están en la ficha, más 21 de distinto tipo: simples, uniones de tablas, por fecha, rankings y tres que los datos no responden (teléfono de una inmobiliaria, visitas y la política de publicación). Ninguna repite los ejemplos del prompt.

**Métrica: exactitud por resultado.** Se ejecutan el SQL generado y el de referencia y se comparan las filas, no el texto. Se redondea a 2 decimales, el orden solo cuenta en los top N (las filas empatadas pueden venir en cualquier orden) y se aceptan columnas de más. En los listados de miles de filas (G3 y G4) se pide que todo lo mostrado esté en la referencia. Antes de evaluar los modelos, se probó el evaluador con un "oráculo" que devuelve el SQL de referencia: obtuvo 26 de 26.

## 5. Resultados

Los resultados pregunta por pregunta (SQL generado, proveedor, intentos y error) están en [`resultados/`](resultados/).

| Corrida | Contexto | Preguntas | Correctas | Exactas | Al primer intento |
|---|---|---|---|---|---|
| Gemini con respaldo Groq ¹ | Escrito en el código | 20 | 18 (90 %) | 18 (90 %) | 18 |
| Groq `gpt-oss-120b` | Escrito en el código | 20 | 18 (90 %) | 16 (80 %) | 18 |
| Groq con Gemini primero ² | Contrato | 25 | 25 (100 %) | 22 (88 %) | 25 |
| Groq `gpt-oss-120b` | Contrato | 25 | 24 (96 %) | 21 (84 %) | 24 |
| Gemini `gemini-3.5-flash-lite` ³ | Contrato con G2 precisado | 26 | 26 (100 %) | 24 (92 %) | 25 |
| Groq `gpt-oss-120b` | Contrato con G2 precisado | 26 | 25 (96 %) | 21 (81 %) | 25 |

¹ Cuatro preguntas las respondió Groq porque Gemini estaba saturado.
² Gemini agotó el cupo diario tras la primera pregunta: 24 de 25 las respondió Groq.
³ El 28/11, `gemini-3.5-flash` no tenía cupo y los modelos más nuevos estaban saturados. Usamos la versión liviana, que tiene más cupo gratis. Esta es la única corrida que respondió Gemini de punta a punta.

"Exactas" exige además la misma cantidad de columnas. La diferencia con "correctas" son respuestas con columnas de más, por ejemplo el total junto al día pedido.

**Lectura.** El asistente responde bien entre 9 y 10 de cada 10 preguntas de este conjunto. Reconoció siempre las preguntas que no se pueden responder. Solo una vez, en todas las corridas, hizo falta corregir una consulta por error de ejecución (error 4). Con 25 o 26 preguntas, cada pregunta vale unos 4 puntos, así que las diferencias de una pregunta entre corridas son ruido.

**Costo.** Usamos los planes gratis, así que el costo real fue 0. Groq informa cuánto habría costado: US$ 0,05 por todas las corridas de noviembre, menos de un décimo de centavo por pregunta.

## 6. Errores

**1. Una columna mal interpretada: `SIN_DATO` tomado como inmobiliaria** (R2, primera versión, los dos modelos). Al pedir *"las 3 inmobiliarias con más alertas de contradicción"*, en el ranking aparecía `SIN_DATO`, que agrupa los avisos sin inmobiliaria. *Causa:* el contexto no explicaba qué es el miembro desconocido. *Corrección:* el glosario del contrato ahora dice que `SIN_DATO` no es una inmobiliaria y se excluye de los rankings. En la corrida siguiente salió bien con los dos modelos, pero la regla se escribió después de ver el error, así que esa mejora es optimista.

**2. Una definición de negocio ambigua: "misma propiedad publicada más de una vez"** (G2, pregunta de la gerencia). Para *"¿Cuántos avisos activos son la misma propiedad publicada más de una vez?"*, Groq contó los grupos con más de un aviso en toda la historia: 157.116 avisos del catálogo. La referencia cuenta los grupos con más de un aviso **activo**: 138.489. Las dos lecturas son defendibles. En otra corrida, el mismo modelo con el mismo prompt eligió la lectura de la referencia. *Causa:* el glosario no decía si la repetición se mira entre activos o en toda la historia. *Corrección:* lo precisamos en el contrato: si se piden activos, la repetición se cuenta entre activos.

**3. Una respuesta que no es la pedida** (T2 con Gemini y J4 con Groq en la primera versión; T2 de nuevo con Groq en la última corrida). A *"¿Qué día de la semana tiene más nuevas altas por republicación?"* devolvió los 7 días ordenados, y a *"¿Cuántas republicaciones hicieron las inmobiliarias con plan Premium?"* devolvió el detalle por inmobiliaria. Los datos eran correctos, pero la forma no. *Causa:* no hay convención sobre la forma de la respuesta, y el contrato no la corrigió: en la última corrida Groq volvió a devolver los 7 días de T2 (el primero, sábado, es el correcto). Una persona lo resuelve mirando la tabla; un tablero que espera una sola fila, no. *Corrección posible:* agregar a las convenciones que "¿qué X tiene más…?" pide una sola fila. No la agregamos para no ajustar el contexto a las preguntas de prueba.

**4. Un nombre de columna inventado, corregido por el ciclo** (G3 con Gemini Flash-Lite). El modelo escribió `valor_detected_texto`, mezclando inglés y castellano, en lugar de `valor_detectado_texto`. DuckDB respondió que esa columna no existe, se le pasó el mensaje al modelo y en el segundo intento escribió el nombre bien. *Causa:* los modelos tienden a escribir nombres en inglés. Es el único caso en todas las corridas en que hizo falta el ciclo de corrección, y funcionó.

**Error operativo (no del modelo):** el servicio gratis de Gemini se saturó o se quedó sin cupo varias veces durante la evaluación. Una llamada quedó colgada varios minutos porque no tenía tiempo límite. Ahora tiene 90 segundos y, si se pasa, se reintenta o pasa a Groq. Para el área, esto quiere decir que un plan gratis no alcanza para uso diario.

## 7. Límites y próximos pasos

- **Responde sobre lo que hay en Gold.** Si Gold está mal, por ejemplo en los grupos de propiedad heurísticos, la respuesta hereda el error. Por eso se muestra el SQL y se aclara en el glosario que los grupos son preliminares.
- **26 preguntas armadas por el equipo.** Las preguntas reales del área pueden ser más ambiguas. El paso siguiente es juntar preguntas reales y sumarlas al conjunto.
- **Cupo gratis.** Para uso diario hace falta un plan pago. A los precios de Groq, el costo sería de centavos por día.
- **RAG.** Sumarlo cuando la cátedra publique la política de publicación, para responder sobre sanciones y derecho a descargo citando el documento.
