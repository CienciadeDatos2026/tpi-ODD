# Datos · fuentes y capas medallion

**Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9).

**Situación:** 9 · Avisos a unificar o corregir · Calidad del catálogo.

**Alcance:** todo el país, incluyendo catálogo, feed de inmobiliarias y red del NEA.

El paquete reúne fuentes de Properati que provienen de sistemas distintos, con formatos, nombres y problemas propios. La organización por capas conserva los originales y separa la ingesta, la normalización y las tablas para detectar duplicados, posibles republicaciones y contradicciones.

> El catálogo de avisos es un dataset público de Properati. Los sistemas internos, las personas, las inmobiliarias, las consultas y los reclamos son ficticios y fueron creados para el laboratorio.

## Capas medallion

| Carpeta | Rol | Aplicación al escenario 9 | ¿En Git? |
| --- | --- | --- | --- |
| `0-raw/` | Fuentes tal como llegan: CSV, JSON, Excel y SQLite, según el paquete | Conservar catálogo, otras vías de ingreso, historial y fuentes complementarias sin modificaciones | Solo `.gitkeep`; archivos originales locales |
| `1-bronze/` | Ingesta cruda o casi cruda, separada por fuente | Leer las estructuras originales y agregar procedencia sin perder registros ni valores recibidos | Solo `.gitkeep`; preferir Parquet local para tablas cuando corresponda |
| `2-silver/` | Datos limpios, tipados, normalizados y comparables, con alcance nacional | Homogeneizar atributos, ubicaciones, monedas, operaciones y fechas; relacionar avisos y eventos con claves verificadas | Solo `.gitkeep`; transformaciones locales |
| `3-gold/` | Tablas preparadas para las preguntas y decisiones del área | Candidatos a duplicados, secuencias de republicación, contradicciones y evidencias para revisión y evaluación | Solo `.gitkeep`; tablas locales y contratos documentados en `docs/` durante V1 |

Se versionan este README y los marcadores de las cuatro carpetas. Los datos y sus transformaciones quedan excluidos mediante `.gitignore`.

## 0-raw · fuentes originales

**Descarga:** [paquete oficial de la cátedra en Google Drive](https://drive.google.com/drive/folders/1zRz_h36X5IwhA4EyRjUIQQyO55HliNsn).

Colocar el contenido descargado dentro de `data/0-raw/`, conservando los nombres y las subcarpetas originales:

```text
data/0-raw/
├── catalogo_avisos.csv
├── feed_inmobiliarias/
├── red_nea/
├── historial_publicacion.csv
├── crm_properati.sqlite
├── usuarios.csv
├── navegacion/
├── consultas/
├── reclamos.csv
├── campanias.csv
├── emprendimientos/
└── plan_obras_nea.csv
```

Este árbol refleja las fuentes anunciadas por la cátedra; su contenido todavía debe verificarse al descargar el paquete.

| Archivo o carpeta | Qué contiene según la cátedra | Utilidad inicial para nuestro caso |
| --- | --- | --- |
| `catalogo_avisos.csv` | Avisos de venta y alquiler de todo el país; es el archivo más grande | Fuente principal para comparar publicaciones y sus atributos |
| `feed_inmobiliarias/` | Avisos cargados por integración automática, con archivos mensuales | Fuente principal para detectar coincidencias dentro del feed y entre vías de ingreso |
| `red_nea/` | Avisos de la red de Resistencia y Corrientes | Fuente principal para incluir la vía regional en el alcance nacional |
| `historial_publicacion.csv` | Publicaciones, cambios de precio y bajas de avisos | Reconstruir secuencias de eventos y posibles republicaciones |
| `crm_properati.sqlite` | Inmobiliarias, asesores, publicaciones, captaciones, visitas, reservas y operaciones | Evaluar vínculos entre avisos e inmobiliarias, verificando claves y cobertura |
| `usuarios.csv` | Personas registradas y cómo llegaron al portal | Reconocer la fuente y evaluar su pertinencia |
| `navegacion/` | Muestra mensual de actividad de usuarios en el portal | Evaluar si puede aportar evidencia de uso o impacto |
| `consultas/` | Mensajes de compradores sobre los avisos, con archivos mensuales | Evaluar posibles evidencias de confusión o vínculos con avisos |
| `reclamos.csv` | Mensajes de inmobiliarias al soporte del portal | Evaluar problemas reportados y su relación con publicaciones |
| `campanias.csv` | Campañas de marketing y sus gastos | Reconocer y justificar su selección o descarte para el caso |
| `emprendimientos/` | Fichas, unidades, avance mensual y comunicados de obras en pozo | Evaluar si ayuda a distinguir unidades de un mismo desarrollo |
| `plan_obras_nea.csv` | Obras públicas anunciadas en Resistencia y Corrientes | Reconocer y justificar su selección o descarte para el caso |

El contexto describe JSON en el feed y planillas Excel en el NEA; los formatos, variantes y parámetros de lectura efectivos se documentarán al abrirlos. Mantener `0-raw/` sin modificaciones y generar cualquier salida en una capa posterior.

## 1-bronze · ingesta con procedencia

Esta capa contendrá lecturas reproducibles de cada fuente, con cambios mínimos para almacenarlas y procesarlas. Los archivos mensuales, las hojas de Excel y las tablas de SQLite deben poder rastrearse hasta el original.

Además de los valores recibidos, se propone conservar:

- Fuente, archivo y, cuando corresponda, hoja o tabla de origen.
- Identificador original del aviso o registro, si existe.
- Fecha de ingesta y referencia que permita localizar el registro original.
- Parámetros de lectura y errores encontrados, documentados junto al proceso.

Los nombres definitivos de estos campos se acordarán en V1. Esta capa debe permitir explicar de dónde salió cada dato y reproducir la lectura.

## 2-silver · limpieza e integración nacional

Esta capa contendrá datos con estructuras comparables entre las tres vías de ingreso. Las reglas se definirán después del reconocimiento de las fuentes.

- Tipar identificadores, números y fechas conservando los valores originales necesarios para la trazabilidad.
- Normalizar ubicaciones, direcciones y categorías con criterios documentados.
- Conservar moneda, tipo de operación y fecha al comparar precios.
- Separar los conceptos de registro de aviso, unidad inmobiliaria y evento de publicación.
- Verificar las relaciones con historial y CRM antes de utilizar sus claves.
- Conservar título, descripción y atributos estructurados para contrastarlos posteriormente.

Compartir dirección, edificio o coordenadas será evidencia parcial de identidad. Los avisos originales y las ofertas de distintas inmobiliarias deben seguir siendo rastreables durante la comparación.

## 3-gold · tablas del escenario 9

Esta capa contendrá salidas preparadas para el análisis, la evaluación y las herramientas de consulta del área. Se proponen los siguientes conjuntos; sus nombres y esquemas todavía no están definidos:

| Conjunto propuesto | Qué permitirá revisar o responder |
| --- | --- |
| Pares candidatos y propuestas de agrupación | Qué avisos podrían representar la misma unidad y qué evidencia sostiene la propuesta |
| Secuencias de posible republicación | Qué bajas y altas se relacionan con una misma propiedad e inmobiliaria, y en qué período |
| Contradicciones por aviso y atributo | Qué campo y qué fragmento de texto resultan incompatibles |
| Evidencias y decisiones de revisión | Por qué se aceptó, rechazó o dejó pendiente una sugerencia |
| Muestra de referencia y resultados de evaluación | Cómo se comprueban los aciertos y errores, con cobertura y criterios de revisión documentados |

En V1 se documentará el contrato de las primeras tablas: qué representa una fila, claves, columnas, tipos, procedencia, reglas de generación y controles. Las features, predicciones y evidencias de etapas posteriores se incorporarán cuando se implementen.

Una secuencia detectada no demuestra por sí sola una infracción. Las decisiones sobre publicación y sanciones deben apoyarse en evidencia revisada y en la política que provea la cátedra.

## Estado actual · V0

Las carpetas están preparadas, pero todavía no se descargaron ni inspeccionaron los archivos del paquete en este proyecto. Los contenidos de bronze, silver y gold son una propuesta para las siguientes etapas.

Para continuar:

1. Descargar el paquete en `data/0-raw/`.
2. Reconocer todas las fuentes y completar [el inventario](../docs/inventario-fuentes.md) con columnas, cantidades, fechas y problemas observados.
3. Confirmar cuáles aportan al caso y actualizar [ficha.md](../ficha.md).
4. Definir lectores, esquemas, relaciones y transformaciones con la consigna V1.

Cada sistema fue exportado en una fecha distinta. La documentación indica que los sistemas internos llegan hasta el **31 de julio de 2026**; verificar el período real de cada fuente y el significado de sus fechas.

La documentación del paquete no incluye un diccionario de datos. Su construcción detallada y la documentación de relaciones forman parte de la etapa de ingeniería de datos.

## Reglas de uso

- Mantener los originales en `0-raw/` y guardar resultados en la capa que corresponda.
- Documentar las entradas, las salidas y las reglas de cada transformación.
- Conservar la procedencia al integrar registros y al generar evidencias.
- Mantener los datos y sus transformaciones fuera de Git; versionar documentación y código.
- Registrar modelos, índices y otras salidas de ejecución en `artifacts/`, también local.

El diseño general está en [el flujo propuesto](../docs/flujo-propuesto.md) y los acuerdos se registran en [decisiones.md](../docs/decisiones.md).
