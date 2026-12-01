"""Modo automático: una función, no un agente, decide si un pedido se resuelve con reglas fijas o con el agente.

Idea de la clase: "no usar un agente cuando una función alcanza". El pedido va a las reglas solo si una regla
determinista lo resuelve entero; ante cualquier duda va al agente, porque usarlo de más cuesta tokens y usar las
reglas de más puede dar una respuesta incompleta o hacer una acción que no se pidió.

| Qué llega | Camino |
|---|---|
| Evento (cierre de mes, ingreso de avisos nuevos) | Reglas: los pasos son siempre los mismos |
| Dos códigos de aviso y la pregunta de si son el mismo | Reglas: comparar_avisos (modelo de E3) |
| Pregunta de conteo o listado, sin pedir ninguna acción | Reglas: consultar_datos (la consulta SQL la escribe E4) |
| Todo lo demás (pedidos de acción, recomendaciones, texto ambiguo) | Agente |

Un pedido de acción escrito nunca va a las reglas: no entienden negaciones ni condiciones ("no propongas una alerta
para INM-... por abril" contiene las mismas palabras que el pedido contrario).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from src.e5.agente import Agente, Disparador, ResultadoAgente
from src.e5.reglas import _ACCION, _AVISO, _INMOBILIARIA, EnrutadorReglas, _mes, _sin_tildes

# Todas se aplican sobre el texto en minúsculas y sin tildes.
_PIDE_ACCION = re.compile(
    r"\b(alertar\w*|alerta(mos|l[aeo]s?)|revisa(r|mos|l[aeo]s?)?|crea(r|mos|me|l[aeo]s?)?|propone(r|mos|me)?|"
    r"proponga\w*|genera(r|mos|me)?|sanciona(r|n|mos|l[aeo]s?)?|unifica\w*|marca(r|mos|l[aeo]s?)|aproba\w*|"
    r"rechaza\w*|avisa(r|mos|me|le|les)|hace(r|mos)|correspond\w*|correg\w*|corrij\w*|correccion\w*|deber\w*|"
    r"convien\w*|recomend\w*|hay que|tareas?)\b|"
    r"\by (alerta|avisa)\b")
_COMPARAR = re.compile(r"\b(mism[ao]s?|duplicad\w*|iguales|compara\w*|repetid\w*)\b")
_CONSULTA = re.compile(
    r"^(cuant[oa]s?|(que|cuales)( son l[ao]s)? (inmobiliarias|avisos|republicaciones|contradicciones|pares|fuentes|"
    r"regiones|provincias|meses))\b")


@dataclass(frozen=True)
class Ruta:
    sistema: str  # 'reglas' o 'agente'
    motivo: str


def elegir(disparador: Disparador) -> Ruta:
    """Decide el camino. Es determinista: el mismo pedido va siempre por el mismo lado."""
    if disparador.tipo in ("cierre_mes", "avisos_nuevos", "avisos_csv"):
        return Ruta("reglas", "es un evento con pasos fijos")
    texto = _sin_tildes(disparador.texto.lower()).strip().lstrip("¿¡ ")
    if _PIDE_ACCION.search(texto):
        return Ruta("agente", "pide una acción o una recomendación: hay que interpretar el pedido")
    codigos = _AVISO.findall(disparador.texto)
    if len(codigos) == 2 and len(set(codigos)) == 2 and _COMPARAR.search(texto):
        return Ruta("reglas", "compara dos avisos: alcanza con el modelo de duplicados")
    # Las reglas leen dos números largos como avisos, y código + mes + "alerta"/"sanción" como pedido de acción:
    # en esos casos no se les manda una consulta.
    se_confunde = len(codigos) >= 2 or bool(
        _INMOBILIARIA.search(disparador.texto) and _mes(disparador.texto) and _ACCION.search(texto))
    if _CONSULTA.search(texto) and not se_confunde:
        return Ruta("reglas", "es una consulta de datos: alcanza con una consulta SQL")
    return Ruta("agente", "es un pedido libre que ninguna regla cubre entero")


class EnrutadorAutomatico:
    """Elige con `elegir` y delega en el agente o en las reglas. No cambia de camino si el elegido falla."""

    def __init__(self, agente: Agente):
        self.agente = agente
        self.reglas = EnrutadorReglas(agente.ctx)

    def ejecutar(self, disparador: Disparador, al_paso=None) -> ResultadoAgente:
        motor = self.agente if elegir(disparador).sistema == "agente" else self.reglas
        return motor.ejecutar(disparador, al_paso=al_paso)
