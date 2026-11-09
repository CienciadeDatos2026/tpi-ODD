"""Regresiones de integridad detectadas al ejecutar E1 con los archivos reales."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

import duckdb
import pandas as pd

from src.io.aux_reader import ingest_optional_csv
from src.io.crm_reader import ingest_crm
from src.utils.hashing import compute_file_sha256, record_hash_sql

ROOT = Path(__file__).resolve().parents[1]


class IngestionIntegrityTests(unittest.TestCase):
    def test_row_hash_covers_nonkey_values_and_preserves_null_distinction(self):
        con = duckdb.connect()
        con.execute('CREATE TABLE source(id VARCHAR, value VARCHAR)')
        con.executemany('INSERT INTO source VALUES (?,?)', [('same', 'a'), ('same', 'b'), ('same', None), ('same', '')])
        result = con.execute(f'SELECT {record_hash_sql(["id", "value"])} AS digest FROM source').fetchall()
        self.assertEqual(len(con.description), 1)
        self.assertEqual(len({row[0] for row in result}), 4)
        con.close()

    def test_csv_has_one_complete_record_hash_and_no_source_changes(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'artifacts') as directory:
            root = Path(directory).resolve()
            self.assertTrue(root.is_relative_to((ROOT/'artifacts').resolve()))
            source = root/'source.csv'
            source.write_text('id,text\n1,one\n1,two\n', encoding='utf-8')
            digest = compute_file_sha256(source)
            output = root/'out.parquet'
            ingest_optional_csv(source, output, 'test', 'batch')
            con = duckdb.connect()
            rows = con.read_parquet(str(output))
            self.assertEqual(len(rows.columns), 7)
            self.assertEqual(rows.columns.count('_record_hash'), 1)
            self.assertEqual(con.execute(f"SELECT count(DISTINCT _record_hash) FROM read_parquet('{output.as_posix()}')").fetchone()[0], 2)
            self.assertEqual(compute_file_sha256(source), digest)
            con.close()

    def test_sqlite_keeps_native_types_nulls_and_source_bytes(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'artifacts') as directory:
            root = Path(directory).resolve()
            self.assertTrue(root.is_relative_to((ROOT/'artifacts').resolve()))
            source = root/'crm.sqlite'
            with sqlite3.connect(source) as connection:
                connection.execute('CREATE TABLE inmobiliarias(id_inmobiliaria TEXT, amount INTEGER, text TEXT)')
                connection.executemany('INSERT INTO inmobiliarias VALUES (?,?,?)', [('001', 0, ''), ('002', None, None)])
            connection.close()
            digest = compute_file_sha256(source)
            result = ingest_crm(source, root, 'batch')
            con = duckdb.connect()
            rows = con.execute(f"SELECT id_inmobiliaria, amount, text FROM read_parquet('{(root/'bronze_crm_inmobiliarias.parquet').as_posix()}') ORDER BY 1").fetchall()
            self.assertEqual(rows, [('001', 0, ''), ('002', None, None)])
            self.assertEqual(result['tables_ingested'][0]['row_count'], 2)
            self.assertEqual(compute_file_sha256(source), digest)
            con.close()

    def test_no_fictitious_rates_when_api_and_cache_are_unavailable(self):
        from src.silver.normalizers.currency import ensure_exchange_rate_bronze
        with tempfile.TemporaryDirectory(dir=ROOT/'artifacts') as directory:
            root = Path(directory).resolve()
            self.assertTrue(root.is_relative_to((ROOT/'artifacts').resolve()))
            with patch('src.silver.normalizers.currency.get_bronze_dir', return_value=root), patch('src.silver.normalizers.currency.get_raw_dir', return_value=root), patch('urllib.request.urlopen', side_effect=urllib.error.URLError('offline')):
                with self.assertRaisesRegex(RuntimeError, 'tasas ficticias'):
                    ensure_exchange_rate_bronze()
            self.assertFalse((root/'bronze_tipo_cambio.parquet').exists())


if __name__ == '__main__':
    unittest.main()
