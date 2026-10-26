# Inventario inicial de fuentes

**Estado:** pendiente de descarga y apertura de archivos.

**Origen del listado:** [descripción del paquete](referencias/datos.md), [contexto](referencias/organizacion.md) y [caso 9](referencias/situacion-09.md).

**Paquete:** [carpeta oficial de Drive](https://drive.google.com/drive/folders/1zRz_h36X5IwhA4EyRjUIQQyO55HliNsn).

**Ubicación local acordada para el proyecto:** `data/0-raw/`, según [la guía de capas](../data/README.md).

Los nombres y formatos siguientes son los anunciados por la cátedra. No se pudo listar el Drive desde las herramientas de esta sesión y no hay archivos del paquete en el repositorio. No se conocen todavía sus columnas, cantidades de filas ni rangos temporales reales.

## Fuentes anunciadas y prioridad propuesta

| Fuente | Formato anunciado | Utilidad posible para el caso 9 | Qué reconocer en V0 | Estado |
| --- | --- | --- | --- | --- |
| `catalogo_avisos.csv` | CSV | Principal: avisos, atributos y texto | Esquema, unidad de fila, identificadores, cobertura, campos y fechas disponibles | Pendiente |
| `feed_inmobiliarias/` | Archivos mensuales; JSON según el contexto | Principal: avisos de la vía automática | Archivos/meses, estructura, variantes por inmobiliaria y posibles identificadores | Pendiente |
| `red_nea/` | Planillas de Excel según el contexto | Principal: avisos de la vía regional | Ciudades, archivos, hojas, encabezados, direcciones y fechas | Pendiente |
| `historial_publicacion.csv` | CSV | Complementaria: secuencias de publicación, cambios y bajas | Tipos de evento, granularidad temporal, identificadores y período | Pendiente |
| `crm_properati.sqlite` | SQLite | Complementaria: posibles vínculos con inmobiliarias y publicaciones | Tablas, esquemas, conteos y claves candidatas; lectura sin modificar la base | Pendiente |
| `usuarios.csv` | CSV | Evaluar si aporta; su relación con la identidad de propiedades no está establecida | Columnas, cantidad, fechas y vínculo posible con el caso | Pendiente |
| `navegacion/` | Archivos mensuales; formato por verificar | Evaluar si aporta evidencia de uso o impacto en etapas posteriores | Formatos, variantes temporales, campos, cantidades y período | Pendiente |
| `consultas/` | Archivos mensuales; formato por verificar | Evaluar si aporta evidencia de confusión o impacto | Formatos, campos, cantidades, período y posibles claves a avisos | Pendiente |
| `reclamos.csv` | CSV | Posible apoyo para identificar problemas reportados, sujeto a verificar contenido y claves | Campos, cantidades, fechas y relación posible con avisos/inmobiliarias | Pendiente |
| `campanias.csv` | CSV | Sin uso central identificado; justificar selección o descarte luego de abrir | Campos, cantidades, período y pertinencia para el caso | Pendiente |
| `emprendimientos/` | Varios archivos; formatos por verificar | Posible contexto para distinguir unidades de un mismo desarrollo | Archivos, formatos, unidades, claves y cobertura | Pendiente |
| `plan_obras_nea.csv` | CSV | Sin uso central identificado; justificar selección o descarte luego de abrir | Campos, cantidades, período y pertinencia para el caso | Pendiente |

El contexto relata faltantes, duplicados y diferencias de formatos. Se registrarán como observaciones únicamente cuando se reproduzcan al abrir las fuentes. El límite del 31 de julio de 2026 corresponde a los sistemas internos según la documentación; completar las fechas efectivas de cada fuente.

## Registro de inspección

Copiar este bloque por fuente y, cuando cambie la estructura, por archivo o variante mensual. Para SQLite y Excel agregar una fila por tabla u hoja relevante.

### Fuente: pendiente

- **Persona y fecha de inspección:** pendiente.
- **Ruta relativa a `data/0-raw/`:** pendiente.
- **Archivos o variantes cubiertos por esta inspección:** pendiente.
- **Herramienta y forma de lectura:** pendiente.
- **Formato, codificación, separador y parámetros necesarios:** pendiente o no aplica.
- **Qué representa un registro:** pendiente.
- **Cantidad de registros:** pendiente; indicar si es total o estimación y cómo se contó.
- **Campo de fecha y qué significa:** pendiente o no disponible.
- **Fecha mínima / máxima:** pendiente o no disponible.
- **Columnas reales:** pendiente.
- **Identificador propio, nulos y unicidad observada:** pendiente.
- **Claves candidatas para unir con otras fuentes:** pendiente; no equivale a relación verificada.
- **Problemas observados y cómo reproducirlos:** pendiente.
- **Decisión para el proyecto y justificación:** pendiente.
- **Dudas que quedan:** pendiente.

| Archivo, tabla u hoja | Filas | Columnas | Campo temporal | Desde / hasta | Método de conteo y observaciones |
| --- | --- | --- | --- | --- | --- |
| Pendiente | Pendiente | Pendiente | Pendiente | Pendiente | Pendiente |

## Relaciones por verificar

| Relación propuesta | Qué se necesita comprobar | Resultado |
| --- | --- | --- |
| Aviso ↔ historial | Campos de referencia, proporción de coincidencias y eventos sin aviso asociado | Pendiente |
| Aviso ↔ publicación/inmobiliaria del CRM | Tablas reales, claves y cobertura; nombres parecidos no garantizan identidad | Pendiente |
| Catálogo ↔ feed ↔ NEA | Atributos comparables e identificadores por origen; separar identidad de registro e identidad de propiedad | Pendiente |

## Aspectos a verificar sugeridos por el contexto

- Cambios en la cobertura desde abril de 2026 por el ingreso vía feed.
- Posibles códigos distintos para una misma publicación o unidad.
- Diferencias de escritura en direcciones y barrios del NEA.
- Campos incompletos cuyo contenido podría estar en título o descripción.
- Diferencias de moneda, tipo de operación y fecha que vuelvan inválida una comparación directa.

Este inventario es el reconocimiento de E0. El diccionario detallado, los tipos definitivos y la validación de relaciones corresponden al trabajo posterior de ingeniería de datos.
