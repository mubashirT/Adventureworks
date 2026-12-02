"""Streamlit page for hardcoded question sets and editable SQL solutions."""
import psycopg
import sqlite3
import streamlit as st

from questions import QUESTION_SETS
from query_runner import MAX_ROWS, database_backend, run_query
from sql_compatibility import SQLITE_NOTES
from solutions import SOLUTION_REVISIONS, starting_query


def render_question_set(group):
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
    if database_backend() == "sqlite" and question.id in SQLITE_NOTES:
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

    drafts = st.session_state.setdefault("query_drafts", {})
    editor_key = f"sql_{question.id}"
    default_sql = starting_query(question, database_backend())
    migration_key = f"solutions_loaded_{database_backend()}_{question.id}"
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
            st.session_state.pop(f"result_{question.id}", None)
        st.session_state[migration_key] = True
    if editor_key not in st.session_state:
        st.session_state[editor_key] = drafts.get(question.id, default_sql)

    def save_draft():
        st.session_state["query_drafts"][question.id] = st.session_state[editor_key]

    def restore_solution():
        st.session_state[editor_key] = default_sql
        st.session_state["query_drafts"][question.id] = default_sql
        st.session_state.pop(f"result_{question.id}", None)

    query = st.text_area(
        "SQL query", height=320,
        key=editor_key, on_change=save_draft, placeholder="Write your SQL solution here…",
    )
    submitted = st.button("Run query", type="primary", key=f"run_{question.id}")
    st.button("Restore solution", key=f"restore_{question.id}", on_click=restore_solution)
    result_key = f"result_{question.id}"
    if submitted:
        drafts[question.id] = query
        with st.spinner("Running query…"):
            try:
                result = run_query(query)
                st.session_state[result_key] = {"result": result, "sql": query}
            except psycopg.Error as error:
                if isinstance(error, psycopg.OperationalError) and not error.sqlstate:
                    message = "Could not connect to PostgreSQL. Check that the Docker container is running and your .env connection settings are correct."
                else:
                    message = error.diag.message_primary or "PostgreSQL could not execute this query."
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


st.set_page_config(page_title="AdventureWorks SQL Practice", page_icon="📚", layout="wide")
st.title("AdventureWorks SQL Practice")
try:
    st.caption("Database: " + ("PostgreSQL" if database_backend() == "postgres" else "SQLite"))
except ValueError as error:
    st.error(str(error))
    st.stop()
if not QUESTION_SETS:
    st.info("Add your first question set in questions.py.")
    st.stop()

all_ids = [question.id for group in QUESTION_SETS for question in group.questions]
if len(set(all_ids)) != len(all_ids) or len({group.id for group in QUESTION_SETS}) != len(QUESTION_SETS):
    st.error("Each question and question set in questions.py must have a unique ID.")
    st.stop()

tabs = st.tabs([group.title for group in QUESTION_SETS])
for tab, group in zip(tabs, QUESTION_SETS):
    with tab:
        render_question_set(group)
