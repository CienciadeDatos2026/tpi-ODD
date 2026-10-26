# Registro de decisiones

Separar lo establecido por la cátedra de las propuestas que el equipo todavía debe revisar. Agregar una entrada cuando una inspección o acuerdo cambie el enfoque; incluir su motivo y evidencia.

## Base confirmada en los documentos

| ID | Decisión o restricción | Evidencia |
| --- | --- | --- |
| D01 | Equipo 9 · ODD, área Calidad del catálogo | [Asignación](referencias/situaciones.md) y [caso 9](referencias/situacion-09.md) |
| D02 | Alcance nacional con catálogo, feed y red NEA | Sección «Alcance» del caso 9 |
| D03 | El pedido incluye identidad de propiedades, republicaciones y contradicciones | Preguntas del caso 9 |
| D04 | No hay etiquetas de duplicados correctos provistas | Sección «El desafío» del caso 9 |
| D05 | E0 requiere ficha y reconocimiento de fuentes, sin código de análisis; tag `E0` | [Consigna E0](referencias/entrega-0.md) |

## Convenciones adoptadas para este armado

| ID | Convención | Motivo |
| --- | --- | --- |
| D06 | Guardar originales en `data/0-raw/` y excluir de Git los datos de todas las capas, conservando README y marcadores | Cumplir E0 y conservar el paquete recibido |
| D07 | Mantener la ficha como borrador hasta inspeccionar datos y revisar con el equipo | No presentar propuestas u opiniones del contexto como resultados |
| D08 | Reservar `notebooks/` y `src/` para etapas posteriores | La etapa actual se centra en la formulación y el reconocimiento |
| D09 | Organizar `data/` en `0-raw/`, `1-bronze/`, `2-silver/` y `3-gold/` | Adaptar la estructura solicitada por el equipo a la ingesta, integración nacional y salidas del caso 9; ver [guía de datos](../data/README.md) |

## Acuerdos pendientes del equipo

| ID | Tema | Propuesta inicial | Qué falta resolver |
| --- | --- | --- | --- |
| P01 | Identidad de propiedad | Misma unidad física; dirección y edificio no son suficientes | Casos de operaciones distintas, lotes y unidades en pozo |
| P02 | Tratamiento de errores | Priorizar evitar unificaciones incorrectas y revisar sugerencias | Metas de precisión, capacidad de revisión y condiciones de automatización |
| P03 | Evaluación | Muestra con evidencia, dos revisores y resolución de desacuerdos | Tamaño, selección, cobertura y separación de evaluación |
| P04 | Período y campos utilizables | Decidir después de reconocer cada fuente | Fechas reales, tipos de inmueble, operaciones y claves |
| P05 | Organización | Cinco integrantes identificados; ramas por tarea y revisión por pull request | Usuarios de GitHub, responsables, reuniones y acceso de cátedra |
| P06 | Política de publicación | Registrar evidencia sin deducir sanciones a partir de una alerta | Disponibilidad de la política y criterios del área |

## Plantilla para nuevos acuerdos

```text
ID:
Fecha y participantes:
Estado: propuesta / acordado / revisado
Decisión:
Evidencia o motivo:
Consecuencia para el proyecto:
Qué podría hacerla cambiar:
```
