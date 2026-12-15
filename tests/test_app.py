import os
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import psycopg
import streamlit as st
from streamlit.testing.v1 import AppTest

from query_runner import MAX_ROWS, run_query, unique_names
from questions import BASIC_SQL_QUESTIONS, QuestionSet
from solutions import SQLITE_SOLUTIONS

ROOT = Path(__file__).resolve().parents[1]


class AppTests(unittest.TestCase):
    def setUp(self):
        # AppTest cannot drive third-party iframes. Exercise draft/execution
        # behavior through a native widget; verify Ace separately.
        editor = patch('sql_editor.render_sql_editor', side_effect=lambda value, **kw:
                       st.text_area('SQL query', key=kw['key']))
        editor.start()
        self.addCleanup(editor.stop)

    def test_format_sql_preserves_literals_without_running_query(self):
        with patch('query_runner.psycopg.connect') as connect:
            page = AppTest.from_file(str(ROOT / 'app.py')).run()
            page.text_area(key='sql_basic-1a').set_value("select 'Keep Case' as label from sales.customer where customerid = 1;").run()
            page.button(key='format_basic-1a').click().run()
            formatted = page.text_area(key='sql_basic-1a').value
            self.assertIn('SELECT', formatted)
            self.assertIn('\nFROM', formatted)
            self.assertIn("'Keep Case'", formatted)
            self.assertFalse(page.exception)
            connect.assert_not_called()

    def test_database_switch_keeps_drafts_and_results_separate(self):
        with patch.dict(os.environ, {'DB_BACKEND':'sqlite'}):
            page = AppTest.from_file(str(ROOT / 'app.py')).run()
            page.selectbox(key='question_basic-sql').set_value('basic-8').run()
            self.assertIn('strftime', page.text_area(key='sql_basic-8').value)
            custom = "SELECT strftime('%Y', '2024-01-01') AS my_year;"
            page.text_area(key='sql_basic-8').set_value(custom).run()
            page.session_state['result_sqlite_basic-8'] = {'error':'SQLite-only result'}
            page.run()
        with patch.dict(os.environ, {'DB_BACKEND':'postgres'}):
            page.run()
            self.assertNotIn('strftime', page.text_area(key='sql_basic-8').value)
            self.assertIn('EXTRACT', page.text_area(key='sql_basic-8').value)
            self.assertFalse(any(item.value == 'SQLite-only result' for item in page.error))
            page.text_area(key='sql_basic-8').set_value('SELECT 17 AS pg_draft;').run()
        with patch.dict(os.environ, {'DB_BACKEND':'sqlite'}):
            page.run()
            self.assertEqual(page.text_area(key='sql_basic-8').value, custom)
            self.assertTrue(any(item.value == 'SQLite-only result' for item in page.error))
        with patch.dict(os.environ, {'DB_BACKEND':'postgres'}):
            page.run()
            self.assertEqual(page.text_area(key='sql_basic-8').value, 'SELECT 17 AS pg_draft;')
            self.assertFalse(page.exception)
            page.selectbox(key='question_basic-sql').set_value('basic-9').run()
        with patch.dict(os.environ, {'DB_BACKEND':'sqlite'}):
            page.run()
            page.selectbox(key='question_basic-sql').set_value('basic-8').run()
            self.assertEqual(page.text_area(key='sql_basic-8').value, custom)
        with patch.dict(os.environ, {'DB_BACKEND':'postgres'}):
            page.run()
            self.assertEqual(page.text_area(key='sql_basic-8').value, 'SELECT 17 AS pg_draft;')

    def test_legacy_sqlite_default_is_replaced_in_postgres_session(self):
        with patch.dict(os.environ, {'DB_BACKEND':'postgres'}):
            page = AppTest.from_file(str(ROOT / 'app.py'))
            page.session_state['question_basic-sql'] = 'basic-8'
            page.session_state['sql_basic-8'] = SQLITE_SOLUTIONS['basic-8']
            page.session_state['solutions_loaded_postgres_basic-8'] = True
            page.run()
            self.assertNotIn('strftime', page.text_area(key='sql_basic-8').value)
            self.assertFalse(page.exception)

    def test_updated_basic_dates_replace_old_session_query(self):
        page = AppTest.from_file(str(ROOT / "app.py"))
        page.session_state['question_basic-sql'] = 'basic-2'
        page.session_state['sql_basic-2'] = "SELECT '2003-12-01' AS old_date;"
        page.session_state['result_basic-2'] = {'error': 'Old empty result'}
        page.run()
        self.assertFalse(page.exception)
        query = page.text_area(key='sql_basic-2').value
        self.assertIn('2023-12-01', query)
        self.assertNotIn('2003', query)
        self.assertTrue(any('December 2023' in item.value for item in page.markdown))
        self.assertFalse(any(item.value == 'Old empty result' for item in page.error))

    def test_simplified_exercises_replace_old_answers_and_results_once(self):
        with patch("query_runner.psycopg.connect") as connect:
            page = AppTest.from_file(str(ROOT / "app.py"))
            page.session_state['sql_intermediate-1'] = 'SELECT 999 AS old_answer;'
            page.session_state['result_intermediate-1'] = {'error': 'Old exercise result'}
            page.run()
            self.assertIn('customer_spending', page.text_area(key='sql_intermediate-1').value)
            self.assertFalse(any(item.value == 'Old exercise result' for item in page.error))
            self.assertEqual(page.session_state['previous_query_drafts']['intermediate-1'], 'SELECT 999 AS old_answer;')
            page.text_area(key='sql_intermediate-1').set_value('SELECT 17 AS my_edit;').run()
            self.assertEqual(page.text_area(key='sql_intermediate-1').value, 'SELECT 17 AS my_edit;')
            connect.assert_not_called()

    def test_restore_solution_preserves_editability_without_running_sql(self):
        with patch("query_runner.psycopg.connect") as connect:
            page = AppTest.from_file(str(ROOT / "app.py")).run()
            solution = page.text_area(key="sql_basic-1a").value
            page.text_area(key="sql_basic-1a").set_value("SELECT 17 AS draft;").run()
            self.assertEqual(page.text_area(key="sql_basic-1a").value, "SELECT 17 AS draft;")
            page.button(key="restore_basic-1a").click().run()
            self.assertEqual(page.text_area(key="sql_basic-1a").value, solution)
            self.assertFalse(page.exception)
            connect.assert_not_called()

    def test_older_question_objects_render_without_new_optional_fields(self):
        legacy = SimpleNamespace(**{key: value for key, value in vars(BASIC_SQL_QUESTIONS[0]).items()
                                   if key not in {"tables", "expected_columns", "rule", "sort"}})
        group = QuestionSet(id="legacy", title="Legacy session", questions=(legacy,))
        with patch("questions.QUESTION_SETS", (group,)):
            page = AppTest.from_file(str(ROOT / "app.py")).run()
        self.assertFalse(page.exception)
        self.assertIn("SELECT", page.text_area[0].value)

    def test_page_loads_without_executing_sql(self):
        with patch("query_runner.psycopg.connect") as connect:
            page = AppTest.from_file(str(ROOT / "app.py")).run()
        self.assertFalse(page.exception)
        self.assertEqual([tab.label for tab in page.tabs], ["Basic SQL: select, join, group by", "Intermediate SQL: CTEs Window functions", "business questions", "Examples"])
        self.assertEqual(len(page.text_area), 4)
        self.assertEqual(len(page.selectbox(key="question_basic-sql").options), 20)
        self.assertIn("SELECT", page.text_area(key="sql_basic-1a").value)
        self.assertEqual(page.button[0].label, "Run query")
        connect.assert_not_called()

    def test_business_exercises_include_metrics_and_output_structure(self):
        with patch("query_runner.psycopg.connect") as connect:
            page = AppTest.from_file(str(ROOT / "app.py")).run()
            self.assertEqual(len(page.selectbox(key="question_business").options), 8)
            for number in range(1, 9):
                page.selectbox(key="question_business").set_value(f"business-{number}").run()
                self.assertFalse(page.exception)
                self.assertIn("SELECT", page.text_area(key=f"sql_business-{number}").value)
                content = "\n".join(item.value for item in page.markdown)
                for label in ("**Tables:**", "**Expected columns:**", "**Sort:**"):
                    self.assertIn(label, content)
                if number == 5:
                    self.assertIn("Count each purchase order once", content)
            connect.assert_not_called()

    def test_intermediate_exercise_details_with_solutions(self):
        with patch("query_runner.psycopg.connect") as connect:
            page = AppTest.from_file(str(ROOT / "app.py")).run()
            picker = page.selectbox(key="question_intermediate-sql")
            self.assertEqual(len(picker.options), 6)
            for number in range(1, 7):
                page.selectbox(key="question_intermediate-sql").set_value(f"intermediate-{number}").run()
                self.assertIn("SELECT", page.text_area(key=f"sql_intermediate-{number}").value)
                content = "\n".join(item.value for item in page.markdown)
                self.assertIn("**Tables:**", content)
                self.assertIn("**Expected columns:**", content)
                if number == 2:
                    self.assertIn("DENSE_RANK()", content)
                if number == 5:
                    self.assertIn("ROWS frame", content)
                if number == 6:
                    self.assertIn("AVG() OVER", content)
                self.assertFalse(page.exception)
            connect.assert_not_called()

    def test_all_pdf_question_numbers_including_lettered_parts(self):
        numbers = ["1a", "1b", *map(str, range(2, 10)), "10a", "10b", *map(str, range(11, 19))]
        self.assertEqual([q.id for q in BASIC_SQL_QUESTIONS], [f"basic-{n}" for n in numbers])
        self.assertTrue(all(q.sql.strip() for q in BASIC_SQL_QUESTIONS))

    def test_draft_survives_switching_without_executing(self):
        with patch("query_runner.psycopg.connect") as connect:
            page = AppTest.from_file(str(ROOT / "app.py")).run()
            page.text_area(key="sql_basic-1a").set_value("SELECT 17 AS draft;").run()
            page.selectbox(key="question_basic-sql").set_value("basic-1b").run()
            self.assertIn("SELECT", page.text_area(key="sql_basic-1b").value)
            page.selectbox(key="question_basic-sql").set_value("basic-1a").run()
            self.assertEqual(page.text_area(key="sql_basic-1a").value, "SELECT 17 AS draft;")
            self.assertFalse(page.exception)
            connect.assert_not_called()

    def test_hints_and_table_change_notes_are_preserved(self):
        page = AppTest.from_file(str(ROOT / "app.py")).run()
        page.selectbox(key="question_basic-sql").set_value("basic-8").run()
        self.assertTrue(any("Hire Date" in item.value for item in page.markdown))
        self.assertTrue(all(not question.requires_write for question in BASIC_SQL_QUESTIONS))
        self.assertFalse(page.exception)

    def test_empty_query_does_not_connect(self):
        with patch("query_runner.psycopg.connect") as connect:
            with self.assertRaisesRegex(ValueError, "Enter a SQL query"):
                run_query("  \n")
        connect.assert_not_called()

    def test_join_column_names_are_displayable(self):
        self.assertEqual(unique_names(["id", "id", "id_2", "id"]), ["id", "id_2", "id_2_2", "id_3"])


@unittest.skipUnless(os.environ.get("RUN_DB_TESTS") == "1", "Set RUN_DB_TESTS=1 for live PostgreSQL tests")
class DatabaseTests(unittest.TestCase):
    setUp = AppTests.setUp

    def test_run_uses_the_displayed_database_after_switching(self):
        with patch.dict(os.environ, {'DB_BACKEND':'sqlite'}):
            page = AppTest.from_file(str(ROOT / 'app.py')).run()
            page.selectbox(key='question_basic-sql').set_value('basic-8').run()
            page.button(key='run_basic-8').click().run()
            self.assertFalse(page.error)
            self.assertFalse(page.dataframe[0].value.empty)
        with patch.dict(os.environ, {'DB_BACKEND':'postgres'}):
            page.run()
            page.button(key='run_basic-8').click().run()
            self.assertFalse(page.error)
            self.assertFalse(page.dataframe[0].value.empty)
            page.text_area(key='sql_basic-8').set_value("SELECT strftime('%Y', CURRENT_TIMESTAMP);")
            page.button(key='run_basic-8').click().run()
            self.assertTrue(any('Restore solution' in item.value for item in page.error))
            page.button(key='restore_basic-8').click().run()
            page.button(key='run_basic-8').click().run()
            self.assertFalse(page.error)
            self.assertFalse(page.exception)

    def test_button_runs_edited_sql(self):
        page = AppTest.from_file(str(ROOT / "app.py")).run()
        self.assertEqual(len(page.dataframe), 0)
        page.text_area[0].set_value("SELECT count(*) AS products FROM production.product;")
        page.button[0].click().run()
        self.assertFalse(page.exception)
        self.assertEqual(len(page.error), 0)
        self.assertEqual(page.dataframe[0].value.iloc[0]["products"], 504)
        page.run()
        self.assertEqual(page.dataframe[0].value.iloc[0]["products"], 504)

    def test_error_replaces_previous_result_and_recovers(self):
        page = AppTest.from_file(str(ROOT / "app.py")).run()
        page.button(key="run_example-products").click().run()
        self.assertEqual(len(page.dataframe[0].value), 10)
        page.text_area(key="sql_example-products").set_value("SELECT * FROM nonexistent_table;")
        page.button(key="run_example-products").click().run()
        self.assertEqual(len(page.error), 1)
        self.assertEqual(len(page.dataframe), 0)
        page.text_area(key="sql_example-products").set_value("SELECT 42 AS answer;")
        page.button(key="run_example-products").click().run()
        self.assertEqual(page.dataframe[0].value.iloc[0]["answer"], 42)

    def test_results_stay_with_their_question(self):
        page = AppTest.from_file(str(ROOT / "app.py")).run()
        page.text_area(key="sql_basic-1a").set_value("SELECT 42 AS answer;")
        page.button(key="run_basic-1a").click().run()
        page.selectbox(key="question_basic-sql").set_value("basic-1b").run()
        self.assertEqual(len(page.dataframe), 0)
        page.text_area(key="sql_basic-1b").set_value("SELECT 43 AS answer;")
        page.button(key="run_basic-1b").click().run()
        self.assertEqual(page.dataframe[0].value.iloc[0]["answer"], 43)
        page.selectbox(key="question_basic-sql").set_value("basic-1a").run()
        self.assertEqual(page.dataframe[0].value.iloc[0]["answer"], 42)
        self.assertEqual(page.text_area(key="sql_basic-1a").value, "SELECT 42 AS answer;")

    def test_cte_empty_result_and_duplicate_names(self):
        result = run_query("WITH n AS (SELECT 7 AS id) SELECT id, id FROM n;")
        self.assertEqual(list(result.data.columns), ["id", "id_2"])
        self.assertEqual(result.data.iloc[0].tolist(), [7, 7])
        empty = run_query("SELECT productid FROM production.product WHERE false;")
        self.assertTrue(empty.data.empty)
        self.assertEqual(list(empty.data.columns), ["productid"])

    def test_preview_limit(self):
        result = run_query(f"SELECT generate_series(1, {MAX_ROWS + 1}) AS n;")
        self.assertEqual(len(result.data), MAX_ROWS)
        self.assertTrue(result.truncated)

    def test_read_only_and_one_statement(self):
        with self.assertRaises(psycopg.errors.ReadOnlySqlTransaction):
            run_query("DELETE FROM production.product WHERE false;")
        with self.assertRaises(psycopg.errors.SyntaxError):
            run_query("SELECT 1; SELECT 2;")


if __name__ == "__main__":
    unittest.main()
