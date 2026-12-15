"""SQL editor component, separate from the durable per-question draft state."""

from streamlit_ace import st_ace


def render_sql_editor(value, *, key, backend, revision):
    # Ace only reads its initial value on mount. Remount after format/restore,
    # while keeping the draft outside the component's transient widget state.
    return st_ace(
        value=value,
        language="pgsql" if backend == "postgres" else "sql",
        theme="tomorrow",
        height=320,
        tab_size=4,
        wrap=True,
        auto_update=True,
        placeholder="Write your SQL solution here…",
        key=f"ace_{backend}_{key}_{revision}",
    )
