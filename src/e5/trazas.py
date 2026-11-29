"""Observabilidad: cada ejecución queda guardada, una línea JSON por corrida, junto al registro de acciones.

Se guarda quién decidió y por qué, qué herramientas se usaron, con qué argumentos, cuánto costó y si algo falló.
Los resultados completos de las herramientas no se copian: la evidencia de cada acción está en el registro de acciones.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.e5 import acciones
from src.e5.agente import Paso, ResultadoAgente


def ruta_trazas() -> Path:
    return acciones.ruta_registro().with_name("trazas.jsonl")


def _paso(p: Paso) -> Dict[str, Any]:
    if p.tipo == "verificacion":
        return {"tipo": p.tipo, "descripcion": p.descripcion}
    if p.tipo == "decision":
        return {"tipo": p.tipo, "descripcion": p.descripcion, "proveedor": p.proveedor, "modelo": p.modelo,
                "tokens": p.tokens, "desde_cache": p.desde_cache, "segundos": p.segundos}
    r = p.resultado if isinstance(p.resultado, dict) else {}
    return {"tipo": p.tipo, "herramienta": p.herramienta, "argumentos": p.argumentos, "segundos": p.segundos,
            "error": r.get("error", ""), "rechazada_por_regla": bool(r.get("rechazada_por_regla"))}


def registrar(res: ResultadoAgente, sistema: str, motivo: str, ruta: Optional[Path] = None) -> Dict[str, Any]:
    fila = {"fecha": dt.datetime.now().isoformat(timespec="seconds"), "disparador": res.disparador.etiqueta(),
            "sistema": sistema, "motivo": motivo, "herramientas": res.herramientas, "tokens": res.tokens,
            "llamadas_modelo": res.llamadas_modelo, "segundos": res.segundos,
            "acciones": [a["id"] for a in res.acciones], "error": res.error or "",
            "advertencia": res.advertencia,
            "pasos": [_paso(p) for p in res.pasos]}
    ruta = Path(ruta or ruta_trazas())
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("a", encoding="utf-8") as f:
        f.write(json.dumps(fila, ensure_ascii=False, default=str) + "\n")
    return fila


def listar(ruta: Optional[Path] = None) -> List[Dict[str, Any]]:
    ruta = Path(ruta or ruta_trazas())
    if not ruta.exists():
        return []
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea.strip()]
