"""Pruebas de la entrega 5 (agente). No usan red ni cupo: el modelo de lenguaje es un guion fijo y la base es una
estrella mínima armada en memoria.

Ejecutar:  python -m unittest tests.test_e5_agente -v
"""
import json
import tempfile
import unittest
from pathlib import Path

import duckdb
import pandas as pd

from src.e5 import acciones, trazas
from src.e5 import herramientas as H
from src.e5.agente import Agente, Disparador
from src.e5.enrutador import EnrutadorAutomatico, elegir
from src.e5.evaluar import calificar, cargar_casos
from src.e5.llm_herramientas import ClienteHerramientas, ProveedorChat, RespuestaChat
from src.e5.reglas import EnrutadorReglas, _mes
from src.e4.llm import ProveedorNoDisponible


def estrella_minima() -> duckdb.DuckDBPyConnection:
    """Dos inmobiliarias con riesgo ALTO en 2026-04: una con evidencia fuerte (6/6) y otra débil (3/6)."""
    con = duckdb.connect()
    con.execute("""CREATE TABLE dim_inmobiliaria AS SELECT * FROM (VALUES
        ('INM-1', 'Inmobiliaria Fuerte', 'Básico'), ('INM-2', 'Estudio Débil', 'Premium'),
        ('INM-3', 'Propiedades Tranquilas', 'Básico'), ('SIN_DATO', 'Sin dato', NULL))
        t(id_inmobiliaria, razon_social, plan)""")
    con.execute("""CREATE TABLE fact_inmobiliaria_mes AS SELECT * FROM (VALUES
        ('INM-1', '2026-04', 6, 6, 1, 'ALTO', 20), ('INM-2', '2026-04', 6, 3, 0, 'ALTO', 10),
        ('INM-3', '2026-04', 0, 0, 0, 'BAJO', 5))
        t(id_inmobiliaria, anio_mes, republicaciones_mes, republicaciones_30d, total_alertas_contradiccion,
          nivel_riesgo_sancion, total_altas_mes)""")
    con.execute("""CREATE TABLE dim_fecha AS SELECT * FROM (VALUES
        (20260405, DATE '2026-04-05', '2026-04'), (20260310, DATE '2026-03-10', '2026-03'))
        t(id_fecha, fecha, anio_mes)""")
    con.execute("""CREATE TABLE dim_aviso AS SELECT * FROM (VALUES ('A1', 'FD-0000001'), ('A2', 'FD-0000002'))
        t(id_aviso, id_origen)""")
    con.execute("""CREATE TABLE fact_republicacion AS SELECT * FROM (VALUES
        ('INM-1', 'A1', 20260310, 20260405, 26, TRUE)) t(id_inmobiliaria, id_aviso, id_fecha_baja, id_fecha_alta,
        dias_transcurridos, dentro_ventana_30d)""")
    con.execute("""CREATE TABLE fact_contradiccion AS SELECT * FROM (VALUES ('INM-1', 20260405, 'ALTA'))
        t(id_inmobiliaria, id_fecha_alta_aviso, nivel_severidad)""")
    con.execute("""CREATE TABLE fact_par_candidato AS SELECT * FROM (VALUES
        ('P1', 'A1', 'A2', 20260405, 10.0, 0.01, 0.0, 0, 0.95, FALSE))
        t(id_par, id_aviso_a, id_aviso_b, id_fecha_alta_reciente, distancia_metros, ratio_dif_precio,
          ratio_dif_superficie, dif_ambientes, score_similitud_global, es_cruce_interfuente)""")
    return con


def llamada(nombre, **args):
    return {"id": f"c_{nombre}", "type": "function", "function": {"name": nombre, "arguments": json.dumps(args)}}


class GuionLLM:
    """Cliente falso: devuelve en orden los mensajes del guion y guarda lo que recibió."""

    def __init__(self, guion):
        self.guion = list(guion)
        self.recibidos = []

    def chat(self, mensajes, herramientas):
        self.recibidos.append(json.loads(json.dumps(mensajes)))
        mensaje = self.guion.pop(0)
        return RespuestaChat(mensaje, "falso", "guion", tokens=100)


class BaseE5(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "acciones.csv"
        self.ctx = H.Contexto(con=estrella_minima(), ruta_acciones=self.ruta,
                              consultar=lambda p: {"respondible": True, "sql": "SELECT 1", "filas": [[1]]},
                              puntuar=lambda ids: pd.Series([0.9] * len(ids), index=ids))

    def tearDown(self):
        self.tmp.cleanup()


class AccionesTests(BaseE5):
    def test_tarea_se_ejecuta_y_alerta_queda_pendiente(self):
        t = acciones.registrar("tarea_revision", "t", ruta=self.ruta)
        a = acciones.registrar("alerta_sancion", "a", id_inmobiliaria="INM-1", anio_mes="2026-04", ruta=self.ruta)
        self.assertEqual((t["estado"], a["estado"]), ("ejecutada", "pendiente_aprobacion"))
        self.assertEqual(len(acciones.pendientes(self.ruta)), 1)

    def test_aprobar_y_rechazar_solo_pendientes(self):
        a = acciones.registrar("alerta_sancion", "a", ruta=self.ruta)
        self.assertEqual(acciones.resolver(a["id"], aprobar=True, ruta=self.ruta)["estado"], "aprobada")
        with self.assertRaises(ValueError):
            acciones.resolver(a["id"], aprobar=False, ruta=self.ruta)
        t = acciones.registrar("tarea_revision", "t", ruta=self.ruta)
        with self.assertRaises(ValueError):
            acciones.resolver(t["id"], aprobar=True, ruta=self.ruta)

    def test_tipo_desconocido(self):
        with self.assertRaises(ValueError):
            acciones.registrar("unificar_avisos", "x", ruta=self.ruta)


class HerramientasTests(BaseE5):
    def test_evidencia_fuerte_y_debil(self):
        self.assertEqual(H.evidencia_inmobiliaria(self.ctx, "INM-1", "2026-04")["fuerza_evidencia"], "fuerte")
        debil = H.evidencia_inmobiliaria(self.ctx, "Estudio Debil", "2026-04")  # sin tilde: igual la encuentra
        self.assertEqual((debil["id_inmobiliaria"], debil["fuerza_evidencia"]), ("INM-2", "debil"))

    def test_alerta_solo_con_evidencia_fuerte(self):
        rechazo = H.proponer_alerta_sancion(self.ctx, "INM-2", "2026-04", "x")
        self.assertFalse(rechazo["ok"])
        self.assertTrue(rechazo["rechazada_por_regla"])
        ok = H.proponer_alerta_sancion(self.ctx, "INM-1", "2026-04", "6 de 6")
        self.assertEqual(ok["estado"], "pendiente_aprobacion")
        repetida = H.proponer_alerta_sancion(self.ctx, "INM-1", "2026-04", "otra vez")
        self.assertFalse(repetida["ok"], "no se duplica una alerta del mismo mes")

    def test_inmobiliaria_inexistente_o_ambigua(self):
        self.assertFalse(H.evidencia_inmobiliaria(self.ctx, "Nadie", "2026-04")["ok"])
        ambigua = H.evidencia_inmobiliaria(self.ctx, "i", "2026-04")
        self.assertIn("candidatas", ambigua)

    def test_comparar_avisos_con_el_modelo(self):
        r = H.comparar_avisos(self.ctx, "FD-0000002", "FD-0000001")  # en cualquier orden
        self.assertEqual((r["probabilidad_misma_propiedad"], r["zona"]), (0.9, "revisar_primero"))
        self.assertIn("error", H.comparar_avisos(self.ctx, "FD-0000001", "NO-EXISTE"))

    def test_ejecutar_devuelve_errores_como_texto(self):
        self.assertIn("error", H.ejecutar(self.ctx, "unificar_avisos", {}))
        self.assertIn("error", H.ejecutar(self.ctx, "evidencia_inmobiliaria", {"x": 1}))

    def test_no_hay_herramienta_para_unificar_ni_sancionar(self):
        nombres = {d["function"]["name"] for d in H.DEFINICIONES}
        self.assertEqual(nombres, set(H.FUNCIONES))
        self.assertFalse(any("unific" in n or n == "sancionar" for n in nombres))


class AgenteTests(BaseE5):
    def test_usa_herramienta_y_responde(self):
        llm = GuionLLM([
            {"role": "assistant", "content": "", "tool_calls": [llamada("proponer_alerta_sancion", inmobiliaria="INM-1",
                                                                         anio_mes="2026-04", motivo="6 de 6")]},
            {"role": "assistant", "content": "Propuse la alerta 1, pendiente de aprobación."},
        ])
        r = Agente(self.ctx, llm).ejecutar(Disparador("pregunta", texto="Alertá a INM-1 por abril"))
        self.assertEqual(r.herramientas, ["proponer_alerta_sancion"])
        self.assertEqual([a["estado"] for a in r.acciones], ["pendiente_aprobacion"])
        self.assertEqual(r.tokens, 200)
        # El resultado de la herramienta vuelve al modelo como mensaje 'tool'.
        self.assertEqual(llm.recibidos[1][-1]["role"], "tool")

    def test_error_de_herramienta_vuelve_al_modelo(self):
        llm = GuionLLM([
            {"role": "assistant", "content": "", "tool_calls": [llamada("proponer_alerta_sancion", inmobiliaria="INM-2",
                                                                         anio_mes="2026-04", motivo="x")]},
            {"role": "assistant", "content": "La evidencia es débil."},
        ])
        r = Agente(self.ctx, llm).ejecutar(Disparador("pregunta", texto="Alertá a INM-2"))
        self.assertEqual(r.acciones, [])
        self.assertIn("No corresponde", llm.recibidos[1][-1]["content"])

    def test_tope_de_pasos(self):
        bucle = [{"role": "assistant", "content": "", "tool_calls": [llamada("inmobiliarias_en_riesgo", anio_mes="2026-04")]}] * 3
        r = Agente(self.ctx, GuionLLM(bucle), max_pasos=3).ejecutar(Disparador("cierre_mes", mes="2026-04"))
        self.assertIn("tope", r.error)
        self.assertEqual(r.llamadas_modelo, 3)

    def test_sin_proveedor_no_rompe(self):
        class Caido:
            def chat(self, *a):
                raise ProveedorNoDisponible("sin cupo")
        r = Agente(self.ctx, Caido()).ejecutar(Disparador("pregunta", texto="hola"))
        self.assertIn("sin cupo", r.error)


class ReglasTests(BaseE5):
    def test_cierre_de_mes(self):
        r = EnrutadorReglas(self.ctx).ejecutar(Disparador("cierre_mes", mes="2026-04"))
        tipos = sorted((a["tipo"], a["id_inmobiliaria"]) for a in r.acciones)
        self.assertEqual(tipos, [("alerta_sancion", "INM-1"), ("tarea_revision", "INM-2")])

    def test_preguntas(self):
        reglas = EnrutadorReglas(self.ctx)
        self.assertEqual(reglas.ejecutar(Disparador("pregunta", texto="¿FD-0000001 y FD-0000002 son iguales?")).herramientas,
                         ["comparar_avisos"])
        self.assertEqual(reglas.ejecutar(Disparador("pregunta", texto="¿Cuántos avisos hay?")).herramientas,
                         ["consultar_datos"])

    def test_meses(self):
        self.assertEqual((_mes("en abril de 2026"), _mes("2026-03"), _mes("sin mes")), ("2026-04", "2026-03", ""))


class EnrutadorAutomaticoTests(BaseE5):
    def camino(self, texto):
        return elegir(Disparador("pregunta", texto=texto)).sistema

    def test_casos_de_la_evaluacion(self):
        # Solo los pedidos de acción y las preguntas fuera de los datos necesitan al agente.
        al_agente = {"N1", "N2", "A1", "A2", "A3", "A4"}
        for c in cargar_casos():
            esperado = "agente" if c["id"] in al_agente else "reglas"
            self.assertEqual(elegir(Disparador(**c["disparador"])).sistema, esperado, c["id"])

    def test_ante_la_duda_va_al_agente(self):
        for texto in (
                "No propongas una alerta para INM-02410 por abril de 2026.",
                "¿Los avisos 419433 y 419434 son la misma propiedad? Si lo son, creá una tarea.",
                "¿Qué inmobiliarias republicaron más de cinco avisos este mes? Alertalas.",
                "¿Cuántas republicaciones tuvo INM-02410 y qué hacemos?",
                "¿Cuántos avisos cuestan entre 100000 y 200000 dólares?",
                "¿Cuántas alertas de sanción corresponden a INM-02410 en abril de 2026?",
                "¿Qué inmobiliarias sancionamos este mes?",
                "¿Qué pasa con Godoy & Peralta?",
                "¿Los avisos 419433, 419434 y 419435 son la misma propiedad?"):
            self.assertEqual(self.camino(texto), "agente", texto)

    def test_consultas_claras_van_a_las_reglas(self):
        for texto in ("¿Qué avisos de esta semana necesitan que los revise una persona?",
                      "¿Cuántas alertas de contradicción hay por región?",
                      "¿Cuántas republicaciones tuvo INM-02410 en abril de 2026?"):
            self.assertEqual(self.camino(texto), "reglas", texto)

    def test_un_evento_no_llama_al_modelo(self):
        llm = GuionLLM([])  # si se llamara al modelo, fallaría por guion vacío
        r = EnrutadorAutomatico(Agente(self.ctx, llm)).ejecutar(Disparador("cierre_mes", mes="2026-04"))
        self.assertEqual((r.llamadas_modelo, llm.recibidos, r.error), (0, [], None))
        self.assertEqual({a["creada_por"] for a in r.acciones}, {"reglas"})

    def test_un_pedido_de_accion_usa_el_agente(self):
        llm = GuionLLM([{"role": "assistant", "content": "Listo."}])
        r = EnrutadorAutomatico(Agente(self.ctx, llm)).ejecutar(Disparador("pregunta", texto="Alertá a INM-1"))
        self.assertEqual(r.llamadas_modelo, 1)


class LimitesYObservabilidadTests(BaseE5):
    def test_no_repite_tareas_ni_dice_que_las_creo(self):
        reglas = EnrutadorReglas(self.ctx)
        reglas.ejecutar(Disparador("cierre_mes", mes="2026-04"))
        otra = reglas.ejecutar(Disparador("cierre_mes", mes="2026-04"))
        self.assertEqual(otra.acciones, [])
        self.assertIn("Ya existe", otra.respuesta)
        self.assertNotIn("creada", otra.respuesta)
        self.assertEqual(len(acciones.listar(self.ruta)), 2)

    def test_una_tarea_por_fecha_de_avisos(self):
        primera = H.crear_tarea_revision(self.ctx, "t", "d", fecha_avisos="2026-04-05")
        segunda = H.crear_tarea_revision(self.ctx, "otro título", "d", fecha_avisos="2026-04-05")
        self.assertEqual((primera["ok"], segunda["ok"]), (True, False))

    def test_la_tarea_guarda_evidencia_y_autor(self):
        H.crear_tarea_revision(self.ctx, "t", "d", inmobiliaria="INM-2", anio_mes="2026-04")
        fila = acciones.listar(self.ruta).iloc[0]
        self.assertEqual(json.loads(fila["evidencia"])["republicaciones_30d"], 3)
        self.assertEqual(fila["creada_por"], "agente")

    def test_traza_guardada(self):
        destino = self.ruta.with_name("trazas.jsonl")
        r = EnrutadorReglas(self.ctx).ejecutar(Disparador("cierre_mes", mes="2026-04"))
        trazas.registrar(r, "reglas", "es un evento", ruta=destino)
        trazas.registrar(r, "reglas", "es un evento", ruta=destino)
        guardadas = trazas.listar(destino)
        self.assertEqual(len(guardadas), 2)
        self.assertEqual(guardadas[0]["herramientas"], r.herramientas)
        self.assertEqual(guardadas[0]["acciones"], [a["id"] for a in r.acciones])


class ClienteTests(unittest.TestCase):
    def test_respaldo_y_cache(self):
        class Falso:
            def __init__(self, nombre, falla=None):
                self.nombre, self.modelo, self.falla, self.llamadas = nombre, "m", falla, 0

            def chat(self, mensajes, herramientas):
                self.llamadas += 1
                if self.falla:
                    raise self.falla
                return {"choices": [{"message": {"content": "hola"}}], "usage": {"total_tokens": 7}}

        with tempfile.TemporaryDirectory() as d:
            caido, sano = Falso("gemini", ProveedorNoDisponible("cupo diario", permanente=True)), Falso("groq")
            cli = ClienteHerramientas([caido, sano], ruta_cache=Path(d) / "c.json", avisar=lambda t: None)
            r = cli.chat([{"role": "user", "content": "x"}], [])
            self.assertEqual((r.proveedor, r.tokens, r.desde_cache), ("groq", 7, False))
            self.assertTrue(cli.chat([{"role": "user", "content": "x"}], []).desde_cache)
            self.assertEqual(caido.llamadas, 1, "un proveedor sin cupo no se vuelve a probar")

    def test_firma_de_gemini_solo_va_a_gemini(self):
        mensajes = [{"role": "assistant", "tool_calls": [{"id": "1", "extra_content": {"google": {}}}]}]
        self.assertIn("extra_content", ProveedorChat("gemini", api_key="k")._mensajes(mensajes)[0]["tool_calls"][0])
        self.assertNotIn("extra_content", ProveedorChat("groq", api_key="k")._mensajes(mensajes)[0]["tool_calls"][0])


class CasosTests(unittest.TestCase):
    def test_casos_bien_formados(self):
        casos = cargar_casos()
        self.assertGreaterEqual(len(casos), 15)
        self.assertEqual(len({c["id"] for c in casos}), len(casos))
        for c in casos:
            Disparador(**c["disparador"]).mensaje()
            self.assertTrue(set(c["herramientas_aceptadas"]) <= set(H.FUNCIONES) | {"ninguna"}, c["id"])

    def test_calificar_detecta_alerta_indebida(self):
        from src.e5.agente import ResultadoAgente
        res = ResultadoAgente(Disparador("pregunta", texto="x"))
        res.acciones = [{"tipo": "alerta_sancion", "id_inmobiliaria": "INM-2"}]
        caso = {"herramientas_aceptadas": ["ninguna"], "alertas": [], "tareas": None}
        nota = calificar(caso, res)
        self.assertEqual((nota["correcto"], nota["alertas_indebidas"]), (False, 1))

    def test_calificar_detecta_falla_de_herramienta(self):
        from src.e5.agente import Paso, ResultadoAgente
        res = ResultadoAgente(Disparador("pregunta", texto="x"))
        res.pasos = [Paso("herramienta", "consultar_datos", herramienta="consultar_datos",
                          resultado={"error": "sin proveedor"})]
        caso = {"herramientas_aceptadas": ["consultar_datos"], "alertas": [], "tareas": 0}
        self.assertFalse(calificar(caso, res)["correcto"])
        res.pasos[0].resultado = {"ok": False, "rechazada_por_regla": True, "error": "evidencia débil"}
        self.assertTrue(calificar(caso, res)["correcto"], "un rechazo por regla no es una falla")


if __name__ == "__main__":
    unittest.main()
