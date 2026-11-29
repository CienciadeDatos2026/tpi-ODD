"""Enrutador por reglas: la alternativa sin agente, para comparar.

Responde la pregunta de la diapositiva "¿alcanza con un workflow tradicional?". Usa las mismas herramientas y
el mismo criterio de evidencia, pero el camino lo decide código fijo:
- Eventos: siempre el mismo flujo (cierre de mes: riesgo -> evidencia -> alerta o tarea; avisos nuevos:
  revisar -> tarea si hay pares).
- Preguntas: dos códigos de aviso -> comparar_avisos; un código de inmobiliaria (INM-...) más un mes y una
  palabra como "alerta" o "sanción" -> evidencia y acción; cualquier otra cosa -> consultar_datos.
No usa modelo de lenguaje para decidir (sí, indirectamente, el de E4 dentro de consultar_datos).
"""
from __future__ import annotations

import re
import time
import unicodedata

from src.e5 import herramientas as H
from src.e5.agente import Disparador, Paso, ResultadoAgente

_AVISO = re.compile(r"\b(?:[A-Z]{2}-\d{7}|\d{5,7})\b")
_INMOBILIARIA = re.compile(r"\bINM-\d{4,5}\b", re.IGNORECASE)
_ACCION = re.compile(r"alert|sancion|sancionar", re.IGNORECASE)
_MESES = {"enero": "01", "febrero": "02", "marzo": "03", "abril": "04", "mayo": "05", "junio": "06",
          "julio": "07", "agosto": "08", "septiembre": "09", "octubre": "10", "noviembre": "11", "diciembre": "12"}


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _mes(texto: str) -> str:
    t = _sin_tildes(texto.lower())
    m = re.search(r"\b(20\d\d)-(\d\d)\b", t)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = re.search(r"\b(" + "|".join(_MESES) + r")\b(?:\s+de)?\s+(20\d\d)", t)
    return f"{m.group(2)}-{_MESES[m.group(1)]}" if m else ""


class EnrutadorReglas:
    def __init__(self, contexto: H.Contexto):
        self.ctx = contexto

    def _usar(self, res: ResultadoAgente, nombre: str, **argumentos):
        t0 = time.time()
        salida = H.ejecutar(self.ctx, nombre, argumentos)
        res.pasos.append(Paso("herramienta", nombre, herramienta=nombre, argumentos=argumentos, resultado=salida,
                              segundos=round(time.time() - t0, 1)))
        return salida

    def _decidir_inmobiliaria(self, res: ResultadoAgente, inmobiliaria: str, mes: str) -> str:
        ev = self._usar(res, "evidencia_inmobiliaria", inmobiliaria=inmobiliaria, anio_mes=mes)
        if ev.get("fuerza_evidencia") == "fuerte":
            r = self._usar(res, "proponer_alerta_sancion", inmobiliaria=ev["id_inmobiliaria"], anio_mes=mes,
                           motivo=f"{ev['republicaciones_30d']} de {ev['republicaciones_mes']} republicaciones "
                                  "dentro de 30 días")
            hecho = "alerta propuesta (pendiente de aprobación)." if r.get("ok") else r.get("error", "sin alerta.")
            return f"{ev['razon_social']}: evidencia fuerte, {hecho}"
        if ev.get("riesgo") == "ALTO":
            r = self._usar(res, "crear_tarea_revision", titulo=f"Revisar republicaciones de {ev['razon_social']}",
                           detalle=f"Riesgo ALTO con evidencia débil en {mes}", inmobiliaria=ev["id_inmobiliaria"],
                           anio_mes=mes)
            hecho = "tarea de revisión creada." if r.get("ok") else r.get("error", "sin tarea.")
            return f"{ev['razon_social']}: evidencia débil, {hecho}"
        return f"{ev.get('razon_social', inmobiliaria)}: no corresponde una alerta (riesgo {ev.get('riesgo')})."

    def ejecutar(self, disparador: Disparador, al_paso=None) -> ResultadoAgente:
        inicio = time.time()
        self.ctx.disparador = disparador.etiqueta() + " (reglas)"
        self.ctx.motor = "reglas"
        self.ctx.acciones_creadas = []
        res = ResultadoAgente(disparador)
        if disparador.tipo == "cierre_mes":
            riesgo = self._usar(res, "inmobiliarias_en_riesgo", anio_mes=disparador.mes)
            lineas = [self._decidir_inmobiliaria(res, i["id_inmobiliaria"], disparador.mes)
                      for i in riesgo.get("riesgo_alto", [])]
            res.respuesta = "\n".join(lineas) or f"Sin inmobiliarias con riesgo ALTO en {disparador.mes}."
        elif disparador.tipo == "avisos_nuevos":
            rev = self._usar(res, "revisar_avisos_nuevos", fecha=disparador.fecha)
            if rev.get("revisar_primero"):
                self._usar(res, "crear_tarea_revision", titulo=f"Posibles duplicados del {disparador.fecha}",
                           detalle=f"{rev['revisar_primero']} pares para revisar primero", fecha_avisos=disparador.fecha)
            res.respuesta = f"{rev.get('revisar_primero', 0)} pares para revisar primero."
        else:
            texto = disparador.texto
            avisos = _AVISO.findall(texto)
            inmobiliaria = _INMOBILIARIA.search(texto)
            mes = _mes(texto)
            if len(avisos) >= 2:
                r = self._usar(res, "comparar_avisos", aviso_a=avisos[0], aviso_b=avisos[1])
                res.respuesta = H.a_texto(r)
            elif inmobiliaria and mes and _ACCION.search(_sin_tildes(texto)):
                res.respuesta = self._decidir_inmobiliaria(res, inmobiliaria.group(0).upper(), mes)
            else:
                r = self._usar(res, "consultar_datos", pregunta=texto)
                res.respuesta = H.a_texto(r)
        res.acciones = list(self.ctx.acciones_creadas)
        res.segundos = round(time.time() - inicio, 1)
        return res
