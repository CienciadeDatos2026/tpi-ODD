"""Lee del contrato de datos (docs/contrato_datos_gold.md, sección 5) el contexto del Text-to-SQL.

El contrato es la única fuente de los significados: glosario del negocio (5.1), convenciones
para consultar (5.2) y diccionario de tablas y columnas de la estrella (5.3). Si el asistente
interpreta mal algo, se corrige el contrato, no el código.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from src.utils.paths import get_project_root

RUTA_CONTRATO = Path("docs") / "contrato_datos_gold.md"


@dataclass
class TablaContrato:
    descripcion: str = ""
    columnas: Dict[str, str] = field(default_factory=dict)


@dataclass
class Contrato:
    glosario: List[Tuple[str, str, str]] = field(default_factory=list)  # (término, definición, cómo se consulta)
    convenciones: List[str] = field(default_factory=list)
    tablas: Dict[str, TablaContrato] = field(default_factory=dict)


def _celdas(linea: str) -> List[str]:
    return [c.strip() for c in linea.strip().strip("|").split("|")]


def _es_fila_de_datos(linea: str) -> bool:
    if not linea.lstrip().startswith("|"):
        return False
    return not re.fullmatch(r"\|?[\s:|-]+\|?", linea.strip())  # descarta la línea separadora |---|


def _sin_backticks(texto: str) -> str:
    return texto.replace("`", "").strip()


def leer_contrato(ruta: Optional[Path] = None) -> Contrato:
    ruta = Path(ruta or get_project_root() / RUTA_CONTRATO)
    texto = ruta.read_text(encoding="utf-8")
    inicio = re.search(r"^## 5\.", texto, re.MULTILINE)
    if not inicio:
        raise ValueError(f"{ruta} no tiene la sección 5 (esquema estrella).")
    contrato = Contrato()
    seccion = ""
    tabla_actual: Optional[TablaContrato] = None
    encabezado_visto = False

    for linea in texto[inicio.start():].splitlines():
        if linea.startswith("## ") and not linea.startswith("## 5."):
            break  # terminó la sección 5
        if linea.startswith("### "):
            titulo = linea.lower()
            seccion = ("glosario" if "glosario" in titulo else
                       "convenciones" if "convenciones" in titulo else
                       "diccionario" if "diccionario" in titulo else "")
            tabla_actual, encabezado_visto = None, False
            continue
        if seccion == "glosario" and _es_fila_de_datos(linea):
            celdas = _celdas(linea)
            if not encabezado_visto:
                encabezado_visto = True  # primera fila = encabezado
                continue
            if len(celdas) >= 3:
                contrato.glosario.append((celdas[0], celdas[1], celdas[2]))
        elif seccion == "convenciones" and linea.startswith("- "):
            contrato.convenciones.append(linea[2:].strip())
        elif seccion == "diccionario":
            m = re.match(r"^#### `(\w+)`", linea)
            if m:
                tabla_actual = contrato.tablas.setdefault(m.group(1), TablaContrato())
                encabezado_visto = False
            elif tabla_actual is not None and _es_fila_de_datos(linea):
                celdas = _celdas(linea)
                if not encabezado_visto:
                    encabezado_visto = True
                    continue
                if len(celdas) >= 2:
                    tabla_actual.columnas[_sin_backticks(celdas[0])] = celdas[1]
            elif tabla_actual is not None and linea.strip() and not tabla_actual.descripcion:
                tabla_actual.descripcion = linea.strip()
    return contrato
