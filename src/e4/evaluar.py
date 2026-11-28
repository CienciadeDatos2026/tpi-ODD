"""Evaluación del Text-to-SQL por resultado (execution accuracy).

Cada pregunta de `preguntas_evaluacion.json` tiene un SQL de referencia. Una respuesta es
correcta si el resultado del SQL generado coincide con el de referencia, no si el texto
del SQL es igual. Así se aceptan consultas distintas que llegan a la misma respuesta.

- **Coincidencia flexible:** todas las columnas de la referencia aparecen en el resultado
  (puede haber columnas de más, en cualquier orden) con las mismas filas. Los números se
  redondean a 2 decimales. El orden de las filas solo importa si la pregunta lo pide
  (`"ordenado": true`, por ejemplo en los top N); las filas empatadas pueden venir en cualquier orden.
- **Coincidencia exacta:** además, la misma cantidad de columnas.
- **No respondibles:** correctas si el modelo responde NO_RESPONDIBLE.
- **Listados largos** (`"subconjunto": true`): el asistente muestra hasta 50 filas de miles;
  es correcta si todas las filas mostradas están en la referencia.
- **Referencias alternativas** (`sql_alternativas`): resultados equivalentes que también se
  aceptan, por ejemplo la fuente por código (`catalogo`) o por nombre (`Catálogo de avisos`).

Uso:
    python -m src.e4.evaluar                      # Gemini con respaldo Groq
    python -m src.e4.evaluar --proveedor groq     # un solo proveedor, para comparar modelos
    python -m src.e4.evaluar --solo S1,J2 --pausa 0
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import decimal
import itertools
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.e4.llm import ClienteLLM, ProveedorNoDisponible, proveedores_por_defecto
from src.e4.text_to_sql import TextToSQL, conectar_estrella, ejecutar
from src.utils.paths import get_project_root

RUTA_PREGUNTAS = Path(__file__).with_name("preguntas_evaluacion.json")


def cargar_preguntas(ruta: Path = RUTA_PREGUNTAS) -> List[Dict[str, Any]]:
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def _normalizar(v: Any) -> Any:
    if v is None or isinstance(v, (bool, str)):
        return v.strip() if isinstance(v, str) else v
    if isinstance(v, (int, float, decimal.Decimal)):
        return round(float(v), 2) + 0.0  # + 0.0 evita -0.0
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return str(v)


def _clave_orden(v: Any) -> Tuple[str, str]:
    return (type(v).__name__, repr(v))


def comparar_resultados(ref: Sequence[tuple], pred: Sequence[tuple], ordenado: bool = False) -> Tuple[bool, bool]:
    """Devuelve (coincidencia_flexible, coincidencia_exacta) entre filas de referencia y predichas."""
    ref = [tuple(_normalizar(v) for v in fila) for fila in ref]
    pred = [tuple(_normalizar(v) for v in fila) for fila in pred]
    if len(ref) != len(pred):
        return False, False
    n_ref = len(ref[0]) if ref else 0
    n_pred = len(pred[0]) if pred else 0
    if not ref:
        return True, True
    if n_pred < n_ref:
        return False, False

    col_ref = [sorted((f[j] for f in ref), key=_clave_orden) for j in range(n_ref)]
    col_pred = [sorted((f[k] for f in pred), key=_clave_orden) for k in range(n_pred)]
    # Candidatas: columnas predichas con los mismos valores (como multiconjunto) que cada columna de referencia.
    candidatas = [[k for k in range(n_pred) if col_pred[k] == col_ref[j]] for j in range(n_ref)]
    if any(not c for c in candidatas):
        return False, False

    filas_ref = ref if ordenado else sorted(ref, key=lambda f: [_clave_orden(v) for v in f])
    for mapeo in itertools.product(*candidatas):
        if len(set(mapeo)) != n_ref:
            continue
        proyectadas = [tuple(f[k] for k in mapeo) for f in pred]
        if ordenado:
            iguales = _mismo_orden_con_empates(proyectadas, filas_ref)
        else:
            proyectadas.sort(key=lambda f: [_clave_orden(v) for v in f])
            iguales = proyectadas == filas_ref
        if iguales:
            return True, n_pred == n_ref
    return False, False


def _mismo_orden_con_empates(pred: List[tuple], ref: List[tuple]) -> bool:
    """Compara rankings aceptando cualquier orden entre filas empatadas.

    Dos filas seguidas de la referencia están empatadas si tienen los mismos valores numéricos
    (por ejemplo, dos inmobiliarias con 11 republicaciones). Dentro de cada bloque de empatadas
    se comparan las filas sin importar el orden; entre bloques, el orden tiene que ser el mismo."""
    def numericos(fila: tuple) -> tuple:
        valores = tuple(v for v in fila if isinstance(v, float))
        return valores if valores else fila

    ordenar = lambda filas: sorted(filas, key=lambda f: [_clave_orden(v) for v in f])
    i = 0
    while i < len(ref):
        j = i
        while j < len(ref) and numericos(ref[j]) == numericos(ref[i]):
            j += 1
        if ordenar(pred[i:j]) != ordenar(ref[i:j]):
            return False
        i = j
    return True


def es_subconjunto(ref: Sequence[tuple], pred: Sequence[tuple]) -> bool:
    """Para listados largos (una columna clave en la referencia): alguna columna predicha tiene
    todos sus valores dentro de la referencia. Si la referencia es vacía, la predicción también."""
    if not ref:
        return not pred
    if not pred:
        return False
    claves = {_normalizar(f[0]) for f in ref}
    return any(all(_normalizar(f[k]) in claves for f in pred) for k in range(len(pred[0])))


def evaluar_pregunta(motor: TextToSQL, item: Dict[str, Any]) -> Dict[str, Any]:
    t0 = time.time()
    fila: Dict[str, Any] = {"id": item["id"], "categoria": item["categoria"], "pregunta": item["pregunta"]}
    try:
        r = motor.preguntar(item["pregunta"])
    except ProveedorNoDisponible as e:
        fila.update(correcta=False, exacta=False, error=f"sin proveedor: {e}", intentos=0)
        return fila

    ultimo = r.intentos[-1] if r.intentos else None
    fila.update(
        sql_generado=r.sql,
        intentos=len(r.intentos),
        proveedor=ultimo.proveedor if ultimo else None,
        modelo=ultimo.modelo if ultimo else None,
        desde_cache=all(i.desde_cache for i in r.intentos) if r.intentos else False,
        error=r.error,
        segundos=round(time.time() - t0, 1),
    )
    if item.get("sql") is None:
        fila["correcta"] = fila["exacta"] = not r.respondible
    elif not r.ok:
        fila["correcta"] = fila["exacta"] = False
    elif item.get("subconjunto"):
        # Listados largos: el asistente muestra pocas filas; cada una tiene que estar en la referencia.
        _, filas_ref, _ = ejecutar(motor.con, item["sql"], max_filas=1_000_000)
        fila["correcta"] = fila["exacta"] = es_subconjunto(filas_ref, r.filas)
    elif r.truncado:
        fila["correcta"] = fila["exacta"] = False
        fila["error"] = "resultado truncado: más filas que las esperadas"
    else:
        # Referencia principal y alternativas equivalentes (por ejemplo, la fuente por código o por nombre).
        fila["correcta"] = fila["exacta"] = False
        for sql_ref in [item["sql"], *item.get("sql_alternativas", [])]:
            _, filas_ref, _ = ejecutar(motor.con, sql_ref, max_filas=10_000)
            correcta, exacta = comparar_resultados(filas_ref, r.filas, item.get("ordenado", False))
            if correcta:
                fila["correcta"], fila["exacta"] = True, exacta
                break
    return fila


def resumir(filas: List[Dict[str, Any]]) -> Dict[str, Any]:
    def tasa(sub: List[Dict[str, Any]], campo: str) -> float:
        return round(sum(bool(f.get(campo)) for f in sub) / len(sub), 3) if sub else 0.0

    por_categoria = {}
    for cat in dict.fromkeys(f["categoria"] for f in filas):
        sub = [f for f in filas if f["categoria"] == cat]
        por_categoria[cat] = {"n": len(sub), "correctas": sum(bool(f["correcta"]) for f in sub)}
    con_intentos = [f for f in filas if f.get("intentos")]
    return {
        "n_preguntas": len(filas),
        "exactitud_flexible": tasa(filas, "correcta"),
        "exactitud_exacta": tasa(filas, "exacta"),
        "correctas_al_primer_intento": sum(1 for f in filas if f.get("correcta") and f.get("intentos") == 1),
        "intentos_promedio": round(sum(f["intentos"] for f in con_intentos) / len(con_intentos), 2) if con_intentos else None,
        "proveedores": dict(Counter(f"{f.get('proveedor')}/{f.get('modelo')}" for f in filas)),
        "por_categoria": por_categoria,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Evalúa el Text-to-SQL por resultado.")
    parser.add_argument("--proveedor", choices=["auto", "gemini", "groq", "xai"], default="auto",
                        help="auto = Gemini con respaldo; los demás usan un solo proveedor.")
    parser.add_argument("--pausa", type=float, default=6.0, help="Segundos entre preguntas (límite por minuto).")
    parser.add_argument("--sin-cache", action="store_true")
    parser.add_argument("--solo", help="IDs separados por coma, por ejemplo S1,J2.")
    args = parser.parse_args(argv)

    preguntas = cargar_preguntas()
    if args.solo:
        ids = {x.strip() for x in args.solo.split(",")}
        preguntas = [p for p in preguntas if p["id"] in ids]

    from src.e4.llm import ProveedorCompatibleOpenAI, ProveedorGemini, cargar_env
    if args.proveedor == "auto":
        proveedores = proveedores_por_defecto()
    else:
        cargar_env()
        proveedores = [ProveedorGemini() if args.proveedor == "gemini" else ProveedorCompatibleOpenAI(args.proveedor)]
    motor = TextToSQL(cliente=ClienteLLM(proveedores, usar_cache=not args.sin_cache), con=conectar_estrella())

    filas: List[Dict[str, Any]] = []
    for i, item in enumerate(preguntas):
        fila = evaluar_pregunta(motor, item)
        filas.append(fila)
        marca = "OK " if fila["correcta"] else "MAL"
        extra = " (caché)" if fila.get("desde_cache") else ""
        print(f"[{marca}] {fila['id']:<3} {fila.get('proveedor')}/{fila.get('modelo')}{extra} "
              f"intentos={fila.get('intentos')}  {fila['pregunta']}")
        if fila.get("error"):
            print(f"       error: {str(fila['error'])[:150]}")
        if args.pausa and i < len(preguntas) - 1 and not fila.get("desde_cache"):
            time.sleep(args.pausa)

    resumen = resumir(filas)
    resumen.update(fecha=dt.datetime.now().isoformat(timespec="seconds"), proveedor_solicitado=args.proveedor)

    carpeta = get_project_root() / "artifacts" / "e4_eval"
    carpeta.mkdir(parents=True, exist_ok=True)
    sello = f"{dt.datetime.now():%Y%m%d_%H%M%S}_{args.proveedor}"
    with open(carpeta / f"resultados_{sello}.csv", "w", newline="", encoding="utf-8") as f:
        campos = ["id", "categoria", "pregunta", "correcta", "exacta", "intentos", "proveedor", "modelo",
                  "desde_cache", "segundos", "error", "sql_generado"]
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)
    (carpeta / f"resumen_{sello}.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nExactitud (flexible): {resumen['exactitud_flexible']:.0%}  ·  exacta: {resumen['exactitud_exacta']:.0%}"
          f"  ·  al primer intento: {resumen['correctas_al_primer_intento']}/{resumen['n_preguntas']}")
    for cat, d in resumen["por_categoria"].items():
        print(f"  {cat:<15} {d['correctas']}/{d['n']}")
    print(f"Resultados en {carpeta / f'resultados_{sello}.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
