"""Registro de acciones simuladas del agente: se escriben en un archivo, no se ejecuta nada real.

Hay cuatro tipos:
- `tarea_correccion`: pedirle a una inmobiliaria que corrija avisos con contradicciones (línea de calidad de datos).
  Se maneja igual que una tarea de revisión.
- `tarea_revision`: una tarea para que el equipo revise avisos o una inmobiliaria. No tiene consecuencias
  fuera del área, así que se registra como `ejecutada` (la página la muestra como "Abierta") hasta que una persona
  la marca como `hecha`. Se puede reabrir.
- `alerta_sancion`: una alerta de posible sanción a una inmobiliaria. Tiene consecuencias, así que queda
  `pendiente_aprobacion` hasta que una persona la aprueba o la rechaza.
- `notificacion_descargo`: cuando una persona aprueba una alerta, se notifica a la inmobiliaria y se abre el plazo
  de descargo (derecho a descargo de la situación). No hay sanción directa. La crea la aprobación, no el agente.

Unificar avisos no es una acción disponible: es irreversible y E3 no alcanza la precisión pedida.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from src.utils.paths import get_project_root

TIPOS = {"tarea_revision": "ejecutada", "tarea_correccion": "ejecutada",
         "alerta_sancion": "pendiente_aprobacion", "notificacion_descargo": "ejecutada"}
TAREAS = ("tarea_revision", "tarea_correccion")   # las que una persona marca como hechas
COLUMNAS = ["id", "fecha", "tipo", "estado", "titulo", "detalle", "id_inmobiliaria", "anio_mes", "evidencia",
            "disparador", "creada_por", "resuelta_por", "fecha_resolucion", "comentario"]


def ruta_registro() -> Path:
    return Path(os.environ.get("ODD_E5_ACCIONES", get_project_root() / "artifacts" / "e5" / "acciones.csv"))


def listar(ruta: Optional[Path] = None) -> pd.DataFrame:
    ruta = Path(ruta or ruta_registro())
    if not ruta.exists():
        return pd.DataFrame(columns=COLUMNAS)
    return pd.read_csv(ruta, dtype=str, keep_default_na=False)


def _guardar(df: pd.DataFrame, ruta: Optional[Path] = None) -> None:
    ruta = Path(ruta or ruta_registro())
    ruta.parent.mkdir(parents=True, exist_ok=True)
    df[COLUMNAS].to_csv(ruta, index=False)


def _ahora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def registrar(tipo: str, titulo: str, detalle: str = "", id_inmobiliaria: str = "", anio_mes: str = "",
              evidencia: Any = None, disparador: str = "", creada_por: str = "agente",
              ruta: Optional[Path] = None) -> Dict[str, str]:
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de acción desconocido: {tipo}")
    df = listar(ruta)
    siguiente = (max(int(i) for i in df["id"]) + 1) if len(df) else 1
    fila = {c: "" for c in COLUMNAS}
    fila.update(id=str(siguiente), fecha=_ahora(), tipo=tipo, estado=TIPOS[tipo], titulo=titulo, detalle=detalle,
                id_inmobiliaria=id_inmobiliaria or "", anio_mes=anio_mes or "", disparador=disparador,
                creada_por=creada_por,
                evidencia=json.dumps(evidencia, ensure_ascii=False) if evidencia is not None else "")
    _guardar(pd.concat([df, pd.DataFrame([fila])], ignore_index=True), ruta)
    return fila


def resolver(id_accion: str, aprobar: bool, persona: str = "persona del área", comentario: str = "",
             ruta: Optional[Path] = None) -> Dict[str, str]:
    """Aprueba o rechaza una acción pendiente. Solo una persona lo hace: el agente no tiene esta herramienta."""
    df = listar(ruta)
    fila = df.index[df["id"] == str(id_accion)]
    if not len(fila):
        raise KeyError(f"No existe la acción {id_accion}")
    i = fila[0]
    if df.at[i, "estado"] != "pendiente_aprobacion":
        raise ValueError(f"La acción {id_accion} no está pendiente (estado: {df.at[i, 'estado']})")
    df.loc[i, ["estado", "resuelta_por", "fecha_resolucion", "comentario"]] = [
        "aprobada" if aprobar else "rechazada", persona, _ahora(), comentario]
    _guardar(df, ruta)
    resuelta = df.loc[i].to_dict()
    if aprobar and resuelta["tipo"] == "alerta_sancion":
        from src.e5.criterios import parametro
        plazo = parametro("plazo_descargo_dias")
        registrar("notificacion_descargo", f"Notificación y plazo de descargo · alerta #{resuelta['id']}",
                  f"Se notifica a la inmobiliaria la alerta #{resuelta['id']} y se abre un plazo de {plazo} días para "
                  "su descargo. No hay sanción directa.", id_inmobiliaria=resuelta["id_inmobiliaria"],
                  anio_mes=resuelta["anio_mes"], evidencia={"alerta": resuelta["id"], "plazo_dias": plazo},
                  disparador=f"aprobación de la alerta #{resuelta['id']}", creada_por=persona, ruta=ruta)
    return resuelta


def marcar_tarea(id_accion: str, hecha: bool, persona: str = "persona del área", comentario: str = "",
                 ruta: Optional[Path] = None) -> Dict[str, str]:
    """Marca una tarea como hecha o la reabre. Solo lo hace una persona: el agente no tiene esta herramienta."""
    df = listar(ruta)
    fila = df.index[df["id"] == str(id_accion)]
    if not len(fila):
        raise KeyError(f"No existe la acción {id_accion}")
    i = fila[0]
    if df.at[i, "tipo"] not in TAREAS:
        raise ValueError(f"La acción {id_accion} no es una tarea")
    esperado = "ejecutada" if hecha else "hecha"
    if df.at[i, "estado"] != esperado:
        raise ValueError(f"La tarea {id_accion} no se puede cambiar (estado: {df.at[i, 'estado']})")
    if hecha:
        df.loc[i, ["estado", "resuelta_por", "fecha_resolucion", "comentario"]] = ["hecha", persona, _ahora(),
                                                                                   comentario]
    else:  # reabrir: vuelve a quedar sin resolver; el comentario se conserva
        df.loc[i, ["estado", "resuelta_por", "fecha_resolucion"]] = ["ejecutada", "", ""]
    _guardar(df, ruta)
    return df.loc[i].to_dict()


def pendientes(ruta: Optional[Path] = None) -> pd.DataFrame:
    df = listar(ruta)
    return df[df["estado"] == "pendiente_aprobacion"]


def alerta_vigente(id_inmobiliaria: str, anio_mes: str, ruta: Optional[Path] = None) -> Optional[Dict[str, str]]:
    """Alerta ya propuesta (pendiente o aprobada) para esa inmobiliaria y mes: evita duplicarla."""
    df = listar(ruta)
    m = ((df["tipo"] == "alerta_sancion") & (df["id_inmobiliaria"] == id_inmobiliaria) & (df["anio_mes"] == anio_mes)
         & df["estado"].isin(["pendiente_aprobacion", "aprobada"]))
    return df[m].iloc[0].to_dict() if m.any() else None


def tarea_vigente(id_inmobiliaria: str, anio_mes: str, fecha_avisos: str = "",
                  ruta: Optional[Path] = None, seguimiento_mes: str = "") -> Optional[Dict[str, str]]:
    """Tarea ya creada para esa inmobiliaria y mes, para los avisos de esa fecha o de seguimiento de ese mes.
    Sin esos datos no se compara."""
    df = listar(ruta)
    tareas = df[df["tipo"] == "tarea_revision"]
    if seguimiento_mes:
        m = tareas["evidencia"].str.contains(f'"seguimiento_mes": "{seguimiento_mes}"', regex=False)
    elif fecha_avisos:
        m = tareas["evidencia"].str.contains(f'"fecha": "{fecha_avisos}"', regex=False)
    elif id_inmobiliaria and anio_mes:
        m = (tareas["id_inmobiliaria"] == id_inmobiliaria) & (tareas["anio_mes"] == anio_mes)
    else:
        return None
    return tareas[m].iloc[0].to_dict() if m.any() else None


def correccion_vigente(id_inmobiliaria: str, anio_mes: str, ruta: Optional[Path] = None) -> Optional[Dict[str, str]]:
    """Tarea de corrección ya creada para esa inmobiliaria y mes; sin inmobiliaria, la agrupada de ese mes."""
    df = listar(ruta)
    m = ((df["tipo"] == "tarea_correccion") & (df["id_inmobiliaria"] == (id_inmobiliaria or ""))
         & (df["anio_mes"] == anio_mes))
    return df[m].iloc[0].to_dict() if m.any() else None


def resumen(ruta: Optional[Path] = None) -> Dict[str, int]:
    df = listar(ruta)
    return {
        "pendientes": int((df["estado"] == "pendiente_aprobacion").sum()),
        "alertas_aprobadas": int(((df["tipo"] == "alerta_sancion") & (df["estado"] == "aprobada")).sum()),
        "alertas_rechazadas": int(((df["tipo"] == "alerta_sancion") & (df["estado"] == "rechazada")).sum()),
        "tareas": int(df["tipo"].isin(TAREAS).sum()),
        "tareas_abiertas": int((df["tipo"].isin(TAREAS) & (df["estado"] == "ejecutada")).sum()),
        "notificaciones": int((df["tipo"] == "notificacion_descargo").sum()),
    }


def limpiar(ruta: Optional[Path] = None) -> None:
    """Borra el registro (para empezar una demo o una evaluación de cero)."""
    ruta = Path(ruta or ruta_registro())
    if ruta.exists():
        ruta.unlink()


def como_lista(df: pd.DataFrame) -> List[Dict[str, str]]:
    return df.to_dict(orient="records")
