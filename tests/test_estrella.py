"""Pruebas del esquema estrella sobre Gold (patrón Denormalizer, Konieczny cap. 8).

Arman un Gold mínimo a mano, con los esquemas del contrato, y verifican que la estrella
tenga claves únicas, integridad referencial y que responda la pregunta 1 de la gerencia
igual que la tabla Gold original.
Ejecutar:  python -m unittest tests.test_estrella -v
"""
from pathlib import Path
import tempfile
import unittest

import duckdb

from src.gold.contracts import (
    AVISOS_UNIFICADOS_SCHEMA,
    EVENTOS_REPUBLICACION_SCHEMA,
    FLAGS_CONTRADICCION_SCHEMA,
    PARES_CANDIDATOS_SCHEMA,
    RESUMEN_INMOBILIARIA_MES_SCHEMA,
)
from src.gold.star_schema import SIN_DATO, build_estrella

INMOBILIARIAS_SCHEMA = {
    "id_inmobiliaria": "VARCHAR", "razon_social": "VARCHAR", "cuit": "VARCHAR",
    "provincia": "VARCHAR", "zona": "VARCHAR", "plan": "VARCHAR",
    "tarifa_mensual_ars": "DOUBLE", "fecha_alta": "TIMESTAMP", "fecha_baja": "TIMESTAMP",
    "origen_sistema": "VARCHAR",
}

AVISOS = [
    dict(surrogate_aviso_id="A1", id_origen="1", fuente_origen="catalogo", id_inmobiliaria="INM-1",
         razon_social_inmobiliaria="Uno", plan_inmobiliaria="Premium", provincia_norm="Capital Federal",
         localidad_norm="Capital Federal", barrio_norm="Palermo", fecha_alta="2026-07-01", es_activo=True),
    dict(surrogate_aviso_id="A2", id_origen="F-1", fuente_origen="feed", id_inmobiliaria="INM-2",
         razon_social_inmobiliaria="Dos", plan_inmobiliaria="Básico", provincia_norm="Capital Federal",
         localidad_norm="Capital Federal", barrio_norm="Palermo", fecha_alta="2026-07-20",
         fecha_baja="2026-07-28", es_activo=False),
    # Inmobiliaria que no está en el padrón del CRM y ubicación sin barrio.
    dict(surrogate_aviso_id="A3", id_origen="N-1", fuente_origen="red_nea", id_inmobiliaria="NEA-9",
         razon_social_inmobiliaria="Red Chaco", plan_inmobiliaria="Regional_NEA", provincia_norm="Chaco",
         localidad_norm="Resistencia", barrio_norm=None, fecha_alta="2025-08-15", es_activo=True),
    # Aviso sin inmobiliaria: debe ir al miembro SIN_DATO.
    dict(surrogate_aviso_id="A4", id_origen="2", fuente_origen="catalogo", id_inmobiliaria=None,
         provincia_norm=None, localidad_norm=None, barrio_norm=None, fecha_alta="2026-06-30", es_activo=True),
]
PARES = [
    dict(id_par="P1", surrogate_aviso_a="A1", surrogate_aviso_b="A2", fuente_a="catalogo", fuente_b="feed",
         es_cruce_interfuente=True, score_similitud_global=0.9, peso_evidencia=1.0, n_campos_comparables=5,
         zona_decision="revision_humana"),
]
REPUB = [
    dict(id_republicacion="R1", id_inmobiliaria="INM-2", surrogate_aviso_id="A2", id_aviso_origen="F-1",
         fuente_origen="feed", fecha_baja_anterior="2026-07-10", fecha_alta_nuevo="2026-07-20",
         dias_transcurridos=10, dentro_ventana_30d=True),
]
CONTRA = [
    dict(id_contradiccion="C1", surrogate_aviso_id="A1", id_origen="1", fuente_origen="catalogo",
         id_inmobiliaria="INM-1", tipo_contradiccion="CONTRADICCION_AMBIENTES", campo_estructurado="ambientes",
         nivel_severidad="ALTA", requiere_revision_humana=True),
]
RESUMEN = [
    dict(id_inmobiliaria="INM-1", anio_mes="2026-07", razon_social="Uno", plan="Premium",
         republicaciones_mes=7, republico_mas_de_5_flag=True, nivel_riesgo_sancion="ALTO"),
    dict(id_inmobiliaria="INM-2", anio_mes="2026-07", razon_social="Dos", plan="Básico",
         republicaciones_mes=1, republico_mas_de_5_flag=False, nivel_riesgo_sancion="BAJO"),
    dict(id_inmobiliaria="INM-2", anio_mes="2026-06", razon_social="Dos", plan="Básico",
         republicaciones_mes=9, republico_mas_de_5_flag=True, nivel_riesgo_sancion="ALTO"),
]
INMOB = [
    dict(id_inmobiliaria="INM-1", razon_social="Uno", plan="Premium", fecha_alta="2024-01-01"),
    dict(id_inmobiliaria="INM-2", razon_social="Dos", plan="Básico", fecha_baja="2026-05-01"),
]


def _escribir(con, ruta: Path, esquema: dict, filas: list) -> None:
    """Crea un Parquet con el esquema del contrato; las columnas no indicadas quedan nulas."""
    columnas = ", ".join(f'"{c}" {t}' for c, t in esquema.items())
    con.execute(f"CREATE OR REPLACE TABLE t ({columnas})")
    marcas = ", ".join("?" for _ in esquema)
    con.executemany(f"INSERT INTO t VALUES ({marcas})", [[f.get(c) for c in esquema] for f in filas])
    con.execute(f"COPY t TO '{ruta.as_posix()}' (FORMAT PARQUET)")


class EsquemaEstrellaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.gold, cls.silver = root / "gold", root / "silver"
        cls.gold.mkdir()
        cls.silver.mkdir()
        con = duckdb.connect()
        _escribir(con, cls.gold / "avisos_unificados.parquet", AVISOS_UNIFICADOS_SCHEMA, AVISOS)
        _escribir(con, cls.gold / "pares_candidatos.parquet", PARES_CANDIDATOS_SCHEMA, PARES)
        _escribir(con, cls.gold / "eventos_republicacion.parquet", EVENTOS_REPUBLICACION_SCHEMA, REPUB)
        _escribir(con, cls.gold / "flags_contradiccion.parquet", FLAGS_CONTRADICCION_SCHEMA, CONTRA)
        _escribir(con, cls.gold / "resumen_inmobiliaria_mes.parquet", RESUMEN_INMOBILIARIA_MES_SCHEMA, RESUMEN)
        _escribir(con, cls.silver / "silver_inmobiliarias.parquet", INMOBILIARIAS_SCHEMA, INMOB)
        con.close()
        cls.reporte = build_estrella(cls.gold, cls.silver)
        cls.con = duckdb.connect(str(cls.gold / "gold_estrella.duckdb"), read_only=True)

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def q(self, sql):
        return self.con.execute(sql).fetchall()

    def test_integridad_y_claves(self):
        self.assertTrue(self.reporte["cumple_integridad"], self.reporte)

    def test_contrato_describe_todas_las_tablas_y_columnas(self):
        """El Text-to-SQL lee los significados del contrato: ninguna tabla ni columna puede quedar sin describir."""
        from src.e4.contrato import leer_contrato
        from src.e4.esquema import tablas_de_la_base
        contrato = leer_contrato()
        faltantes, sobrantes = [], []
        for tabla, columnas in tablas_de_la_base(self.con).items():
            info = contrato.tablas.get(tabla)
            if info is None or not info.descripcion:
                faltantes.append(tabla)
                continue
            nombres = [c for c, _ in columnas]
            faltantes += [f"{tabla}.{c}" for c in nombres if not info.columnas.get(c)]
            sobrantes += [f"{tabla}.{c}" for c in info.columnas if c not in nombres]
        self.assertEqual(faltantes, [], "agregar al contrato (docs/contrato_datos_gold.md, sección 5.3)")
        self.assertEqual(sobrantes, [], "columnas del contrato que ya no existen en la estrella")
        self.assertTrue((self.gold / "gold_estrella_report.json").exists())

    def test_filas_de_hechos_igual_a_gold(self):
        f = self.reporte["filas"]
        self.assertEqual((f["dim_aviso"], f["fact_par_candidato"], f["fact_republicacion"],
                          f["fact_contradiccion"], f["fact_inmobiliaria_mes"]), (4, 1, 1, 1, 3))

    def test_miembro_desconocido_y_fuera_de_padron(self):
        ids = {r[0]: r for r in self.q("SELECT id_inmobiliaria, en_padron_crm, plan FROM dim_inmobiliaria")}
        self.assertIn(SIN_DATO, ids)
        self.assertEqual(ids["NEA-9"][1:], (False, "Regional_NEA"))
        self.assertTrue(ids["INM-1"][1])
        self.assertEqual(self.q("SELECT id_inmobiliaria FROM dim_aviso WHERE id_aviso = 'A4'"), [(SIN_DATO,)])

    def test_ubicacion_y_region(self):
        regiones = dict(self.q("SELECT localidad, region FROM dim_ubicacion"))
        self.assertEqual(regiones["Resistencia"], "NEA")
        self.assertEqual(regiones["Capital Federal"], "AMBA")
        # A1 y A2 están en el mismo barrio: comparten la clave de ubicación.
        self.assertEqual(self.q("SELECT COUNT(DISTINCT id_ubicacion) FROM dim_aviso "
                                "WHERE id_aviso IN ('A1','A2')"), [(1,)])

    def test_calendario_y_fecha_del_par(self):
        self.assertEqual(self.q("SELECT anio_mes, nombre_dia FROM dim_fecha WHERE id_fecha = 20260731"),
                         [("2026-07", "viernes")])
        # La fecha del par es la del alta más reciente (A2: 2026-07-20).
        self.assertEqual(self.q("SELECT id_fecha_alta_reciente FROM fact_par_candidato"), [(20260720,)])

    def test_pregunta_1_igual_que_gold(self):
        estrella = self.q("""
            SELECT i.razon_social FROM fact_inmobiliaria_mes f
            JOIN dim_inmobiliaria i USING (id_inmobiliaria)
            JOIN dim_fecha d ON d.id_fecha = f.id_fecha_mes
            WHERE d.anio_mes = '2026-07' AND f.republicaciones_mes > 5""")
        self.assertEqual(estrella, [("Uno",)])

    def test_estrella_reconstruible(self):
        segunda = build_estrella(self.gold, self.silver, db_path=self.gold / "otra.duckdb")
        self.assertEqual(segunda["filas"], self.reporte["filas"])


if __name__ == "__main__":
    unittest.main()
