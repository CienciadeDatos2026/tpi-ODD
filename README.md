# Laboratorio Integrador · TPI · ODD

- **Cátedra:** Ciencia de Datos 2026.
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9).
- **Situación:** 9 · Avisos a unificar o corregir.
- **Área:** Calidad del catálogo de Properati.
- **Alcance:** todo el país; catálogo, feed de inmobiliarias y red del NEA.

> Del dato a la decisión: identificar avisos de una misma propiedad, detectar posibles republicaciones y señalar contradicciones con evidencia para revisar cada caso.

---

## Datos del equipo

**Nombre:** ODD · O'Reilly-Driven Decision.

**Integrantes (5):**

1. Araujo, Sabrina.
2. Ferrazzano, Máximo Agustín.
3. Kozak Riehme, Paula.
4. Leconte, Santiago.
5. Rodríguez Scornik, Matías.

La organización, los usuarios de GitHub y las responsabilidades se documentan en [ficha.md](ficha.md).

---

## Qué problema resolvemos

Los avisos llegan a Properati por el catálogo, el feed de inmobiliarias y las planillas de la red del NEA. Una misma propiedad puede aparecer varias veces, una publicación puede darse de baja y volver a subir, y sus campos pueden contradecir lo que dice el título o la descripción.

El área de Calidad del catálogo necesita encontrar estos casos sin perder publicaciones legítimas por una unificación incorrecta. El proyecto propone integrar las fuentes, comparar avisos y generar sugerencias acompañadas de procedencia, evidencia e incertidumbre para su revisión.

Trabajamos con **alcance nacional** y distinguimos tres problemas:

- **Duplicados:** reconocer avisos de la misma unidad física aunque cambien la fuente o la inmobiliaria.
- **Republicaciones:** reconstruir secuencias de bajas y altas de una misma propiedad, diferenciando el evento observado de su posible motivo.
- **Contradicciones:** contrastar datos estructurados con afirmaciones del título y la descripción.

El detalle del pedido, las métricas propuestas, el alcance y los riesgos está en [la ficha del equipo](ficha.md).

---

## Entregas del laboratorio

Esta es la hoja de ruta inicial. Las actividades y los artefactos de V1–V5 son una propuesta que se ajustará a cada consigna. Las fechas y los formatos de presentación quedan a confirmar con la cátedra.

| Versión | Etapa | Resultado previsto para el caso 9 | Estado | Documentación o artefacto |
| --- | --- | --- | --- | --- |
| `v0` | Pre-entrega · E0 | Problema, reconocimiento de fuentes y organización | En curso | [Ficha](ficha.md) y [guía V0](docs/v0.md) |
| `v1` | Ingeniería de datos | Ingesta, normalización, integración y contratos de datos | Pendiente | Capas bronze, silver y gold; futuros notebooks en `notebooks/` |
| `v2` | Features y ML | Comparación de avisos, candidatos a duplicados y evaluación | Pendiente | Features y modelos en `data/3-gold/` y `artifacts/` |
| `v3` | NLP | Atributos y contradicciones entre texto y campos | Pendiente | Evidencias textuales y resultados de evaluación |
| `v4` | Text-to-SQL y RAG | Consultas sobre avisos y recuperación de políticas disponibles | Pendiente | Consultas y componentes de recuperación |
| `v5` | Agentes | Asistencia al flujo de revisión de casos | Pendiente | Integración y demostración del sistema |

**Entrega actual:** V0 corresponde a la **Entrega 0**. La consigna pide el tag **`E0`** sobre el commit con la ficha completa.

---

## Estructura del repositorio

```text
.
├── README.md
├── ficha.md                        # Entrega 0; borrador en revisión
├── .gitignore
├── docs/
│   ├── v0.md                       # Guía y checklist de E0
│   ├── inventario-fuentes.md        # Reconocimiento de las fuentes
│   ├── decisiones.md               # Acuerdos y cuestiones pendientes
│   ├── flujo-propuesto.md          # Fuentes → capas → revisión
│   └── referencias/                # Material de la cátedra recibido
├── data/
│   ├── README.md                   # Fuentes, capas y reglas de uso
│   ├── 0-raw/                      # Fuentes originales
│   ├── 1-bronze/                   # Ingesta cruda con procedencia
│   ├── 2-silver/                   # Datos limpios y comparables del país
│   └── 3-gold/                     # Tablas y evidencias del caso 9
├── notebooks/                      # Exploración y desarrollo por etapa
├── src/                            # Código compartido
├── artifacts/                      # Local: modelos, índices y otras salidas
└── slides/                         # Presentaciones y demostraciones
```

La [guía de datos](data/README.md) detalla el propósito de cada capa. Se versionan su README y los marcadores de las carpetas; los datos originales y transformados permanecen locales.

### Cómo se comunican las etapas

| De → a | Qué se comparte | Dónde se guarda |
| --- | --- | --- |
| Fuentes → V1 | Paquete original | `data/0-raw/` |
| Ingesta → normalización | Registros por fuente con procedencia | `data/1-bronze/` |
| Normalización → integración | Avisos y eventos comparables, con sus valores originales conservados | `data/2-silver/` |
| V1 → etapas posteriores | Tablas preparadas y relaciones documentadas | `data/3-gold/` |
| V2/V3 → revisión e integración | Candidatos, modelos y evidencias de duplicados o contradicciones | `data/3-gold/` y `artifacts/` |
| V4 → V5 | Consultas y recuperación de documentos internos disponibles | `src/` y `artifacts/` |

Los intercambios entre notebooks se harán mediante archivos con entradas y salidas documentadas. El código reutilizable se ubicará en `src/`.

---

## Datos · estado actual

- **Fuente:** [paquete oficial de Properati de la cátedra](https://drive.google.com/drive/folders/1zRz_h36X5IwhA4EyRjUIQQyO55HliNsn).
- **Ubicación local:** `data/0-raw/`, conservando los nombres y las subcarpetas del paquete.
- **Fuentes principales:** `catalogo_avisos.csv`, `feed_inmobiliarias/` y `red_nea/`.
- **Complementarias propuestas:** `historial_publicacion.csv` y `crm_properati.sqlite`, sujetas a inspección.
- **Cobertura:** nacional; fechas, formatos efectivos y cantidades pendientes de verificar por fuente.
- **Estado:** los archivos del paquete todavía no se incorporaron al entorno local del proyecto.

El listado completo del paquete está en [data/README.md](data/README.md). Las observaciones reales de apertura se completarán en [el inventario](docs/inventario-fuentes.md).

---

## Cómo preparar y ejecutar el proyecto

### V0 · reconocimiento y documentación

1. Clonar el repositorio y abrir su raíz.
2. Descargar el paquete oficial y colocar su contenido en `data/0-raw/`.
3. Leer la [guía V0](docs/v0.md), reconocer las fuentes y completar el inventario y la ficha.

La estructura de capas se conserva mediante archivos `.gitkeep`. Para recrear las carpetas locales en PowerShell:

```powershell
New-Item -ItemType Directory -Force -Path data/0-raw, data/1-bronze, data/2-silver, data/3-gold, artifacts | Out-Null
```

E0 se centra en documentación y reconocimiento: todavía no hay un pipeline ni notebooks ejecutables y no hace falta instalar dependencias de Python para esta entrega.

### A partir de V1

Definir el entorno de Python y registrar las dependencias efectivamente utilizadas. Cada futuro notebook deberá indicar su propósito, entradas, salidas y forma de ejecución desde un entorno limpio. El orden de ejecución se documentará cuando se implementen los componentes.

---

## Checklist Entrega 0 · V0

- [x] Equipo e integrantes identificados.
- [x] Estructura inicial y capas de datos preparadas.
- [x] Ficha inicial y [flujo propuesto](docs/flujo-propuesto.md) adaptados al caso 9.
- [x] Datos y transformaciones excluidos de Git.
- [ ] Descargar el paquete y reconocer todas las fuentes.
- [ ] Completar columnas, cantidades, fechas y problemas observados en el inventario.
- [ ] Acordar métricas, alcance operativo y estrategia de evaluación.
- [ ] Completar usuarios de GitHub, responsables y forma de trabajo.
- [ ] Revisar la ficha entre integrantes y verificar el acceso de la cátedra.
- [ ] Crear y subir el commit definitivo y su tag `E0`.
- [ ] Entregar el enlace al repositorio en el aula.

La ficha sigue siendo un borrador hasta completar la inspección y los acuerdos del equipo.

---

## Referencias

- [Situación 9 · Avisos a unificar o corregir](docs/referencias/situacion-09.md).
- [Properati: la organización](docs/referencias/organizacion.md).
- [Consigna de la Entrega 0](docs/referencias/entrega-0.md).
- [Descripción del paquete de fuentes](docs/referencias/datos.md).
- [Procedencia de las copias de referencia](docs/referencias/ORIGENES.md).
