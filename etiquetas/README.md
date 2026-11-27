# Etiquetado a mano · Entrega 2

No existe una lista con los duplicados correctos, así que el equipo la arma. Es la "hoja de respuestas" que
define la ficha: sirve para **entrenar** los modelos y para **medir** si aciertan.

## Qué hay acá

| Archivo | Para qué |
|---|---|
| `para_etiquetar/pares_<nombre>.xlsx` | Una planilla por integrante con 100 pares. **Es lo único que hay que abrir para etiquetar.** |
| `muestra_maestra.csv` | La muestra completa con puntaje, estrato y pesos. **No abrir antes de terminar de etiquetar** (el puntaje influye en la decisión). |
| `respuestas/` | Acá se guardan las planillas ya completadas. |
| `etiquetas_finales.csv` | Resultado de consolidar (lo crea el script). |
| `resolucion_conflictos.csv` | Pares donde dos personas respondieron distinto (lo crea el script). |

## Pasos

1. Cada integrante abre **su** planilla (`pares_Araujo`, `pares_Ferrazzano`, `pares_Kozak`, `pares_Leconte`, `pares_Rodriguez`), lee la hoja `LEEME` y completa la columna `etiqueta` en los 100 pares.
2. Guarda el archivo con el mismo nombre en `etiquetas/respuestas/`.
3. Cuando estén las cinco: `python scripts/e2_consolidar_etiquetas.py`.
4. El script muestra el acuerdo entre quienes vieron el mismo par y crea `resolucion_conflictos.csv`. Entre todos se completa la columna `etiqueta_final` de los desacuerdos y se vuelve a correr el script.
5. Con `etiquetas_finales.csv` completo se corre el notebook `notebooks/E2-features-modelos/`.

## Cómo está armada la muestra (para la memoria técnica)

- **400 pares** de los 3.940.820 de `pares_candidatos`, muestreados por estratos: origen del par (misma fuente, cruce entre fuentes, red NEA, lotes) y banda de puntaje (S1 = 1,0; S2 = 0,9–1,0; S3 = 0,8–0,9; S4 = 0,7–0,8). Se sobrerrepresentan los cruces entre fuentes y la red NEA porque son pocos pero importantes.
- Cada par guarda su **peso de muestreo** (cuántos pares de la población representa) para poder ponderar las métricas.
- **Ningún aviso aparece en dos pares** (800 avisos distintos).
- **100 pares los ven dos personas** (40 por integrante) para medir el acuerdo (kappa de Cohen). Los otros 300 los ve una sola.
- A quien etiqueta **no se le muestra el puntaje** para evitar que se deje llevar por él.
- Semilla fija (42): `python scripts/e2_preparar_etiquetado.py` reproduce la misma muestra. **No volver a correrlo después de empezar a etiquetar:** reemplaza las planillas.

## Resolución de los desacuerdos

De los 100 pares dobles, 10 tuvieron respuestas distintas (acuerdo 90 %, kappa de Cohen 0,84, medidos antes de
resolver). En ninguno una persona respondió "misma" y la otra "distinta".

## Límites que hay que declarar

- La muestra solo contiene pares que el bloqueo de la entrega 1 ya propuso. El recall que se mida es sobre **estos candidatos**, no sobre todos los duplicados reales del catálogo: los que el bloqueo nunca propuso no se ven.
- Con 400 pares y un solo etiquetador en la mayoría, las etiquetas tienen error. El kappa de los pares dobles da una idea de cuánto.
- La planilla no incluye fotos ni URL: se decide con datos y texto.
