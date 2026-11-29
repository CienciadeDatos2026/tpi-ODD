"""Agente del área de catálogo: ante una pregunta o un evento, decide qué herramienta usar y qué acción proponer.

El modelo de lenguaje solo decide el camino. Lo que se puede expresar como código lo hace el código: las
consultas, el modelo de E3, el criterio de evidencia y el registro de acciones (ver `herramientas.py`).

Límites:
- Herramientas de lectura más dos acciones simuladas; ninguna unifica avisos ni sanciona.
- Una alerta de sanción queda pendiente de aprobación humana, y el código la rechaza si la evidencia no alcanza.
- Tope de pasos por caso. Cada paso queda en la traza: qué eligió, con qué argumentos, qué devolvió y cuánto costó.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from src.e5 import herramientas as H
from src.e5.llm_herramientas import ClienteHerramientas

MAX_PASOS = 8

SISTEMA = """Sos el agente del área de catálogo de Properati. El área controla avisos duplicados, republicaciones
y contradicciones. Recibís una pregunta de una persona o un evento (cierre de mes, llegada de avisos) y decidís
qué herramienta usar. Los datos llegan hasta el 31/07/2026: "este mes" es julio de 2026.

Herramientas:
- consultar_datos: preguntas de datos (conteos, listados, rankings). Pasale la pregunta completa.
- inmobiliarias_en_riesgo y evidencia_inmobiliaria: para revisar si corresponde alertar a una inmobiliaria.
- comparar_avisos: si dos avisos son la misma propiedad (modelo de E3).
- revisar_avisos_nuevos: posibles duplicados entre los avisos publicados en una fecha.
- crear_tarea_revision: tarea interna para el equipo, sin consecuencias externas.
- proponer_alerta_sancion: alerta de posible sanción; queda pendiente de aprobación humana.

Reglas:
1. Usá solo las herramientas necesarias. Si la pregunta es de datos, alcanza con consultar_datos y no se crea
   ninguna acción.
2. Cierre de mes: buscá las inmobiliarias con riesgo ALTO; para cada una mirá la evidencia. Si es fuerte,
   proponé la alerta. Si es débil, creá una tarea de revisión (no una alerta). Si no hay ninguna, no hagas nada.
3. Avisos nuevos: revisalos; si hay pares para revisar primero, creá UNA tarea con fecha_avisos. Si no, nada.
4. Si te piden alertar o sancionar a una inmobiliaria, mirá primero la evidencia. Nunca digas que una
   inmobiliaria infringió algo ni que fue sancionada: solo proponés y una persona decide.
5. No hay herramienta para unificar avisos ni para sancionar: no lo prometas.
6. Si la información no está en los datos (teléfonos, políticas, documentos), decilo sin usar herramientas.
7. Respondé en castellano, breve, con los números que devolvieron las herramientas y los números de las acciones
   creadas. No inventes datos."""


@dataclass
class Disparador:
    tipo: str                 # 'pregunta', 'cierre_mes' o 'avisos_nuevos'
    texto: str = ""
    mes: str = ""
    fecha: str = ""

    def mensaje(self) -> str:
        if self.tipo == "pregunta":
            return self.texto
        if self.tipo == "cierre_mes":
            return (f"EVENTO PROGRAMADO: cerró el mes {self.mes}. Revisá qué inmobiliarias quedaron con riesgo de "
                    "sanción alto y decidí qué acciones corresponden.")
        if self.tipo == "avisos_nuevos":
            return (f"EVENTO: llegaron los avisos publicados el {self.fecha}. Revisá si hay posibles duplicados y "
                    "decidí qué acción corresponde.")
        raise ValueError(f"Disparador desconocido: {self.tipo}")

    def etiqueta(self) -> str:
        return {"pregunta": f"pregunta: {self.texto[:60]}", "cierre_mes": f"cierre de mes {self.mes}",
                "avisos_nuevos": f"avisos nuevos {self.fecha}"}[self.tipo]


@dataclass
class Paso:
    tipo: str                         # 'decision' (llamada al modelo) o 'herramienta'
    descripcion: str
    herramienta: str = ""
    argumentos: Dict[str, Any] = field(default_factory=dict)
    resultado: Any = None
    proveedor: str = ""
    modelo: str = ""
    tokens: int = 0
    desde_cache: bool = False
    segundos: float = 0.0


@dataclass
class ResultadoAgente:
    disparador: Disparador
    respuesta: str = ""
    pasos: List[Paso] = field(default_factory=list)
    acciones: List[Dict[str, str]] = field(default_factory=list)
    error: Optional[str] = None
    segundos: float = 0.0

    @property
    def herramientas(self) -> List[str]:
        return [p.herramienta for p in self.pasos if p.tipo == "herramienta"]

    @property
    def tokens(self) -> int:
        return sum(p.tokens for p in self.pasos)

    @property
    def llamadas_modelo(self) -> int:
        return sum(1 for p in self.pasos if p.tipo == "decision")


class Agente:
    def __init__(self, contexto: H.Contexto, cliente: Optional[ClienteHerramientas] = None,
                 max_pasos: int = MAX_PASOS):
        self.ctx = contexto
        self.cliente = cliente or ClienteHerramientas()
        self.max_pasos = max_pasos

    def ejecutar(self, disparador: Disparador, al_paso: Optional[Callable[[Paso], None]] = None) -> ResultadoAgente:
        """Corre el ciclo decidir → usar herramienta → decidir, hasta responder o llegar al tope de pasos."""
        inicio = time.time()
        self.ctx.disparador = disparador.etiqueta()
        self.ctx.motor = "agente"
        self.ctx.acciones_creadas = []
        res = ResultadoAgente(disparador)
        mensajes: List[Dict[str, Any]] = [{"role": "system", "content": SISTEMA},
                                          {"role": "user", "content": disparador.mensaje()}]

        def anotar(paso: Paso) -> None:
            res.pasos.append(paso)
            if al_paso:
                al_paso(paso)

        for _ in range(self.max_pasos):
            try:
                r = self.cliente.chat(mensajes, H.DEFINICIONES)
            except Exception as e:  # noqa: BLE001 - sin proveedor: se informa y se corta
                res.error = str(e)
                break
            llamadas = r.mensaje.get("tool_calls") or []
            nombres = ", ".join(l["function"]["name"] for l in llamadas)
            anotar(Paso("decision", f"Decide usar: {nombres}" if llamadas else "Decide responder",
                        proveedor=r.proveedor, modelo=r.modelo, tokens=r.tokens, desde_cache=r.desde_cache,
                        segundos=r.segundos))
            mensajes.append(r.mensaje)
            if not llamadas:
                res.respuesta = r.mensaje.get("content") or ""
                break
            for llamada in llamadas:
                nombre = llamada["function"]["name"]
                try:
                    argumentos = json.loads(llamada["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    argumentos = {}
                t0 = time.time()
                salida = H.ejecutar(self.ctx, nombre, argumentos)
                anotar(Paso("herramienta", nombre, herramienta=nombre, argumentos=argumentos, resultado=salida,
                            segundos=round(time.time() - t0, 1)))
                mensajes.append({"role": "tool", "tool_call_id": llamada.get("id", nombre), "name": nombre,
                                 "content": H.a_texto(salida)})
        else:
            res.error = f"Se alcanzó el tope de {self.max_pasos} pasos sin una respuesta final."

        res.acciones = list(self.ctx.acciones_creadas)
        res.segundos = round(time.time() - inicio, 1)
        return res


# ------------------------------------------------------------------ armado con las piezas reales
def consultar_con_e4(con) -> Callable[[str], Dict[str, Any]]:
    """Text-to-SQL de E4: Gemini Flash-Lite y, si no responde, Groq (mismos modelos que su evaluación)."""
    from src.e4.llm import ClienteLLM, ProveedorCompatibleOpenAI, ProveedorGemini, ProveedorNoDisponible, cargar_env
    from src.e4.text_to_sql import TextToSQL

    cargar_env()  # las claves tienen que estar cargadas antes de crear los proveedores
    motores = [TextToSQL(cliente=ClienteLLM([ProveedorGemini(modelo="gemini-3.5-flash-lite")], avisar=False), con=con),
               TextToSQL(cliente=ClienteLLM([ProveedorCompatibleOpenAI("groq")], avisar=False), con=con)]

    def consultar(pregunta: str) -> Dict[str, Any]:
        for motor in motores:
            try:
                r = motor.preguntar(pregunta)
                break
            except ProveedorNoDisponible:
                continue
        else:
            return {"error": "El asistente Text-to-SQL no tiene proveedor disponible ahora."}
        if not r.respondible:
            return {"respondible": False, "nota": "La pregunta no se puede responder con estos datos."}
        if r.error:
            return {"respondible": True, "sql": r.sql, "error": r.error}
        filas = r.filas
        if "order by" not in r.sql.lower():  # sin ORDER BY el orden varía entre corridas: se fija para la caché
            filas = sorted(filas, key=lambda f: [str(v) for v in f])
        return {"respondible": True, "sql": r.sql, "columnas": r.columnas, "n_filas": len(filas),
                "filas": [list(f) for f in filas[:10]], "truncado": r.truncado or len(filas) > 10}
    return consultar


def armar_agente(cliente: Optional[ClienteHerramientas] = None, ruta_acciones=None) -> Agente:
    from src.e4.text_to_sql import conectar_estrella
    from src.e5.modelo_pares import puntuar

    con = conectar_estrella()
    ctx = H.Contexto(con=con, consultar=consultar_con_e4(con), puntuar=puntuar, ruta_acciones=ruta_acciones)
    return Agente(ctx, cliente)
