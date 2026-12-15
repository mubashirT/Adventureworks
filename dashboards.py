"""Sales reporting and visualizations for selected SQL practice questions."""
import sqlite3

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

from query_runner import database_backend, run_query
from questions import BASIC_SQL_QUESTIONS, BUSINESS_QUESTIONS
from solutions import starting_query


CHANNEL_FILTERS = {
    "All channels": "TRUE",
    "Online": "onlineorderflag",
    "Reseller": "NOT onlineorderflag",
}
PRACTICE_IDS = ("basic-2", "basic-7", "business-2", "business-6")
PRACTICE_QUESTIONS = {q.id: q for q in (*BASIC_SQL_QUESTIONS, *BUSINESS_QUESTIONS)
                      if q.id in PRACTICE_IDS}
SALES_COLOR = "#3175bf"
VOLUME_COLOR = "#008478"


def month_sql(backend):
    return "strftime('%Y-%m', orderdate)" if backend == "sqlite" else "TO_CHAR(orderdate, 'YYYY-MM')"


def sales_dashboard_sql(backend, year, channel):
    date_filter = ""
    if year is not None:
        year = int(year)
        date_filter = f"AND orderdate >= '{year:04d}-01-01' AND orderdate < '{year + 1:04d}-01-01'"
    return f"""
WITH filtered_orders AS (
    SELECT salesorderid, customerid, territoryid, subtotal, {month_sql(backend)} AS month
    FROM sales.salesorderheader
    WHERE {CHANNEL_FILTERS[channel]} {date_filter}
),
category_sales AS (
    SELECT COALESCE(c.name, 'Uncategorized') AS label, SUM(d.linetotal) AS sales
    FROM filtered_orders h
    JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
    LEFT JOIN production.product p ON p.productid = d.productid
    LEFT JOIN production.productsubcategory s ON s.productsubcategoryid = p.productsubcategoryid
    LEFT JOIN production.productcategory c ON c.productcategoryid = s.productcategoryid
    GROUP BY COALESCE(c.name, 'Uncategorized')
),
territory_sales AS (
    SELECT COALESCE(t.name, 'Unassigned') AS label, SUM(h.subtotal) AS sales, COUNT(*) AS orders
    FROM filtered_orders h
    LEFT JOIN sales.salesterritory t ON t.territoryid = h.territoryid
    GROUP BY COALESCE(t.name, 'Unassigned')
)
SELECT 'total' AS section, 'Total' AS label, COALESCE(SUM(subtotal), 0) AS sales,
       COUNT(*) AS orders, COUNT(DISTINCT customerid) AS customers
FROM filtered_orders
UNION ALL
SELECT 'month', month, SUM(subtotal), COUNT(*), NULL
FROM filtered_orders
GROUP BY month
UNION ALL
SELECT 'category', label, sales, NULL, NULL FROM category_sales
UNION ALL
SELECT 'territory', label, sales, orders, NULL FROM territory_sales;
"""


def read_dashboard(sql, backend):
    result = run_query(sql, backend=backend)
    if result.truncated:
        raise ValueError("The results exceed the dashboard row limit. Choose a narrower filter if available.")
    return result.data


def show_database_error(error):
    if isinstance(error, psycopg.OperationalError) and not error.sqlstate:
        st.error("Could not connect to PostgreSQL. Check that the database is running and the connection settings are correct.")
    elif isinstance(error, psycopg.Error):
        st.error(error.diag.message_primary or "PostgreSQL could not load the dashboard.")
    else:
        st.error(str(error))


def dashboard_backend():
    backend = database_backend()
    st.caption("Data source · " + ("PostgreSQL" if backend == "postgres" else "SQLite"))
    return backend


def bar_chart(data, group, measure, group_title, measure_title, *, color=SALES_COLOR, extra_tooltips=()):
    chart = alt.Chart(data).mark_bar(color=color, cornerRadiusEnd=3).encode(
        x=alt.X(measure, type="quantitative", title=measure_title, axis=alt.Axis(format="~s")),
        y=alt.Y(group, type="nominal", title=group_title, sort="-x", axis=alt.Axis(labelLimit=175)),
        tooltip=[
            alt.Tooltip(group, type="nominal", title=group_title),
            alt.Tooltip(measure, type="quantitative", title=measure_title,
                        format=",d" if measure in ("OrderCount", "orders") else ",.2f"),
            *extra_tooltips,
        ],
    ).properties(height=max(145, len(data) * 27))
    st.altair_chart(chart, width="stretch")


def render_sales_dashboard():
    st.header("Sales dashboard")
    st.write("Track sales and order volume over time, then compare product categories and territories.")
    try:
        backend = dashboard_backend()
        years = read_dashboard(
            f"""SELECT DISTINCT CAST(SUBSTR({month_sql(backend)}, 1, 4) AS INTEGER) AS year
                FROM sales.salesorderheader WHERE orderdate IS NOT NULL ORDER BY year DESC""",
            backend,
        )["year"].dropna().astype(int).tolist()
        date_filter, channel_filter = st.columns(2)
        with date_filter:
            year = st.selectbox("Order year", [None, *years],
                                format_func=lambda value: "All years" if value is None else str(value),
                                key="dashboard_year")
        with channel_filter:
            channel = st.selectbox("Sales channel", list(CHANNEL_FILTERS), key="dashboard_channel")
        data = read_dashboard(sales_dashboard_sql(backend, year, channel), backend)
    except (psycopg.Error, sqlite3.Error, ValueError) as error:
        show_database_error(error)
        return

    totals = data.loc[data["section"] == "total"].iloc[0]
    orders = int(totals["orders"])
    if not orders:
        st.info("No sales orders match these filters.")
        return

    sales = totals["sales"]
    values = (
        ("Sales", f"{sales:,.2f}"),
        ("Orders", f"{orders:,}"),
        ("Customers", f"{int(totals['customers']):,}"),
        ("Average order value", f"{sales / orders:,.2f}"),
    )
    for column, (label, value) in zip(st.columns(4), values):
        column.metric(label, value, border=True)
    st.caption("Sales use order subtotals after discounts, before tax and freight. Customers are counted once per selection.")

    monthly = data.loc[data["section"] == "month", ["label", "sales", "orders"]].copy()
    monthly["Month"] = pd.to_datetime(monthly.pop("label"), format="%Y-%m", utc=True)
    covered_months = pd.date_range(monthly["Month"].min(), monthly["Month"].max(), freq="MS", name="Month")
    monthly = monthly.set_index("Month").reindex(covered_months, fill_value=0).reset_index()
    monthly["Month name"] = monthly["Month"].dt.strftime("%B %Y")
    monthly["sales"] = monthly["sales"].astype(float)
    monthly["orders"] = monthly["orders"].astype(int)

    st.subheader("Monthly performance")
    measure_title = st.radio("Measure", ("Sales", "Orders"), horizontal=True, key="dashboard_measure")
    measure = measure_title.lower()
    chart = alt.Chart(monthly).mark_line(
        point=True, strokeWidth=2.5, color=SALES_COLOR if measure == "sales" else VOLUME_COLOR,
    ).encode(
        x=alt.X("Month:T", title=None, scale=alt.Scale(type="utc"), axis=alt.Axis(format="%b %Y")),
        y=alt.Y(measure, type="quantitative", title=measure_title, axis=alt.Axis(format="~s")),
        tooltip=[
            alt.Tooltip("Month name:N", title="Month"),
            alt.Tooltip("sales:Q", title="Sales", format=",.2f"),
            alt.Tooltip("orders:Q", title="Orders", format=",d"),
        ],
    ).properties(height=295)
    st.altair_chart(chart, width="stretch")

    category = data.loc[data["section"] == "category", ["label", "sales"]].copy()
    category["sales"] = category["sales"].astype(float)
    territory = data.loc[data["section"] == "territory", ["label", "sales", "orders"]].copy()
    territory["sales"] = territory["sales"].astype(float)
    territory["orders"] = territory["orders"].astype(int)
    category_column, territory_column = st.columns(2)
    with category_column:
        st.subheader("Sales by product category")
        st.caption("Category sales use discounted line totals.")
        if category.empty:
            st.info("The selected orders have no product lines.")
        else:
            bar_chart(category, "label", "sales", "Category", "Sales")
    with territory_column:
        st.subheader("Sales by territory")
        st.caption("Territory comes from each sales order.")
        bar_chart(territory, "label", "sales", "Territory", "Sales", color=VOLUME_COLOR,
                  extra_tooltips=[alt.Tooltip("orders:Q", title="Orders", format=",d")])

    with st.expander("View chart data"):
        for label, table in (
            ("Monthly performance", monthly[["Month name", "sales", "orders"]].rename(
                columns={"Month name": "Month", "sales": "Sales", "orders": "Orders"},
            )),
            ("Sales by category", category.rename(columns={"label": "Category", "sales": "Sales"})),
            ("Sales by territory", territory.rename(columns={"label": "Territory", "sales": "Sales", "orders": "Orders"})),
        ):
            st.write(label)
            st.dataframe(table, hide_index=True, width="stretch")


def december_charts(data):
    data = data.assign(OrderDate=pd.to_datetime(data["OrderDate"], utc=True), SubTotal=data["SubTotal"].astype(float))
    day_categories = pd.MultiIndex.from_product(
        [pd.date_range("2023-12-01", periods=31, tz="UTC"), data["ProductCategory"].unique()],
        names=["OrderDate", "ProductCategory"],
    )
    daily = data.set_index(["OrderDate", "ProductCategory"]).reindex(day_categories, fill_value=0).reset_index()
    daily["Date label"] = daily["OrderDate"].dt.strftime("%d %b %Y")
    st.subheader("Daily sales by category")
    st.caption("Category subtotals come from order lines. Days with no sales for a category are shown as zero.")
    chart = alt.Chart(daily).mark_line(point=True).encode(
        x=alt.X("OrderDate:T", title="Day in December 2023", scale=alt.Scale(type="utc"), axis=alt.Axis(format="%d")),
        y=alt.Y("SubTotal:Q", title="Sales", axis=alt.Axis(format="~s")),
        color=alt.Color("ProductCategory:N", title="Category", legend=alt.Legend(orient="bottom")),
        tooltip=[
            alt.Tooltip("Date label:N", title="Order date"),
            alt.Tooltip("ProductCategory:N", title="Category"),
            alt.Tooltip("SubTotal:Q", title="Sales", format=",.2f"),
        ],
    ).properties(height=285)
    st.altair_chart(chart, width="stretch")

    st.subheader("December sales by category")
    by_category = data.groupby("ProductCategory", as_index=False)["SubTotal"].sum()
    bar_chart(by_category, "ProductCategory", "SubTotal", "Category", "Sales")


def territory_heatmap(data):
    data = data.assign(RevenueGenerated=data["RevenueGenerated"].astype(float))
    st.subheader("Category sales across territories")
    st.caption("Darker cells indicate higher sales. Hover over a cell for its exact value.")
    chart = alt.Chart(data).mark_rect(strokeWidth=1, stroke="white").encode(
        x=alt.X("Category:N", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Location:N", title="Territory"),
        color=alt.Color("RevenueGenerated:Q", title="Sales", scale=alt.Scale(scheme="blues", zero=True),
                        legend=alt.Legend(orient="bottom", format="~s")),
        tooltip=[
            alt.Tooltip("Location:N", title="Territory"),
            alt.Tooltip("Category:N"),
            alt.Tooltip("RevenueGenerated:Q", title="Sales", format=",.2f"),
        ],
    ).properties(height=max(180, 28 * data["Location"].nunique()))
    st.altair_chart(chart, width="stretch")


def top_customer_chart(data):
    data = data.assign(CustomerID=data["CustomerID"].astype(str), TotalSpent=data["TotalSpent"].astype(float))
    st.subheader("Top 10 customers by spending")
    bar_chart(data, "CustomerID", "TotalSpent", "Customer ID", "Total spending",
              extra_tooltips=[alt.Tooltip("TotalOrders:Q", title="Orders", format=",d")])


def channel_charts(data):
    data = data.assign(TotalSales=data["TotalSales"].astype(float))
    sales, orders = st.columns(2)
    with sales:
        st.subheader("Sales by channel")
        bar_chart(data, "SalesChannel", "TotalSales", "Channel", "Sales")
    with orders:
        st.subheader("Orders by channel")
        bar_chart(data, "SalesChannel", "OrderCount", "Channel", "Orders", color=VOLUME_COLOR)


def render_practice_dashboards():
    st.header("SQL practice dashboards")
    st.write("Explore charts built from the SQL practice questions and inspect the queries behind them.")
    question_id = st.selectbox("Practice question", PRACTICE_IDS,
                               format_func=lambda key: PRACTICE_QUESTIONS[key].title,
                               key="dashboard_practice_question")
    question = PRACTICE_QUESTIONS[question_id]
    st.write(question.question)
    if question.rule:
        st.caption(question.rule)
    try:
        backend = dashboard_backend()
        sql = starting_query(question, backend)
        data = read_dashboard(sql, backend)
    except (psycopg.Error, sqlite3.Error, ValueError) as error:
        show_database_error(error)
        return

    if data.empty:
        st.info("This practice query returned no rows.")
    else:
        render_chart = {
            "basic-2": december_charts,
            "basic-7": territory_heatmap,
            "business-2": top_customer_chart,
            "business-6": channel_charts,
        }
        render_chart[question_id](data)

    with st.expander("View SQL and results"):
        st.code(sql, language="sql")
        st.dataframe(data, hide_index=True, width="stretch")
