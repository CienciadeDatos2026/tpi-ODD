# Datos · fuentes y capas medallion

**Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9).

**Situación:** 9 · Avisos a unificar o corregir · Calidad del catálogo.

**Alcance:** todo el país, incluyendo catálogo, feed de inmobiliarias y red del NEA.

El paquete reúne fuentes de Properati que provienen de sistemas distintos, con formatos, nombres y problemas propios. La organización por capas conserva los originales y separa la ingesta, la normalización y las tablas para detectar duplicados, posibles republicaciones y contradicciones.

> El catálogo de avisos es un dataset público de Properati. Los sistemas internos, las personas, las inmobiliarias, las consultas y los reclamos son ficticios y fueron creados para el laboratorio.

## Capas medallion

| Carpeta | Rol | ¿En Git? |
| --- | --- | --- |
| `0-raw/` | Fuentes tal como llegan | Solo `.gitkeep`; archivos originales locales |
| `1-bronze/` | Ingesta cruda o casi cruda | Solo `.gitkeep`; datos locales |
| `2-silver/` | Datos limpios, tipados y unificados | Solo `.gitkeep`; datos locales |
| `3-gold/` | Tablas para el análisis del escenario 9 | Solo `.gitkeep`; datos locales |

Se versionan este README y los marcadores de las cuatro carpetas. Los datos y sus transformaciones quedan excluidos mediante `.gitignore`.

## 0-raw · fuentes originales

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

## Estado actual · V0

Las carpetas están preparadas, pero todavía no se descargaron ni inspeccionaron los archivos del paquete en este proyecto.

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

Los acuerdos se registran en [decisiones.md](../docs/decisiones.md).
