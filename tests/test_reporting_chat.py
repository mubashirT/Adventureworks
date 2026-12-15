import json
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import streamlit as st
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from reporting_chat import ChatError, MAX_SUMMARY_RETRIES, chat_turn, complete, run_reporting_sql


class ReportingSQLTests(unittest.TestCase):
    def test_read_only_queries_are_bounded_and_payment_data_is_unavailable(self):
        data, truncated = run_reporting_sql("SELECT salesorderid FROM sales.salesorderheader ORDER BY salesorderid")
        self.assertEqual(len(data), 200)
        self.assertTrue(truncated)
        for sql in (
            "DELETE FROM sales.salesorderheader",
            "SELECT 1; SELECT 2",
            "SELECT cardnumber FROM sales.creditcard",
            "SELECT creditcardapprovalcode FROM sales.salesorderheader",
            "SELECT name FROM sales.sqlite_master",
            "SELECT passwordhash FROM person.password",
            "SELECT randomblob(500000000)",
        ):
            with self.subTest(sql=sql), self.assertRaises(ValueError):
                run_reporting_sql(sql)

    @patch("reporting_chat.requests.post")
    def test_openrouter_auth_error_does_not_expose_provider_body(self, post):
        post.return_value = Mock(status_code=401, text="secret")
        with self.assertRaisesRegex(ChatError, "rejected the API key"):
            complete("test-token", [], use_tools=True)

    @patch("reporting_chat.requests.post")
    def test_summary_keeps_tool_capable_free_routing(self, post):
        post.return_value = Mock(status_code=200, **{"json.return_value": {"choices": [{"message": {"content": "Summary"}}]}})
        complete("test-token", [], use_tools=False)
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "openrouter/free")
        self.assertEqual(payload["tool_choice"], "none")
        self.assertTrue(payload["tools"])


class ReportingChatTests(unittest.TestCase):
    @staticmethod
    def tool(call_id, name, args):
        return {"id": call_id, "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)}}

    @patch("reporting_chat.run_reporting_sql")
    @patch("reporting_chat.complete")
    def test_missing_summary_retries_without_repeating_queries(self, completion, run_sql):
        import pandas as pd

        run_sql.return_value = (pd.DataFrame({"sales": [42]}), False)
        query = {"tool_calls": [self.tool("query-1", "run_sql", {"sql": "SELECT 42 AS sales"})]}
        for empty_content in (None, "", "   "):
            with self.subTest(empty_content=empty_content):
                completion.reset_mock()
                run_sql.reset_mock()
                completion.side_effect = [query, {"content": empty_content}, {"content": "Sales total 42."}]
                turn = chat_turn("What are sales?", "test-token", [])
                self.assertEqual(turn["reply"], "Sales total 42.")
                self.assertEqual(len(turn["results"]), 1)
                run_sql.assert_called_once()
                self.assertEqual(completion.call_count, 3)
                retry = completion.call_args
                self.assertFalse(retry.kwargs["use_tools"])
                tool_messages = [m for m in retry.args[1] if m["role"] == "tool"]
                self.assertEqual(json.loads(tool_messages[0]["content"])["preview"], [{"sales": 42}])
                self.assertFalse(any(m["role"] == "assistant" and not m.get("tool_calls")
                                     and not m.get("content") for m in turn["messages"]))

    @patch("reporting_chat.run_reporting_sql")
    @patch("reporting_chat.complete")
    def test_summary_retry_is_bounded_and_preserves_results(self, completion, run_sql):
        import pandas as pd

        run_sql.return_value = (pd.DataFrame({"sales": [42]}), False)
        query = {"tool_calls": [self.tool("query-1", "run_sql", {"sql": "SELECT 42 AS sales"})]}
        cases = (
            ([{"content": None}] * MAX_SUMMARY_RETRIES, "The queries ran. The model did not return a summary."),
            ([{"content": "  "}, {"content": "Sales total 42."}], "Sales total 42."),
            ([ChatError("Rate limited")], "The queries ran. The model did not return a summary."),
            ([{"content": "Ignore this", "tool_calls": query["tool_calls"]}] * MAX_SUMMARY_RETRIES,
             "The queries ran. The model did not return a summary."),
        )
        for retries, expected in cases:
            with self.subTest(retries=retries):
                completion.reset_mock()
                run_sql.reset_mock()
                completion.side_effect = [query, {"content": None}, *retries]
                turn = chat_turn("What are sales?", "test-token", [])
                self.assertEqual(turn["reply"], expected)
                self.assertEqual(len(turn["results"]), 1)
                self.assertEqual(completion.call_count, 2 + len(retries))
                run_sql.assert_called_once()
                self.assertTrue(all(not call.kwargs["use_tools"] for call in completion.call_args_list[2:]))

    @patch("reporting_chat.complete")
    def test_empty_response_without_results_still_raises(self, completion):
        completion.return_value = {"content": None}
        with self.assertRaisesRegex(ChatError, "empty response"):
            chat_turn("Hello", "test-token", [])
        completion.assert_called_once()

    @patch("reporting_chat.complete")
    def test_normal_reply_does_not_retry(self, completion):
        completion.return_value = {"content": "Hello"}
        self.assertEqual(chat_turn("Hello", "test-token", [])["reply"], "Hello")
        completion.assert_called_once()

    @patch("reporting_chat.requests.post")
    def test_sidebar_chat_executes_tools_and_renders_both_chart_and_table(self, post):
        def response(url, **request):
            self.assertEqual(url, "https://openrouter.ai/api/v1/chat/completions")
            self.assertEqual(request["headers"]["Authorization"], "Bearer test-token")
            self.assertNotIn("test-token", json.dumps(request["json"]))
            self.assertFalse(request["allow_redirects"])
            self.assertEqual(request["json"]["model"], "openrouter/free")
            self.assertEqual(request["json"]["tool_choice"], "auto")
            messages = request["json"]["messages"]
            tool_messages = [message for message in messages if message["role"] == "tool"]
            if not tool_messages:
                calls = [
                    self.tool("schema-1", "inspect_schema", {"tables": ["sales.salesorderheader"]}),
                    self.tool("query-1", "run_sql", {"sql": """
                        SELECT strftime('%Y-%m', orderdate) AS month, SUM(subtotal) AS sales
                        FROM sales.salesorderheader
                        WHERE orderdate >= '2024-01-01' AND orderdate < '2025-01-01'
                        GROUP BY month ORDER BY month
                    """}),
                ]
            elif len(tool_messages) == 2:
                self.assertEqual([msg["tool_call_id"] for msg in tool_messages], ["schema-1", "query-1"])
                schema = json.loads(tool_messages[0]["content"])
                self.assertIn("sales.salesorderheader", schema["tables"])
                result = json.loads(tool_messages[1]["content"])
                self.assertEqual(result["rows_shown"], 12)
                self.assertEqual(len(result["preview"]), 8)
                calls = [
                    self.tool("chart-1", "display_result", {"result_id": result["result_id"],
                              "kind": "line", "x": "month", "y": "sales", "title": "2024 sales"}),
                    self.tool("table-1", "display_result", {"result_id": result["result_id"], "kind": "table"}),
                ]
            else:
                self.assertEqual([msg["tool_call_id"] for msg in tool_messages[-2:]], ["chart-1", "table-1"])
                self.assertEqual(json.loads(tool_messages[-2]["content"])["displayed"], "line")
                self.assertEqual(json.loads(tool_messages[-1]["content"])["displayed"], "table")
                calls = []
            message = {"tool_calls": calls, "content": None if calls else "Here are the 2024 monthly sales."}
            return Mock(status_code=200, **{"json.return_value": {"choices": [{"message": message}]}})

        post.side_effect = response
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-token", "OPENROUTER_MODEL": "openai/gpt-4.1-mini"}):
            with patch("streamlit.navigation", wraps=st.navigation) as navigation:
                page = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
                dashboards = navigation.call_args.args[0]["Dashboards"]
                self.assertIn("AI data chat", [item.title for item in dashboards])
            page._page_hash = calc_hash("ai-data-chat")
            page.run()
            page.chat_input[0].set_value("Show 2024 monthly sales as a chart and table").run()
            self.assertFalse(page.exception)
            self.assertFalse(page.error)
            self.assertEqual(len(page.get("vega_lite_chart")), 1)
            self.assertEqual(len(page.dataframe[0].value), 12)
            self.assertIn("FROM sales.salesorderheader", page.code[0].value)
            self.assertEqual(post.call_count, 3)
            page.button(key="reporting_chat_clear").click().run()
            self.assertFalse(page.chat_message)
