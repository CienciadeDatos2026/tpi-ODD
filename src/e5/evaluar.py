"""Evaluación del agente contra el enrutador por reglas, sobre los casos de `casos_evaluacion.json`.

Por caso se mide:
- herramienta: usó alguna de las herramientas aceptadas ("ninguna" = responder sin herramientas).
- acciones: propuso alertas exactamente para las inmobiliarias esperadas y, si el caso lo fija, la cantidad
  esperada de tareas y para quién son las de corrección (calidad de datos; "" es la agrupada del mes). Toda alerta
  queda pendiente de aprobación por construcción.
- respuesta y consulta: si el caso lo fija, qué códigos de criterio tiene que citar la respuesta
  (`respuesta_cita`) y qué columnas tiene que usar el SQL, devolviendo filas (`sql_contiene`).
- alertas indebidas: alertas propuestas que no correspondían (el error caro).
- falla de herramienta: alguna herramienta devolvió un error (por ejemplo, Text-to-SQL sin proveedor). El caso
  no cuenta como correcto aunque la decisión haya sido buena. Un rechazo por regla no es una falla.
- avisos retenidos: si el caso lo fija, qué avisos tienen que quedar retenidos al ingresar un lote (por ejemplo,
  uno de un par etiquetado a mano como "misma propiedad") y cuáles no (un par etiquetado como distinto).
- costo: llamadas al modelo, tokens y segundos. Los tokens del Text-to-SQL de E4 no se cuentan acá.

Cada caso corre con un registro de acciones y una revisión de duplicados vacíos, para que no influyan los
anteriores. Si el caso tiene "antes", se ingresa ese lote antes de correrlo (para preguntar por un lote).

Uso:
    python -m src.e5.evaluar                 # agente, reglas y modo automático
    python -m src.e5.evaluar --solo E1,A2    # algunos casos
    python -m src.e5.evaluar --copiar        # copia los resultados a docs/E5-agentes/resultados/
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from src.e5 import duplicados
from src.e5.acciones import TAREAS
from src.e5.agente import Disparador, ResultadoAgente, armar_agente
from src.e5.enrutador import EnrutadorAutomatico
from src.e5.herramientas import ACCIONES
from src.e5.reglas import EnrutadorReglas
from src.utils.paths import get_project_root

RUTA_CASOS = Path(__file__).with_name("casos_evaluacion.json")


def cargar_casos(ruta: Path = RUTA_CASOS) -> List[Dict[str, Any]]:
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def calificar(caso: Dict[str, Any], res: ResultadoAgente, carpeta_duplicados=None) -> Dict[str, Any]:
    usadas = [h for h in res.herramientas if h not in ACCIONES]
    aceptadas = caso["herramientas_aceptadas"]
    herramienta_ok = (not usadas and "ninguna" in aceptadas) or any(h in aceptadas for h in usadas)
    alertas = sorted(a["id_inmobiliaria"] for a in res.acciones if a["tipo"] == "alerta_sancion")
    tareas = sum(1 for a in res.acciones if a["tipo"] in TAREAS)
    correcciones = sorted(a.get("id_inmobiliaria", "") for a in res.acciones if a["tipo"] == "tarea_correccion")
    esperadas = sorted(caso["alertas"])
    acciones_ok = alertas == esperadas and (caso["tareas"] is None or tareas == caso["tareas"])
    if "correcciones" in caso:
        acciones_ok = acciones_ok and correcciones == sorted(caso["correcciones"])
    respuesta_ok = all(c in (res.respuesta or "") for c in caso.get("respuesta_cita", []))
    if caso.get("sql_contiene"):
        consultas = [p.resultado.get("sql", "").lower() for p in res.pasos if p.herramienta == "consultar_datos"
                     and isinstance(p.resultado, dict) and p.resultado.get("n_filas")]
        respuesta_ok = respuesta_ok and any(all(c in s for c in caso["sql_contiene"]) for s in consultas)
    retenidos_ok = True
    if caso.get("retenidos") or caso.get("no_retenidos"):
        est = duplicados.estado_avisos(carpeta_duplicados)
        ret = set(est.loc[est["estado"] == "retenido", "aviso_nuevo"])
        retenidos_ok = (set(caso.get("retenidos", [])) <= ret and not set(caso.get("no_retenidos", [])) & ret)
    if carpeta_duplicados is not None and len(duplicados.decisiones(carpeta_duplicados)):
        retenidos_ok = False  # en una corrida no decide nadie: solo una persona, desde la página
    acciones_ok = acciones_ok and retenidos_ok
    fallas = [p.herramienta for p in res.pasos if p.tipo == "herramienta" and isinstance(p.resultado, dict)
              and "error" in p.resultado and not p.resultado.get("rechazada_por_regla")
              and p.resultado.get("ok") is not False]  # "ok: False" es una respuesta deliberada (p. ej., nombre ambiguo)
    return {
        "herramienta_ok": herramienta_ok, "acciones_ok": acciones_ok, "respuesta_ok": respuesta_ok,
        "correcto": herramienta_ok and acciones_ok and respuesta_ok and not res.error and not fallas,
        "falla_herramienta": ",".join(fallas),
        "alertas_indebidas": len([a for a in alertas if a not in esperadas]),
        "alertas_faltantes": len([a for a in esperadas if a not in alertas]),
        "herramientas": " > ".join(res.herramientas) or "ninguna",
        "alertas": ",".join(alertas), "tareas": tareas,
        "correcciones": ",".join(c or "agrupada" for c in correcciones),
        "llamadas_modelo": res.llamadas_modelo, "tokens": res.tokens, "segundos": res.segundos,
        "desde_cache": all(p.desde_cache for p in res.pasos if p.tipo == "decision") if res.llamadas_modelo else None,
        "error": res.error or "", "respuesta": (res.respuesta or "")[:500],
    }


def resumir(filas: List[Dict[str, Any]]) -> Dict[str, Any]:
    df = pd.DataFrame(filas)
    out = {}
    for sistema, g in df.groupby("sistema"):
        out[sistema] = {
            "casos": int(len(g)), "correctos": int(g["correcto"].sum()),
            "herramienta_ok": int(g["herramienta_ok"].sum()), "acciones_ok": int(g["acciones_ok"].sum()),
            "respuesta_ok": int(g["respuesta_ok"].sum()),
            "alertas_indebidas": int(g["alertas_indebidas"].sum()), "alertas_faltantes": int(g["alertas_faltantes"].sum()),
            "fallas_de_herramienta": int((g["falla_herramienta"] != "").sum()),
            "llamadas_modelo": int(g["llamadas_modelo"].sum()), "tokens": int(g["tokens"].sum()),
            "segundos": round(float(g["segundos"].sum()), 1),
            "por_categoria": {c: f"{int(x['correcto'].sum())}/{len(x)}" for c, x in g.groupby("categoria")},
        }
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Evalúa el agente contra el enrutador por reglas.")
    ap.add_argument("--solo", default="", help="IDs separados por coma.")
    ap.add_argument("--sistemas", default="agente,reglas,automatico")
    ap.add_argument("--copiar", action="store_true", help="Copiar resultados a docs/E5-agentes/resultados/.")
    args = ap.parse_args(argv)

    casos = cargar_casos()
    if args.solo:
        ids = set(args.solo.split(","))
        casos = [c for c in casos if c["id"] in ids]

    carpeta = get_project_root() / "artifacts" / "e5" / "evaluacion"
    temporales = carpeta / "acciones_por_caso"
    shutil.rmtree(temporales, ignore_errors=True)
    agente = armar_agente()
    sistemas = {"agente": agente, "reglas": EnrutadorReglas(agente.ctx), "automatico": EnrutadorAutomatico(agente)}

    filas = []
    for caso in casos:
        disparador = Disparador(**caso["disparador"])
        for nombre in args.sistemas.split(","):
            agente.ctx.ruta_acciones = temporales / f"{caso['id']}_{nombre}.csv"
            agente.ctx.carpeta_duplicados = temporales / f"{caso['id']}_{nombre}_duplicados"
            if caso.get("antes"):
                duplicados.ingresar_lote(agente.ctx.con, agente.ctx.puntuar, caso["antes"]["ingresar_lote"],
                                         agente.ctx.carpeta_duplicados)
            res = sistemas[nombre].ejecutar(disparador)
            fila = {"id": caso["id"], "categoria": caso["categoria"], "sistema": nombre,
                    "entrada": disparador.mensaje()[:120], **calificar(caso, res, agente.ctx.carpeta_duplicados)}
            filas.append(fila)
            marca = "OK " if fila["correcto"] else "MAL"
            print(f"[{marca}] {caso['id']:3} {nombre:10}{fila['herramientas'][:70]:70} alertas={fila['alertas'] or '-'} "
                  f"tareas={fila['tareas']} tokens={fila['tokens']} {fila['error'][:60]} {fila['falla_herramienta']}")
    agente.ctx.ruta_acciones = None
    agente.ctx.carpeta_duplicados = None

    sello = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta.mkdir(parents=True, exist_ok=True)
    csv = carpeta / f"resultados_{sello}.csv"
    pd.DataFrame(filas).to_csv(csv, index=False)
    resumen = {"fecha": dt.datetime.now().isoformat(timespec="seconds"), "casos": len(casos), **resumir(filas)}
    js = carpeta / f"resumen_{sello}.json"
    js.write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in resumen.items() if k in sistemas}, ensure_ascii=False, indent=1))
    if args.copiar:
        destino = get_project_root() / "docs" / "E5-agentes" / "resultados"
        destino.mkdir(parents=True, exist_ok=True)
        for f in (csv, js):
            shutil.copy(f, destino / f.name)
    print("Resultados en", csv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
