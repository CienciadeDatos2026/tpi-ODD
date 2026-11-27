"""Text-to-SQL sobre el esquema estrella (`data/3-gold/gold_estrella.duckdb`).

Flujo: pregunta en español -> prompt con esquema y ejemplos -> LLM (Gemini, con respaldo)
-> extracción y validación del SQL (una sola sentencia SELECT, sin leer archivos)
-> ejecución en solo lectura. Si DuckDB devuelve un error, se le muestra al LLM para que
corrija la consulta, hasta `max_intentos`.

Uso por consola:
    python -m src.e4.text_to_sql "¿Cuántas contradicciones de severidad ALTA hay por región?"
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional, Tuple

import duckdb

from src.e4.esquema import describir_esquema
from src.e4.llm import ClienteLLM, ProveedorNoDisponible
from src.gold.star_schema import ruta_estrella
from src.utils.paths import get_project_root

NO_RESPONDIBLE = "NO_RESPONDIBLE"

SISTEMA = f"""Sos un analista de datos. Traducís preguntas en español a UNA consulta SQL de DuckDB sobre un
esquema estrella de avisos inmobiliarios de Properati (duplicados, republicaciones y contradicciones).
Reglas:
- Respondé solo con la consulta dentro de un bloque ```sql ... ```, sin explicación.
- Una sola sentencia SELECT (se permite WITH). Nunca INSERT, UPDATE, DELETE, CREATE, DROP, ATTACH, COPY, PRAGMA ni SET.
- Usá solo las tablas y columnas del esquema. Uní los hechos con las dimensiones por las relaciones indicadas.
- Las fechas de los hechos son claves AAAAMMDD hacia dim_fecha.id_fecha; para meses usá dim_fecha.anio_mes ('AAAA-MM').
- Para nombres de lugares o inmobiliarias usá ILIKE con comodines, porque la escritura puede variar.
- En listados, limitá a 50 filas salvo que la pregunta pida otra cantidad. Ordená de forma que la respuesta sea clara.
- Si la pregunta no se puede responder con estos datos, respondé exactamente {NO_RESPONDIBLE}."""

EJEMPLOS: List[Tuple[str, str]] = [
    (
        "¿Qué inmobiliarias republicaron más de 5 avisos en abril de 2026?",
        """SELECT i.id_inmobiliaria, i.razon_social, i.plan, f.republicaciones_mes
FROM fact_inmobiliaria_mes f
JOIN dim_inmobiliaria i ON i.id_inmobiliaria = f.id_inmobiliaria
JOIN dim_fecha d ON d.id_fecha = f.id_fecha_mes
WHERE d.anio_mes = '2026-04' AND f.republicaciones_mes > 5
ORDER BY f.republicaciones_mes DESC;""",
    ),
    (
        "¿Cuántas contradicciones de severidad alta hay por región?",
        """SELECT u.region, COUNT(*) AS contradicciones
FROM fact_contradiccion c
JOIN dim_aviso a ON a.id_aviso = c.id_aviso
JOIN dim_ubicacion u ON u.id_ubicacion = a.id_ubicacion
WHERE c.nivel_severidad = 'ALTA'
GROUP BY u.region
ORDER BY contradicciones DESC;""",
    ),
    (
        "¿Cuántos pares candidatos entre fuentes distintas aparecen por mes?",
        """SELECT d.anio_mes, COUNT(*) AS pares
FROM fact_par_candidato p
JOIN dim_fecha d ON d.id_fecha = p.id_fecha_alta_reciente
WHERE p.es_cruce_interfuente
GROUP BY d.anio_mes
ORDER BY d.anio_mes;""",
    ),
]

# Funciones y formas de DuckDB que leen archivos o el entorno: no se permiten aunque la base sea de solo lectura.
_PROHIBIDO = re.compile(
    r"\b(read_\w+|glob|\w+_scan|sniff_csv|query|query_table|getenv|install|load)\s*\("
    r"|\b(from|join)\s+'"
    r"|\bpragma\b|\battach\b|\bcopy\b|\binstall\b|\bload\b",
    re.IGNORECASE,
)


class SQLNoPermitido(ValueError):
    """La consulta no es una única sentencia SELECT de solo lectura."""


@dataclass
class Intento:
    sql: Optional[str]
    error: Optional[str]
    proveedor: str
    modelo: str
    desde_cache: bool


@dataclass
class Resultado:
    pregunta: str
    sql: Optional[str] = None
    columnas: List[str] = field(default_factory=list)
    filas: List[tuple] = field(default_factory=list)
    truncado: bool = False
    respondible: bool = True
    error: Optional[str] = None
    intentos: List[Intento] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None and self.respondible

    def dataframe(self):
        import pandas as pd
        return pd.DataFrame(self.filas, columns=self.columnas)


def extraer_sql(texto: str) -> Optional[str]:
    """Saca el SQL de la respuesta del LLM. Devuelve None si el modelo dijo NO_RESPONDIBLE."""
    texto = (texto or "").strip()
    if NO_RESPONDIBLE in texto:
        return None
    bloque = re.search(r"```(?:sql|duckdb)?\s*(.*?)```", texto, re.IGNORECASE | re.DOTALL)
    sql = bloque.group(1) if bloque else texto
    return sql.strip().rstrip(";").strip()


def validar_sql(con: duckdb.DuckDBPyConnection, sql: str) -> str:
    """Acepta una única sentencia SELECT que no lea archivos. Devuelve el SQL normalizado."""
    if not sql:
        raise SQLNoPermitido("La respuesta no contiene SQL.")
    sin_comentarios = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.DOTALL)
    if _PROHIBIDO.search(sin_comentarios):
        raise SQLNoPermitido("La consulta usa funciones o comandos no permitidos (lectura de archivos, PRAGMA, ATTACH, etc.).")
    try:
        sentencias = con.extract_statements(sql)
    except duckdb.Error as e:
        raise SQLNoPermitido(f"SQL inválido: {e}") from e
    if len(sentencias) != 1:
        raise SQLNoPermitido(f"Se esperaba una sola sentencia y llegaron {len(sentencias)}.")
    if sentencias[0].type != duckdb.StatementType.SELECT:
        raise SQLNoPermitido(f"Solo se permiten consultas SELECT (llegó {sentencias[0].type.name}).")
    return sql


def ejecutar(con: duckdb.DuckDBPyConnection, sql: str, max_filas: int = 200,
             timeout_s: float = 60.0) -> Tuple[List[str], List[tuple], bool]:
    """Ejecuta con tope de filas y de tiempo. Devuelve (columnas, filas, truncado)."""
    temporizador = threading.Timer(timeout_s, con.interrupt)
    temporizador.start()
    try:
        cursor = con.execute(sql)
        columnas = [d[0] for d in cursor.description]
        filas = cursor.fetchmany(max_filas + 1)
    finally:
        temporizador.cancel()
    return columnas, filas[:max_filas], len(filas) > max_filas


def conectar_estrella(db_path: Optional[Path] = None) -> duckdb.DuckDBPyConnection:
    """Conexión de solo lectura a la estrella, con los mismos límites de memoria que el pipeline."""
    db_path = Path(db_path or ruta_estrella())
    if not db_path.exists():
        raise FileNotFoundError(f"No existe {db_path}. Generarla con: python main.py --layer estrella")
    temporal = get_project_root() / "artifacts" / "duckdb_tmp" / f"e4_{os.getpid()}"
    temporal.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path), read_only=True, config={
        "memory_limit": os.environ.get("ODD_MEMORY_LIMIT", "1GB"),
        "threads": int(os.environ.get("ODD_THREADS", "2")),
        "temp_directory": temporal.as_posix(),
    })


class TextToSQL:
    def __init__(self, cliente: Optional[ClienteLLM] = None, con: Optional[duckdb.DuckDBPyConnection] = None,
                 max_intentos: int = 3, max_filas: int = 200):
        self.con = con if con is not None else conectar_estrella()
        self.cliente = cliente if cliente is not None else ClienteLLM()
        self.max_intentos = max_intentos
        self.max_filas = max_filas
        self.esquema = describir_esquema(self.con)

    def construir_mensaje(self, pregunta: str, previos: List[Intento]) -> str:
        ejemplos = "\n\n".join(f"Pregunta: {p}\n```sql\n{s}\n```" for p, s in EJEMPLOS)
        mensaje = f"ESQUEMA\n{self.esquema}\n\nEJEMPLOS\n{ejemplos}\n\nPregunta: {pregunta}"
        for intento in previos:
            mensaje += (f"\n\nTu consulta anterior:\n```sql\n{intento.sql or ''}\n```\n"
                        f"falló con este error:\n{intento.error}\nDevolvé la consulta corregida.")
        return mensaje

    def preguntar(self, pregunta: str) -> Resultado:
        resultado = Resultado(pregunta=pregunta)
        for _ in range(self.max_intentos):
            respuesta = self.cliente.generar(SISTEMA, self.construir_mensaje(pregunta, resultado.intentos))
            sql = extraer_sql(respuesta.texto)
            if sql is None:
                resultado.respondible = False
                resultado.intentos.append(Intento(None, None, respuesta.proveedor, respuesta.modelo, respuesta.desde_cache))
                return resultado
            try:
                sql = validar_sql(self.con, sql)
                columnas, filas, truncado = ejecutar(self.con, sql, self.max_filas)
            except (SQLNoPermitido, duckdb.Error) as e:
                resultado.intentos.append(Intento(sql, str(e), respuesta.proveedor, respuesta.modelo, respuesta.desde_cache))
                resultado.sql, resultado.error = sql, str(e)
                continue
            resultado.intentos.append(Intento(sql, None, respuesta.proveedor, respuesta.modelo, respuesta.desde_cache))
            resultado.sql, resultado.columnas, resultado.filas, resultado.truncado = sql, columnas, filas, truncado
            resultado.error = None
            return resultado
        return resultado


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Pregunta en español -> SQL sobre el esquema estrella.")
    parser.add_argument("pregunta")
    parser.add_argument("--sin-cache", action="store_true", help="No reutilizar respuestas guardadas del LLM.")
    args = parser.parse_args(argv)

    try:
        motor = TextToSQL(cliente=ClienteLLM(usar_cache=not args.sin_cache))
        r = motor.preguntar(args.pregunta)
    except (ProveedorNoDisponible, FileNotFoundError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    for i, intento in enumerate(r.intentos, 1):
        origen = " (caché)" if intento.desde_cache else ""
        print(f"Intento {i}: {intento.proveedor} / {intento.modelo}{origen}")
        if intento.error:
            print(f"  error: {intento.error}")
    if not r.respondible:
        print("El modelo indicó que la pregunta no se puede responder con estos datos.")
        return 0
    print(f"\nSQL:\n{r.sql}\n")
    if r.error:
        print(f"[ERROR] No se obtuvo una consulta válida: {r.error}", file=sys.stderr)
        return 1
    print(r.dataframe().to_string(index=False))
    if r.truncado:
        print(f"... (se muestran las primeras {motor.max_filas} filas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
