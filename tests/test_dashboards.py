import json
import os
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from query_runner import run_query


class DashboardTests(unittest.TestCase):
    def setUp(self):
        backend = patch.dict(os.environ, {"DB_BACKEND": "sqlite"})
        backend.start()
        self.addCleanup(backend.stop)

    def test_sales_filters_count_orders_without_joining_order_lines(self):
        page = AppTest.from_string(
            "from dashboards import render_sales_dashboard\nrender_sales_dashboard()"
        ).run()
        self.assertFalse(page.exception)
        self.assertEqual(len(page.get("vega_lite_chart")), 3)

        page.selectbox(key="dashboard_year").set_value(2023)
        page.selectbox(key="dashboard_channel").set_value("Online")
        page.radio(key="dashboard_measure").set_value("Orders").run()
        self.assertFalse(page.exception)
        self.assertFalse(page.error)
        expected = run_query("""
            SELECT COUNT(*) AS orders, COUNT(DISTINCT customerid) AS customers, SUM(subtotal) AS sales
            FROM sales.salesorderheader
            WHERE onlineorderflag AND orderdate >= '2023-01-01' AND orderdate < '2024-01-01'
        """).data.iloc[0]
        metrics = {item.label: item.value for item in page.metric}
        self.assertEqual(metrics["Orders"], f"{int(expected.orders):,}")
        self.assertEqual(metrics["Customers"], f"{int(expected.customers):,}")
        self.assertEqual(metrics["Sales"], f"{expected.sales:,.2f}")
        trend = json.loads(page.get("vega_lite_chart")[0].proto.spec)
        self.assertEqual(trend["encoding"]["y"]["field"], "orders")

    def test_each_practice_question_draws_charts_and_shows_sql(self):
        page = AppTest.from_string(
            "from dashboards import render_practice_dashboards\nrender_practice_dashboards()"
        ).run()
        for question, chart_count in (("basic-2", 2), ("basic-7", 1), ("business-2", 1), ("business-6", 2)):
            with self.subTest(question=question):
                page.selectbox(key="dashboard_practice_question").set_value(question).run()
                self.assertFalse(page.exception)
                self.assertFalse(page.error)
                self.assertEqual(len(page.get("vega_lite_chart")), chart_count)
                self.assertIn("SELECT", page.code[0].value)
                self.assertFalse(page.dataframe[0].value.empty)
