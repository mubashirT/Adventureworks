from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import unittest
import streamlit as st
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from query_runner import ROOT, database_backend, open_sqlite, run_query


class SQLiteTests(unittest.TestCase):
    def setUp(self):
        editor = patch('sql_editor.render_sql_editor', side_effect=lambda value, **kw:
                       st.text_area('SQL query', key=kw['key']))
        editor.start()
        self.addCleanup(editor.stop)
        self.config = patch.dict(os.environ, {"DB_BACKEND": "sqlite"})
        self.config.start()
        self.addCleanup(self.config.stop)

    def test_snapshot_counts(self):
        manifest = json.loads((ROOT / "sqlite/manifest.json").read_text())
        with closing(open_sqlite()) as db:
            self.assertEqual(len(manifest['tables']), 69)
            for name, rows in manifest['tables'].items():
                self.assertEqual(db.execute(f'SELECT count(*) FROM {name}').fetchone()[0], rows)

    def test_cte_window_and_cross_schema_join(self):
        result = run_query('''WITH counts AS (
            SELECT p.name, sum(d.orderqty) AS qty FROM sales.salesorderdetail d
            JOIN production.product p USING (productid) GROUP BY p.productid, p.name)
            SELECT name, qty, DENSE_RANK() OVER (ORDER BY qty DESC) AS rank FROM counts
            ORDER BY qty DESC LIMIT 3''')
        self.assertEqual(len(result.data), 3)
        self.assertEqual(result.data.iloc[0]['rank'], 1)

    def test_immutable_and_single_statement(self):
        for query in ['DELETE FROM production.product', 'PRAGMA query_only=OFF', "ATTACH DATABASE ':memory:' AS scratch"]:
            with self.assertRaises(sqlite3.DatabaseError):
                run_query(query)
        with self.assertRaises(sqlite3.ProgrammingError):
            run_query('SELECT 1; SELECT 2;')
        self.assertEqual(run_query('SELECT count(*) AS n FROM production.product').data.iloc[0]['n'], 504)

    def test_cloud_without_postgres_credentials(self):
        with patch('query_runner.app_settings', return_value={}):
            self.assertEqual(database_backend(), 'sqlite')
            self.assertEqual(run_query('SELECT count(*) AS n FROM sales.salesorderheader').data.iloc[0]['n'], 31465)

    def test_app_run_and_error_recovery(self):
        page = AppTest.from_file(str(ROOT / 'app.py')).run()
        page.button(key='run_example-products').click().run()
        self.assertFalse(page.exception)
        self.assertEqual(len(page.dataframe[0].value), 10)
        page.text_area(key='sql_example-products').set_value('SELECT * FROM missing_table')
        page.button(key='run_example-products').click().run()
        self.assertTrue(page.error)
        page.text_area(key='sql_example-products').set_value('SELECT 42 AS answer')
        page.button(key='run_example-products').click().run()
        self.assertEqual(page.dataframe[0].value.iloc[0]['answer'], 42)

    def test_sqlite_notes_on_affected_exercises(self):
        page = AppTest.from_file(str(ROOT / 'app.py')).run()
        page.selectbox(key='question_basic-sql').set_value('basic-5').run()
        self.assertTrue(any('REGEXP' in item.value for item in page.info))
        page.selectbox(key='question_intermediate-sql').set_value('intermediate-6').run()
        self.assertFalse(any('DATEDIFF()' in item.value for item in page.info))
        page.selectbox(key='question_business').set_value('business-7').run()
        self.assertIn('strftime', page.text_area(key='sql_business-7').value)
        self.assertFalse(page.exception)
        with patch.dict(os.environ, {'DB_BACKEND': 'postgres'}):
            page.run()
            self.assertFalse(any('SQLite compatibility:' in item.value for item in page.info))


if __name__ == '__main__':
    unittest.main()
