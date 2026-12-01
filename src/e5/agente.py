"""Agente del área de catálogo: ante una pregunta o un evento, decide qué herramienta usar y qué acción proponer.

El modelo de lenguaje solo decide el camino. Lo que se puede expresar como código lo hace el código: las
consultas, el modelo de E3, el criterio de evidencia y el registro de acciones (ver `herramientas.py`).

Límites:
- Herramientas de lectura más tres acciones simuladas; ninguna unifica avisos ni sanciona.
- Las contradicciones solo generan tareas de corrección: nunca una alerta de sanción.
- Al ingresar avisos nuevos, el código (no el modelo) retiene los posibles duplicados; si dos avisos son el mismo
  inmueble lo decide una persona en la página. El agente no tiene esa herramienta.
- Una alerta de sanción queda pendiente de aprobación humana, y el código la rechaza si la evidencia no alcanza.
- Tope de pasos por caso. Cada paso queda en la traza: qué eligió, con qué argumentos, qué devolvió y cuánto costó.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from src.e5 import criterios
from src.e5 import herramientas as H
from src.e5.llm_herramientas import ClienteHerramientas

MAX_PASOS = 8

# Verificación del texto final contra lo que de verdad se hizo: si la respuesta dice que creó o propuso una acción
# y no se registró ninguna, se le devuelve al modelo una vez para que la cree o corrija el texto.
_DICE_QUE_ACTUO = re.compile(
    r"\b(he creado|cre[eé] (una|la)|se cre[oó]|hemos creado|propuse|se propuso|he propuesto|hemos propuesto|"
    r"he registrado|registr[eé] (una|la)|se registr[oó]|acci[oó]n (id|n[uú]mero|#)|id de (la )?acci[oó]n)\b",
    re.IGNORECASE)
AVISO_NO_VERIFICADA = ("Atención: la respuesta menciona una acción que no quedó registrada. "
                       "Las acciones reales son solo las que figuran abajo.")

SISTEMA = f"""Sos el agente del área de catálogo de Properati. El área controla avisos duplicados, republicaciones
y contradicciones. Recibís un pedido de una persona o un evento (cierre de mes, llegada de avisos) y decidís qué
herramientas usar y en qué orden. Los datos llegan hasta el 31/07/2026: "este mes" es julio de 2026.

Herramientas:
- consultar_datos: preguntas de datos (conteos, listados, rankings). Pasale la pregunta completa.
- inmobiliarias_en_riesgo: inmobiliarias con riesgo ALTO de un mes, con su nivel, cuántas quedan en seguimiento C1 y
  cuántas en calidad de datos (D1 y D2).
- evidencia_inmobiliaria: pruebas de una inmobiliaria en un mes, por qué tiene ese riesgo y sus niveles C y D.
- comparar_avisos: si dos avisos son la misma propiedad (modelo de E3).
- ingresar_avisos_nuevos: ingresa el lote de avisos de una fecha; el código retiene los posibles duplicados.
- consultar_revision_duplicados: cómo quedó un lote, o por qué se retuvo un aviso y de qué inmobiliaria es.
- crear_tarea_revision: tarea interna para el equipo, sin consecuencias externas.
- crear_tarea_correccion: pedirle a una inmobiliaria que corrija avisos con contradicciones, o la tarea agrupada de
  calidad de datos de un mes.
- proponer_alerta_sancion: alerta de posible sanción; queda pendiente de aprobación humana.

Matriz de criterios del equipo (provisoria; no es la política de Properati). Los niveles los calculan las
herramientas: nunca los calcules ni los cambies vos. Tiene dos líneas que no se mezclan.
{criterios.resumen_para_el_agente()}

Reglas:
1. Usá solo las herramientas necesarias. Si la persona solo pregunta, informa o pide explicar, respondé sin crear
   acciones. Si dice que no hagas nada o que no propongas, no crees ninguna acción.
2. Si piden revisar, alertar o sancionar a una inmobiliaria, mirá primero su evidencia y actuá según su nivel C:
   C3 o C4, proponé la alerta; C2, creá una tarea de revisión para esa inmobiliaria y ese mes; C0 o C1, no
   propongas alerta y explicá por qué.
3. Las contradicciones nunca justifican una alerta: son alertas automáticas sin validar y suelen ser errores de
   carga. Si piden alertar o sancionar por contradicciones, explicalo y citá el nivel D.
4. Si piden una tarea de corrección o que una inmobiliaria corrija sus avisos, mirá su evidencia y, si está en D1
   o D2, usá crear_tarea_correccion con la inmobiliaria y el mes. En D0 no la crees y explicá por qué.
5. Cierre de mes: buscá las inmobiliarias en riesgo y aplicá la regla 2 a cada una en riesgo ALTO. Si hay
   inmobiliarias en seguimiento C1, creá UNA sola tarea con seguimiento_mes. Si hay inmobiliarias en D1 o D2, llamá
   UNA sola vez a crear_tarea_correccion con el mes y sin inmobiliaria. Si no hay nada, no hagas nada.
6. Evento de avisos nuevos, o si piden ingresar un lote: ingresalos con ingresar_avisos_nuevos; si quedaron avisos
   retenidos, creá UNA tarea con fecha_avisos. Si no, nada. Si solo preguntan cómo quedó un lote o por qué se retuvo
   un aviso, usá consultar_revision_duplicados y respondé sin crear acciones. No confirmes duplicados ni los marques:
   retener lo hace el código y confirmar lo hace una persona en "Revisar duplicados". Si te lo piden, explicalo. Sí
   podés informar la probabilidad del modelo y, si piden revisar dos avisos, crear una tarea de revisión con
   crear_tarea_revision.
7. Si un nombre coincide con varias inmobiliarias, no elijas una: mostrá las candidatas y pedí que precisen.
   Si piden una acción y falta el mes, pedilo. Si solo preguntan cómo está una inmobiliaria o por qué, y no dicen
   el mes, usá julio de 2026 y aclaralo.
8. Para pedidos sobre un grupo (por ejemplo, "las que tuvieron riesgo alto en 2026"), primero averiguá cuáles
   son y en qué mes, y después mirá la evidencia de cada una EN ESE MES, no en el mes actual.
9. Siempre que menciones una decisión, citá el código del criterio (C0 a C4, D0 a D2) y el motivo que devolvió la
   herramienta. Al explicar un riesgo o un seguimiento, decí si es por republicaciones o por contradicciones y citá
   los dos niveles (C y D). Si es por contradicciones, aclará que es calidad de datos y no sanción, y nombrá los
   tipos de contradicción más frecuentes. Nunca digas que una inmobiliaria infringió algo ni que fue sancionada:
   solo proponés; una persona aprueba y, si aprueba, se abre el plazo de descargo.
10. Para ver avisos concretos con contradicciones (cuáles son, qué dice el título), usá consultar_datos y pedí en la
    pregunta el código de origen del aviso (id_origen), el título y el fragmento de evidencia.
11. No hay herramienta para unificar avisos, confirmar duplicados ni sancionar: no lo prometas.
12. Si la información no está en los datos (teléfonos, políticas, documentos), decilo sin usar herramientas.
13. Respondé en castellano, breve, con los números que devolvieron las herramientas y los números de las
    acciones creadas. No inventes datos."""


@dataclass
class Disparador:
    tipo: str                 # 'pregunta', 'cierre_mes', 'avisos_nuevos' o 'avisos_csv' (este solo lo ven las reglas)
    texto: str = ""
    mes: str = ""
    fecha: str = ""

    def mensaje(self) -> str:
        if self.tipo == "pregunta":
            return self.texto
        if self.tipo == "cierre_mes":
            return (f"EVENTO PROGRAMADO: cerró el mes {self.mes}. Revisá qué inmobiliarias quedaron con riesgo de "
                    "sanción alto, en seguimiento o con problemas de calidad de datos, y decidí qué acciones "
                    "corresponden.")
        if self.tipo == "avisos_nuevos":
            return (f"EVENTO: llegó el lote de avisos nuevos del {self.fecha}. Ingresalo y decidí qué acción "
                    "corresponde.")
        raise ValueError(f"Disparador desconocido: {self.tipo}")

    def etiqueta(self) -> str:
        return {"pregunta": f"pregunta: {self.texto[:60]}", "cierre_mes": f"cierre de mes {self.mes}",
                "avisos_nuevos": f"avisos nuevos {self.fecha}", "avisos_csv": "avisos por CSV"}[self.tipo]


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
    advertencia: str = ""   # la respuesta dice algo que el registro de acciones no confirma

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

        corregido = False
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
                intento_accion = any(p.herramienta in H.ACCIONES for p in res.pasos if p.tipo == "herramienta")
                if self.ctx.acciones_creadas or intento_accion or not _DICE_QUE_ACTUO.search(res.respuesta):
                    break
                if corregido:  # ya se le pidió corregir una vez: se marca y se corta
                    res.advertencia = AVISO_NO_VERIFICADA
                    break
                corregido = True
                anotar(Paso("verificacion", "Verificación: la respuesta dice que hizo una acción que no se registró"))
                mensajes.append({"role": "user", "content": (
                    "VERIFICACIÓN AUTOMÁTICA: tu respuesta dice que creaste o propusiste una acción, pero no llamaste "
                    "a ninguna herramienta de acción y el registro está vacío. Si la acción corresponde, llamá ahora "
                    "a la herramienta. Si no corresponde, respondé de nuevo sin decir que la hiciste.")})
                continue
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
