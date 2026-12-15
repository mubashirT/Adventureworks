"""Streamlit page for hardcoded question sets and editable SQL solutions."""
from functools import partial
import re

import psycopg
import sqlite3
import streamlit as st
import sqlparse

from questions import QUESTION_SETS
from query_runner import MAX_ROWS, database_backend, run_query
from sql_compatibility import SQLITE_NOTES
from solutions import SOLUTION_REVISIONS, starting_query
from reading import READINGS, reading_sections
from pathlib import Path
from data_management import render_data_management
from dashboards import render_practice_dashboards, render_sales_dashboard
from reporting_chat import render_reporting_chat
from sql_editor import render_sql_editor


def render_question_set(group, backend):
    if group.description:
        st.caption(group.description)
    if not group.questions:
        st.info("No questions have been added to this set yet.")
        return
    questions = {question.id: question for question in group.questions}
    selected = st.selectbox(
        "Question", options=list(questions), format_func=lambda key: questions[key].title,
        key=f"question_{group.id}",
    )
    question = questions[selected]
    st.subheader(question.title)
    st.write(question.question)
    if backend == "sqlite" and question.id in SQLITE_NOTES:
        st.info("SQLite compatibility: " + SQLITE_NOTES[question.id])
    # A live session can still hold question objects created before these optional fields existed.
    tables = getattr(question, "tables", ())
    expected_columns = getattr(question, "expected_columns", ())
    rule = getattr(question, "rule", "")
    sort = getattr(question, "sort", "")
    if tables:
        st.markdown("**Tables:** " + ", ".join(f"`{table}`" for table in tables))
    if expected_columns:
        st.markdown("**Expected columns:** " + ", ".join(f"`{column}`" for column in expected_columns))
    if rule:
        st.markdown(f"**Rule:** {rule}")
    if sort:
        st.markdown(f"**Sort:** {sort}")
    if question.hint:
        st.write(f"Hint: {question.hint}")
    if question.note:
        st.caption(f"Document note: {question.note}")
    if question.requires_write:
        st.info("This exercise requires table changes. The current Run query button executes read-only SQL.")

    all_drafts = st.session_state.setdefault("query_drafts_by_backend", {})
    drafts = all_drafts.setdefault(backend, {})
    editor_key = f"sql_{question.id}"
    default_sql = starting_query(question, backend)
    editor_backends = st.session_state.setdefault("editor_backends", {})
    previous_backend = editor_backends.get(question.id)
    result_key = f"result_{backend}_{question.id}"
    if previous_backend != backend:
        if previous_backend is not None:
            if editor_key in st.session_state:
                all_drafts.setdefault(previous_backend, {})[question.id] = st.session_state[editor_key]
        else:
            # Migrate old shared editors. Replace a known opposite-dialect default;
            # preserve custom SQL rather than attempting to translate it.
            legacy = st.session_state.get(editor_key, st.session_state.get("query_drafts", {}).get(question.id, ""))
            other_backend = "sqlite" if backend == "postgres" else "postgres"
            if legacy == starting_query(question, other_backend):
                legacy = default_sql
            if legacy.strip():
                drafts.setdefault(question.id, legacy)
            st.session_state.pop(f"result_{question.id}", None)
        st.session_state[editor_key] = drafts.get(question.id, default_sql)
        editor_backends[question.id] = backend
    migration_key = f"solutions_loaded_{backend}_{question.id}"
    revision = SOLUTION_REVISIONS.get(question.id, 1)
    if revision > 1:
        migration_key += f"_v{revision}"
    if migration_key not in st.session_state:
        previous = st.session_state.get(editor_key, drafts.get(question.id, ""))
        # Updated exercises need their matching answer, rather than the previous exercise's draft.
        if revision > 1 or not previous.strip():
            if revision > 1 and previous.strip() and previous != default_sql:
                st.session_state.setdefault("previous_query_drafts", {})[question.id] = previous
            st.session_state[editor_key] = default_sql
            drafts[question.id] = default_sql
            st.session_state.pop(result_key, None)
        st.session_state[migration_key] = True
    if editor_key not in st.session_state:
        st.session_state[editor_key] = drafts.get(question.id, default_sql)

    revision_key = f"editor_revision_{backend}_{question.id}"

    def replace_query(sql):
        st.session_state[editor_key] = sql
        drafts[question.id] = sql
        st.session_state[revision_key] = st.session_state.get(revision_key, 0) + 1

    def format_query():
        replace_query(sqlparse.format(
            st.session_state[editor_key], reindent=True, keyword_case="upper",
        ))

    def restore_solution():
        replace_query(default_sql)
        st.session_state.pop(result_key, None)

    st.markdown("**SQL query**")
    query = render_sql_editor(
        st.session_state[editor_key], key=editor_key, backend=backend,
        revision=st.session_state.get(revision_key, 0),
    )
    if query is None:
        query = st.session_state[editor_key]
    if query != st.session_state[editor_key]:
        st.session_state[editor_key] = query
    drafts[question.id] = query
    st.caption("SQL autocomplete appears as you type, or press Ctrl+Space. Use Tab to indent.")
    submitted = st.button("Run query", type="primary", key=f"run_{question.id}")
    st.button("Format SQL", key=f"format_{question.id}", on_click=format_query)
    st.button("Restore solution", key=f"restore_{question.id}", on_click=restore_solution)
    if submitted:
        drafts[question.id] = query
        with st.spinner("Running query…"):
            try:
                result = run_query(query, backend=backend)
                st.session_state[result_key] = {"result": result, "sql": query}
            except psycopg.Error as error:
                if isinstance(error, psycopg.OperationalError) and not error.sqlstate:
                    message = "Could not connect to PostgreSQL. Check that the Docker container is running and your .env connection settings are correct."
                else:
                    message = error.diag.message_primary or "PostgreSQL could not execute this query."
                    if error.sqlstate == "42883" and "strftime" in message.lower():
                        message += " This is SQLite syntax, but the active database is PostgreSQL. Click Restore solution to load the PostgreSQL answer."
                st.session_state[result_key] = {"error": message}
            except ValueError as error:
                st.session_state[result_key] = {"error": str(error)}
            except sqlite3.Error as error:
                st.session_state[result_key] = {"error": f"SQLite: {error}"}

    if result_key not in st.session_state:
        return
    saved = st.session_state[result_key]
    st.subheader("Result")
    if "error" in saved:
        st.error(saved["error"])
        return
    result = saved["result"]
    st.caption(f"{len(result.data):,} rows displayed · {result.elapsed:.3f} seconds")
    if result.truncated:
        st.info(f"Showing the first {MAX_ROWS:,} rows. Add a LIMIT or filter to narrow the result.")
    elif result.data.empty:
        st.info("The query ran successfully and returned no rows.")
    st.dataframe(result.data, hide_index=True, width="stretch")
    with st.expander("Executed query"):
        st.code(saved["sql"], language="sql")


def render_reading(week, content):
    st.header(week)
    schema_image = "![AdventureWorks core schema](docs/schema/overview.png)"
    if week == "Week 1: Foundations" and schema_image in content:
        before, after = content.split(schema_image, 1)
        st.markdown(before)
        schema_path = Path(__file__).resolve().parent / "docs/schema"
        st.image(str(schema_path / "overview.png"),
                 caption="AdventureWorks core schema · 11 tables · 10 foreign keys", width="stretch")
        st.download_button(
            "Download complete schema (SVG)",
            data=(schema_path / "complete.svg").read_bytes(),
            file_name="adventureworks-complete-schema.svg", mime="image/svg+xml",
        )
        st.markdown(after)
    elif week == "Week 2: Dimensional Modeling" and content.startswith("## Designed star schema\n"):
        heading, body = content.split("\n", 1)
        st.markdown(heading)
        st.image(str(Path(__file__).resolve().parent / "assets/star-schema.jpeg"),
                 caption="Designed star schema", width="stretch")
        st.markdown(body)
    else:
        st.markdown(content)


def render_practice():
    try:
        active_backend = database_backend()
        st.caption("Database: " + ("PostgreSQL" if active_backend == "postgres" else "SQLite"))
    except ValueError as error:
        st.error(str(error))
        return
    if not QUESTION_SETS:
        st.info("Add your first question set in questions.py.")
        return

    all_ids = [question.id for group in QUESTION_SETS for question in group.questions]
    if len(set(all_ids)) != len(all_ids) or len({group.id for group in QUESTION_SETS}) != len(QUESTION_SETS):
        st.error("Each question and question set in questions.py must have a unique ID.")
        return

    tabs = st.tabs([group.title for group in QUESTION_SETS])
    for tab, group in zip(tabs, QUESTION_SETS):
        with tab:
            render_question_set(group, active_backend)


st.set_page_config(page_title="AdventureWorks SQL Practice", page_icon="📚", layout="wide")
st.title("AdventureWorks SQL Practice")

course = {}
for week_number, week in enumerate(READINGS, start=1):
    pages = []
    for title, content in reading_sections(week):
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        pages.append(st.Page(
            partial(render_reading, week, content), title=title,
            url_path=f"week-{week_number}-{slug}",
        ))
    if week_number == 1:
        pages.append(st.Page(render_practice, title="SQL practice", default=True))
    if week_number == 2:
        pages.append(st.Page(render_data_management, title='Data management', url_path='data-management'))
    course[week] = pages

dashboards = [
    st.Page(render_sales_dashboard, title="Sales dashboard", url_path="sales-dashboard"),
    st.Page(render_practice_dashboards, title="SQL practice dashboards", url_path="practice-dashboards"),
    st.Page(render_reporting_chat, title="AI data chat", url_path="ai-data-chat"),
]
current_page = st.navigation({**course, "Dashboards": dashboards}, expanded=True)
current_page.run()

course_pages = [page for pages in course.values() for page in pages]
if current_page in course_pages:
    position = course_pages.index(current_page)
    st.divider()
    previous, following = st.columns(2)
    with previous:
        if position > 0:
            target = course_pages[position - 1]
            if st.button(f"← Previous: {target.title}", key="previous_section"):
                st.switch_page(target)
    with following:
        if position < len(course_pages) - 1:
            target = course_pages[position + 1]
            if st.button(f"Next: {target.title} →", key="next_section", type="primary"):
                st.switch_page(target)
        else:
            st.caption("You’ve reached the end of the course.")
