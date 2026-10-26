# Ficha del equipo · Entrega 0

**Estado:** borrador de trabajo; pendiente de reconocimiento de las fuentes y revisión del equipo.

**Base:** [situación 9](docs/referencias/situacion-09.md), [contexto de Properati](docs/referencias/organizacion.md) y [consigna E0](docs/referencias/entrega-0.md).

Los objetivos que siguen son una propuesta del equipo a partir del caso. Las observaciones sobre los datos se completarán al abrir los archivos; los relatos del contexto todavía no son hallazgos.

## 1. Equipo

- **Nombre del equipo:** ODD · O'Reilly-Driven Decision.
- **Equipo:** 9.
- **Situación:** 9 · Avisos a unificar o corregir.
- **Área:** Calidad del catálogo.

| Integrante | Usuario de GitHub | Responsabilidad inicial |
| --- | --- | --- |
| Araujo, Sabrina | Pendiente | Pendiente |
| Ferrazzano, Máximo Agustín | Pendiente | Pendiente |
| Kozak Riehme, Paula | Pendiente | Pendiente |
| Leconte, Santiago | Pendiente | Pendiente |
| Rodríguez Scornik, Matías | Pendiente | Pendiente |

## 2. El pedido, con nuestras palabras

La responsable del catálogo necesita reconocer avisos de una misma propiedad aunque provengan de fuentes o inmobiliarias diferentes, detectar posibles republicaciones y encontrar contradicciones dentro de cada publicación. Hoy la revisión manual no alcanza y los compradores ven información repetida o inconsistente; al mismo tiempo, unificar propiedades distintas puede quitar una publicación legítima. Proponemos asistir la revisión con casos priorizados y evidencia verificable que permita justificar cada decisión.

## 3. El problema de datos

El pedido combina resolución de entidades (identificar una misma propiedad), detección de secuencias de republicación y detección de contradicciones entre campos y texto.

**Unidad de análisis:** se conservará cada registro de aviso con su fuente e identificador original. Para duplicados se evaluarán pares de avisos y, más adelante, grupos de una misma propiedad; para republicaciones, secuencias de avisos y eventos de una inmobiliaria; para contradicciones, un aviso y sus afirmaciones sobre cada atributo.

**Qué queremos estimar o encontrar:**

- Si dos avisos corresponden a la misma unidad física, con evidencia que los respalde y casos que requieran revisión.
- Si una secuencia de bajas y altas puede ser una republicación de la misma propiedad. La intención de engañar debe verificarse por separado.
- Si existen afirmaciones incompatibles sobre un atributo, indicando dónde aparecen y qué dato requiere verificación.

**Definición propuesta de «misma propiedad»:** la misma unidad inmobiliaria física. Compartir edificio, dirección o coordenadas es evidencia parcial: no alcanza para afirmar que dos departamentos son la misma unidad. Falta acordar el tratamiento de lotes, unidades en pozo y operaciones diferentes sobre una misma propiedad.

**Cómo sabremos que funciona (métricas propuestas):**

| Objetivo | Medida | Cómo se obtendría la evidencia |
| --- | --- | --- |
| Evitar unificaciones incorrectas | Precisión: de los pares propuestos como iguales, qué proporción corresponde a la misma unidad según revisión | Muestra etiquetada con evidencia, dos revisores y resolución de desacuerdos |
| Detectar duplicados sin ocultar los omitidos | Recall sobre los duplicados identificados en un conjunto de evaluación delimitado | Revisar también pares descartados y una muestra independiente de las propuestas; documentar qué universo cubre |
| Encontrar contradicciones útiles | Proporción de alertas confirmadas, separada por atributo | Comparar el campo, el fragmento de texto y la decisión de revisión |
| Reconocer republicaciones | Proporción de secuencias señaladas que se confirman como republicación | Revisar eventos, identificadores y fechas; distinguir los motivos legítimos |
| Ayudar a un equipo pequeño | Casos confirmados por cada 100 revisiones y tiempo mediano por revisión | Comparación futura contra una revisión manual con el mismo criterio |

No existe una lista de duplicados correctos en el paquete, según el caso. La muestra de evaluación deberá incluir casos difíciles (por ejemplo, unidades distintas del mismo edificio) y casos de las tres vías de ingreso. No se presentará el recall de una muestra de candidatos como si midiera todos los duplicados del país.

**Tolerancia al error:** priorizar evitar que se unifiquen propiedades diferentes. En el primer prototipo se propone revisión humana de las sugerencias; los umbrales y las condiciones de una futura automatización quedan pendientes de validación. Las métricas, sus metas numéricas y el costo aceptable de cada error deben acordarse con el área y la cátedra.

**Qué resultado le serviría a quien lo pidió:** una cola de revisión con avisos relacionados, tipo de problema, prioridad, procedencia, evidencia y decisión registrada. Ejemplos de consultas futuras: «¿qué inmobiliarias republicaron más de cinco avisos este mes?» y «¿qué avisos tienen cantidades de ambientes contradictorias?». Una alerta por sí sola no demuestra una infracción.

## 4. Alcance

**Alcance establecido por el caso:** todo el país, integrando catálogo, feed de inmobiliarias y red del NEA. Se conservará la procedencia de cada registro y se documentarán las diferencias de cobertura entre fuentes.

**Fuentes complementarias propuestas:** historial de publicación para reconstruir bajas, altas y cambios; CRM si sus tablas permiten relacionar publicaciones e inmobiliarias. Se confirmarán las claves y la utilidad real al abrirlas.

**Recorte temporal:** pendiente de verificar fechas mínimas y máximas de cada fuente. El contexto informa que los sistemas internos llegan hasta el 31 de julio de 2026; eso no garantiza que todas las fuentes compartan período ni fecha de exportación.

**Recorte operativo propuesto:** reconocer las tres entradas desde el comienzo. Se podrá trabajar con muestras para desarrollar y revisar, registrando su criterio y cobertura por fuente y región, sin reemplazar el alcance nacional del proyecto. Queda pendiente relevar tipos de inmueble y operaciones y justificar cómo se tratarán.

**Entregable de esta etapa:** ficha, reconocimiento de fuentes y organización del equipo. La integración, el etiquetado de evaluación, los modelos y las herramientas de consulta se desarrollarán en las entregas correspondientes.

## 5. Fuentes

**Estado de inspección:** no se abrieron archivos del paquete. Los formatos y problemas mencionados a continuación provienen de la documentación, o son aspectos que proponemos verificar. El detalle se registrará en [el inventario](docs/inventario-fuentes.md).

| Fuente | Para qué la necesitamos | Cómo se leería | Problemas que ya vimos al abrirla |
| --- | --- | --- | --- |
| `catalogo_avisos.csv` | Base de avisos y comparación entre atributos y texto | Lector de CSV; verificar separador, codificación y tipos | Pendiente de inspección |
| `feed_inmobiliarias/` | Incorporar la vía automática y comparar sus avisos con las otras fuentes | Inspeccionar los JSON mencionados en el contexto, su estructura y los archivos mensuales | Pendiente de inspección |
| `red_nea/` | Incorporar la vía regional dentro del alcance nacional | Inspeccionar planillas, hojas y encabezados | Pendiente de inspección |
| `historial_publicacion.csv` | Reconstruir eventos y posibles republicaciones | Lector de CSV; verificar claves, eventos y fechas | Pendiente de inspección |
| `crm_properati.sqlite` | Vincular publicaciones e inmobiliarias si hay claves utilizables | SQLite en modo de solo lectura; inspeccionar tablas y esquema | Pendiente de inspección |

Se hará un reconocimiento básico de todas las demás fuentes del paquete, como pide E0. Su inclusión o descarte se justificará en el inventario. No se dan por confirmadas claves de unión por tener nombres parecidos.

**Fuente externa:** por ahora no se identificó una necesidad concreta. Revisar después de conocer los datos. El caso menciona una política de publicación y el contexto indica que los documentos internos se publican antes de E4; su disponibilidad queda pendiente. Si una futura necesidad requiere scraping, la consigna lo limita a los sitios publicados por la cátedra.

## 6. Preguntas que todavía no sabemos responder

- ¿Qué campos permiten distinguir unidades dentro de un edificio? ¿Hay identificadores estables entre fuentes?
- ¿Qué variaciones de tipo de operación, unidad o publicación se consideran duplicado para el área?
- ¿Cómo se relacionan las fechas del catálogo, el feed, el NEA y el historial? ¿Una fila es un aviso, una versión o una observación?
- ¿Qué hechos distinguen una republicación legítima de un intento de aparentar novedad?
- Si dos inmobiliarias ofrecen la misma unidad, ¿se agrupan los avisos, se elige uno o se muestran ambas ofertas?
- ¿Qué contradicciones tienen prioridad y quién valida el valor correcto?
- ¿Qué tamaño y cobertura tendrá la muestra de evaluación? ¿Quién revisa y resuelve desacuerdos?
- ¿Qué precisión mínima, carga de revisión y costo de error acepta el área?
- ¿Cuándo estará disponible la política de publicación y qué evidencia exige para una intervención?

Las dudas que afecten a varios equipos se pueden proponer como Issues para la cátedra, luego de la revisión del equipo.

## 7. Forma de trabajo

**Ramas y revisión (propuesta):** `main` como versión revisada; una rama por tarea y pull request con revisión de otra persona. Commits pequeños con un propósito concreto. Conservar los datos originales en `data/0-raw/` y registrar las transformaciones por capas cuando se implementen, según [la guía de datos](data/README.md).

**Dónde y cómo se reúnen:** pendiente de acordar canal, frecuencia y horario.

**Cómo se reparten las tareas (a asignar):**

| Tarea de V0 | Responsable | Resultado verificable |
| --- | --- | --- |
| Leer caso y formular el pedido | Pendiente | Secciones 2–4 revisadas |
| Reconocer catálogo y feed | Pendiente | Archivos, columnas, filas y fechas registrados |
| Reconocer NEA, historial y CRM | Pendiente | Hojas/tablas y posibles relaciones registradas |
| Reconocer el resto del paquete | Pendiente | Inventario completo y selección justificada |
| Definir métricas, evidencia y riesgos | Pendiente | Criterios acordados y dudas identificadas |
| Revisar documentación y entrega | Pendiente | Ficha completa, acceso de cátedra verificado y tag E0 |

## 8. Riesgos

| Riesgo | Qué haríamos |
| --- | --- |
| Unificar unidades distintas del mismo edificio | Exigir más evidencia que dirección o coordenadas, incluir estos casos en la evaluación y derivar lo dudoso a revisión |
| No contar con etiquetas confiables | Construir una muestra revisada por dos personas, registrar evidencias y desacuerdos y reservar una parte para evaluación |
| Omitir avisos que no llegan al catálogo desde abril de 2026 | Relevar e integrar feed y NEA, verificando la cobertura real por fuente |
| Confundir cambios temporales o de moneda con contradicciones | Conservar fechas, operación, moneda y versiones antes de comparar |
| Tratar una republicación como prueba de mala conducta | Separar el evento observado, su posible motivo y la política aplicable |
| Perder procedencia al normalizar datos | Conservar el registro original, su identificador, archivo de origen y las reglas aplicadas |
| No poder revisar todos los pares posibles a escala nacional | Proponer generación de candidatos en etapas posteriores y evaluar los casos que pueda omitir |
| Dejar fuera regiones o fuentes al muestrear | Registrar cobertura y revisar ejemplos de las tres vías de ingreso |

## 9. Supuestos e hipótesis iniciales

Estas afirmaciones guían el reconocimiento y deberán contrastarse; no son resultados.

| Tipo | Afirmación | Qué la confirmaría o refutaría |
| --- | --- | --- |
| Supuesto | Habrá atributos compartidos suficientes para comparar avisos de distintas fuentes | Esquemas, completitud de esos campos y revisión de ejemplos |
| Supuesto | Será posible relacionar al menos parte de los eventos del historial con los avisos | Correspondencias verificadas entre identificadores y fechas |
| Hipótesis | Existen avisos de una misma unidad con identificadores diferentes entre vías de ingreso | Pares de fuentes distintas confirmados mediante revisión |
| Hipótesis | Parte de los avisos con datos estructurados incompletos contiene esos atributos en el texto | Contraste de campos y fragmentos explícitos de título/descripción |
| Hipótesis | Algunas altas posteriores a una baja corresponden a la misma unidad e inmobiliaria | Secuencias temporales con identidad de propiedad confirmada, diferenciadas de casos legítimos |
