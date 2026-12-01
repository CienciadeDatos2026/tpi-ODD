"""Enrutador por reglas: la alternativa sin agente, para comparar.

Responde la pregunta de la diapositiva "¿alcanza con un workflow tradicional?". Usa las mismas herramientas y
el mismo criterio de evidencia, pero el camino lo decide código fijo:
- Eventos: siempre el mismo flujo (cierre de mes: riesgo -> evidencia -> alerta o tarea, y aparte la tarea
  agrupada de calidad de datos; avisos nuevos: ingresar el lote -> tarea si quedaron avisos retenidos).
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
        """Aplica la matriz de criterios: C3/C4 alerta, C2 tarea, C0/C1 nada (C1 va en la tarea agrupada)."""
        ev = self._usar(res, "evidencia_inmobiliaria", inmobiliaria=inmobiliaria, anio_mes=mes)
        c = ev.get("criterio") or {}
        nombre = ev.get("razon_social", inmobiliaria)
        if not c:
            return f"{nombre}: {ev.get('error', 'sin datos del mes')}"
        etiqueta = f"{c['codigo']} · {c['nombre']} ({c['motivo']})"
        if c["nivel"] >= 3:
            r = self._usar(res, "proponer_alerta_sancion", inmobiliaria=ev["id_inmobiliaria"], anio_mes=mes,
                           motivo=f"{c['codigo']}: {c['motivo']}")
            hecho = "alerta propuesta (pendiente de aprobación)." if r.get("ok") else r.get("error", "sin alerta.")
            return f"{nombre}: {etiqueta}, {hecho}"
        if c["nivel"] == 2:
            r = self._usar(res, "crear_tarea_revision", titulo=f"Revisar republicaciones de {nombre}",
                           detalle=f"{c['codigo']}: {c['motivo']}", inmobiliaria=ev["id_inmobiliaria"], anio_mes=mes)
            hecho = "tarea de revisión creada." if r.get("ok") else r.get("error", "sin tarea.")
            return f"{nombre}: {etiqueta}, {hecho}"
        return f"{nombre}: {etiqueta}, no corresponde una alerta."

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
            seguimiento = (riesgo.get("seguimiento_C1") or {}).get("cantidad", 0)
            if seguimiento:
                r = self._usar(res, "crear_tarea_revision", titulo=f"Seguimiento C1 de {disparador.mes}",
                               detalle=f"{seguimiento} inmobiliarias con republicaciones reiteradas",
                               seguimiento_mes=disparador.mes)
                lineas.append(f"Seguimiento C1: {seguimiento} inmobiliarias, "
                              + ("tarea agrupada creada." if r.get("ok") else r.get("error", "sin tarea.")))
            calidad = riesgo.get("calidad_de_datos") or {}
            if calidad.get("cantidad"):   # línea aparte (contradicciones): nunca una alerta
                r = self._usar(res, "crear_tarea_correccion", anio_mes=disparador.mes)
                lineas.append(f"Calidad de datos: {calidad['D2']} inmobiliarias en D2 y {calidad['D1']} en D1, "
                              + ("tarea de corrección agrupada creada." if r.get("ok")
                                 else r.get("error", "sin tarea.")))
            res.respuesta = "\n".join(lineas) or f"Sin inmobiliarias en riesgo en {disparador.mes}."
        elif disparador.tipo == "avisos_csv":
            self.ctx.csv = disparador.texto   # va por el contexto para no copiar el archivo entero en la traza
            lote = self._usar(res, "ingresar_csv")
            if lote.get("error"):
                res.respuesta = "No se cargó ningún aviso."
                res.error = lote["error"]
            else:
                n = lote["avisos_del_lote"]
                lineas = [f"Carga {lote['fecha']}: {n} {'aviso' if n == 1 else 'avisos'}. "
                          f"Retenidos por posible duplicado: {lote['retenidos']}. "
                          f"Publicados con un par en revisión: {lote['publicados_con_revision']}. "
                          f"Publicados: {lote['publicados']}."]
                if lote.get("ya_ingresado"):
                    lineas.append("Ese CSV ya se había cargado: se muestra cómo quedó.")
                elif lote["retenidos"]:
                    r = self._usar(res, "crear_tarea_revision", titulo=f"Revisar duplicados de la carga {lote['fecha']}",
                                   detalle=f"{lote['retenidos']} avisos retenidos esperan la decisión de una persona",
                                   fecha_avisos=lote["fecha"])
                    lineas.append("Tarea de revisión creada: los retenidos esperan en Revisar duplicados."
                                  if r.get("ok") else r.get("error", ""))
                res.respuesta = "\n".join(lineas)
        elif disparador.tipo == "avisos_nuevos":
            lote = self._usar(res, "ingresar_avisos_nuevos", fecha=disparador.fecha)
            if lote.get("error"):
                res.respuesta = lote["error"]
            elif not lote.get("avisos_del_lote"):
                res.respuesta = f"No hay avisos publicados el {disparador.fecha}."
            else:
                lineas = [f"Lote del {disparador.fecha}: {lote['avisos_del_lote']} avisos. "
                          f"Retenidos por posible duplicado: {lote['retenidos']}. "
                          f"Publicados con un par en revisión: {lote['publicados_con_revision']}. "
                          f"Publicados: {lote['publicados']}."]
                if lote.get("ya_ingresado"):
                    lineas.append("El lote ya se había ingresado: se muestra cómo quedó.")
                if lote["retenidos"]:
                    r = self._usar(res, "crear_tarea_revision", titulo=f"Revisar duplicados del lote {disparador.fecha}",
                                   detalle=f"{lote['retenidos']} avisos retenidos esperan la decisión de una persona",
                                   fecha_avisos=disparador.fecha)
                    lineas.append("Tarea de revisión creada: los retenidos esperan en Revisar duplicados."
                                  if r.get("ok") else r.get("error", ""))
                res.respuesta = "\n".join(lineas)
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
