# Laboratorio Integrador · TPI · ODD

- **Cátedra:** Ciencia de Datos 2026.
- **Equipo:** ODD · O'Reilly-Driven Decision (Equipo 9).
- **Situación:** 9 · Avisos a unificar o corregir.
- **Área:** Calidad del catálogo de Properati.
- **Alcance:** Nacional (Catálogo de avisos, Feed de inmobiliarias y Red del NEA).

> **Del dato a la decisión:** Identificar avisos de una misma propiedad física, detectar posibles republicaciones y señalar contradicciones entre ficha técnica y texto libre con evidencia auditable para su revisión.

---

## Datos del equipo

**Nombre:** ODD · O'Reilly-Driven Decision.

**Integrantes (5):**
1. Araujo, Sabrina.
2. Ferrazzano, Máximo Agustín.
3. Kozak Riehme, Paula.
4. Leconte, Santiago.
5. Rodríguez Scornik, Matías.

---

## Estado de las Entregas

| Versión | Etapa | Resultado del Proyecto | Estado | Artefactos y Documentación |
| :---: | :--- | :--- | :---: | :--- |
| **`v0`** | **Pre-entrega · E0** | Problema, reconocimiento de fuentes y plan inicial | **Completada** | [`ficha.md`](ficha.md) · [Inventario](docs/referencias/inventario-fuentes.md) |
| **`v1`** | **Ingeniería de datos · E1** | Pipeline Medallion (Bronze $\rightarrow$ Silver $\rightarrow$ Gold), orquestador único y contratos | **Completada** | [`main.py`](main.py) · [Contrato Gold](docs/contrato_datos_gold.md) · [`notebooks/`](notebooks/) |
| **`v2`** | **Features y ML · E2** | Modelado predictivo de duplicados y candidatos a revisión | *Próxima etapa* | Modelos y features en `data/3-gold/` |
| **`v3`** | **NLP · E3** | Extracción de atributos y contradicciones texto vs. ficha | *Pendiente* | Evidencias textuales y clasificación |
| **`v4`** | **Text-to-SQL y RAG · E4** | Consultas en lenguaje natural y recuperación de políticas | *Pendiente* | Base vectorial y agentes de consulta |
| **`v5`** | **Agentes · E5** | Asistente inteligente para el flujo de revisión de casos | *Pendiente* | Prototipo integrado |

---

## Arquitectura de Datos Implementada (Medallion)

El pipeline implementa una arquitectura Lakehouse desacoplada y de alto rendimiento utilizando **DuckDB**, **Apache Parquet (ZSTD)** y **PyArrow**:

```mermaid
flowchart LR
    subgraph Raw["data/0-raw/"]
        R1["catalogo_avisos.csv"]
        R2["feed_inmobiliarias/"]
        R3["red_nea/"]
        R4["crm_properati.sqlite"]
        R5["historial_publicacion.csv"]
    end

    subgraph Bronze["data/1-bronze/"]
        B1["15 Tablas Parquet"]
        B2["batch_id & hashing SHA-256"]
        B3["ingestion_manifest.json"]
    end

    subgraph Silver["data/2-silver/"]
        S1["silver_avisos.parquet (1.2M)"]
        S2["silver_inmobiliarias.parquet"]
        S3["silver_historial_eventos.parquet"]
        S4["silver_captaciones.parquet"]
        S5["ASOF Join Dólar Oficial/MEP"]
        S6["silver_quality_report.json"]
    end

    subgraph Gold["data/3-gold/"]
        G1["avisos_unificados.parquet"]
        G2["pares_candidatos.parquet (7M)"]
        G3["eventos_republicacion.parquet (1.1M)"]
        G4["flags_contradiccion.parquet (16.7k)"]
        G5["resumen_inmobiliaria_mes.parquet"]
        G6["gold_quality_report.json (100% OK)"]
    end

    Raw -->|Ingesta Inmutable| Bronze
    Bronze -->|Normalización & ASOF Join| Silver
    Silver -->|Bloqueo Espacial & KPIs| Gold
```

### Métricas Clave de la Capa Gold (Entrega 1)
- **`avisos_unificados`:** 1.205.245 avisos conformados a nivel nacional.
- **`pares_candidatos`:** 6.966.532 pares deduplicados con bloqueo espacial fino anti-boundary effect, tolerancia continua ($\le 15\%$ superficie, $\le 1$ ambiente) y solapamiento temporal (939k unificación automática y 6M revisión humana). Cumplimiento estricto: **0 lotes y 0 departamentos del mismo edificio en unificación automática**.
- **`eventos_republicacion`:** 1.113.245 secuencias de baja $\rightarrow$ alta de la misma inmobiliaria sobre la misma propiedad en $\le 30$ días (discriminando reseteos de antigüedad de cambios comerciales legítimos).
- **`flags_contradiccion`:** 16.756 alertas de discrepancia entre ficha estructurada y texto libre.
- **`resumen_inmobiliaria_mes`:** 30.988 registros con cálculo de `republico_mas_de_5_flag` (**404 inmobiliarias infractoras identificadas** en respuesta a la Pregunta 1 de gerencia).

---

## Estructura del Repositorio

```text
.
├── main.py                         # Punto de entrada maestro (Single-Command Runner)
├── requirements.txt                # Dependencias fijadas del entorno
├── ficha.md                        # Ficha técnica oficial del problema (Entrega 0 y 1)
├── docs/
│   ├── contrato_datos_gold.md      # Contrato formal de datos de la capa Gold
│   ├── plan-capa-bronze.md         # Diseño arquitectónico capa Bronze
│   ├── plan-capa-silver.md         # Diseño arquitectónico capa Silver
│   ├── plan-capa-gold.md           # Diseño arquitectónico capa Gold
│   └── referencias/                # Contexto del negocio y relevamiento
├── data/
│   ├── 0-raw/                      # Fuentes originales sin procesar (inmutables)
│   ├── 1-bronze/                   # Tablas crudas en Parquet con trazabilidad y batch_id
│   ├── 2-silver/                   # Datos limpios, tipificados y convertidos a USD
│   └── 3-gold/                     # Tablas modeladas para analítica, ML y tableros
├── notebooks/                      # Notebooks interactivos de entrega por capa
│   ├── 01_ingesta_bronze.ipynb     # Auditoría de ingesta y manifiesto
│   ├── 02_normalizacion_silver.ipynb # Normalización, ASOF Join y calidad Silver
│   └── 03_modelado_gold.ipynb      # Deduplicación y respuesta a las 5 preguntas
└── src/                            # Código fuente modular
    ├── bronze/                     # Ingesta y generación de manifiesto
    ├── silver/                     # Transformación y normalizadores modulares
    │   └── normalizers/            # Geo, fechas, numérico, divisas, taxonomía y texto
    ├── gold/                       # Bloqueo espacial, republicaciones, flags y KPIs
    ├── io/                         # Lectores especializados de alta velocidad
    └── utils/                      # Rutas y hashing seguro
```

---

## Guía Rápida de Instalación y Ejecución

Para cualquier persona que clone el repositorio por primera vez, el pipeline puede configurarse y ejecutarse de punta a punta con los siguientes pasos:

### 1. Clonar el repositorio
```bash
git clone https://github.com/CienciadeDatos2026/tpi-ODD.git
cd tpi-ODD
```

### 2. Configurar el entorno virtual de Python (3.10+)

* **En Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .venv\Scripts\Activate.ps1
  ```

* **En Linux / macOS:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

### 3. Instalar las dependencias
```bash
pip install -r requirements.txt
```

### 4. Ubicar los datos crudos en `data/0-raw/`
Colocar los archivos del paquete provisto dentro de `data/0-raw/`:
- `catalogo_avisos.csv`
- `feed_inmobiliarias/` (archivos JSON mensuales)
- `red_nea/` (archivos Excel / CSV)
- `crm_properati.sqlite`
- `historial_publicacion.csv`
- *(Archivos complementarios opcionales: `usuarios.csv`, `campanias.csv`, `plan_obras_nea.csv`)*

### 5. Ejecutar el pipeline completo (1 solo comando)
Para ejecutar la ingesta, normalización y modelado analítico completo:
```bash
python main.py
```
*Tiempo estimado de ejecución completa: **~2.5 a 3 minutos** para los 5+ millones de registros crudos.*

#### Ejecución granular por capa (opcional):
```bash
python main.py --layer bronze  # Ejecuta solo la capa Bronze (~40 s)
python main.py --layer silver  # Ejecuta solo la capa Silver (~75 s)
python main.py --layer gold    # Ejecuta solo la capa Gold (~50 s)
```

---

## Exploración de Notebooks y Validación de Calidad

Para interactuar visualmente con los datos y comprobar los resultados analíticos:

```bash
jupyter notebook
```

Abra y ejecute en orden:
1. **[`notebooks/01_ingesta_bronze.ipynb`](notebooks/01_ingesta_bronze.ipynb):** Inspección de fuentes originales y validación de `ingestion_manifest.json`.
2. **[`notebooks/02_normalizacion_silver.ipynb`](notebooks/02_normalizacion_silver.ipynb):** Limpieza, tipología unificada, serie de dólar MEP/Oficial y `silver_quality_report.json`.
3. **[`notebooks/03_modelado_gold.ipynb`](notebooks/03_modelado_gold.ipynb):** Verificación contractual y **respuestas a las 5 preguntas de gerencia**:
   - **Pregunta 1:** ¿Qué inmobiliarias republicaron más de cinco avisos este mes? (`republico_mas_de_5_flag = TRUE`).
   - **Pregunta 2:** ¿Cuántos avisos activos son la misma propiedad publicada más de una vez y de qué fuente vienen?
   - **Pregunta 3:** ¿Qué avisos tienen contradicciones entre el título y la ficha?
   - **Pregunta 4:** ¿Qué avisos de esta semana necesitan revisión humana?
   - **Pregunta 5:** Política de publicación, sanciones y derecho a descargo.

---

## Documentación y Referencias
- [Ficha Técnica Oficial del Proyecto (Entrega 0 y 1)](ficha.md)
- [Contrato de Datos de la Capa Gold](docs/contrato_datos_gold.md)
- [Properati: La Organización](docs/referencias/organizacion.md)
- [Situación 9 · Avisos a unificar o corregir](docs/referencias/situacion-09.md)
- [Inventario Inicial de Fuentes](docs/referencias/inventario-fuentes.md)
