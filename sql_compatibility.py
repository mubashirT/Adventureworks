"""Exercise-specific SQLite notes; these describe dialect differences, not solutions."""
DATES = "YEAR(), MONTH(), DATEPART(), and PostgreSQL EXTRACT/:: casts are not SQLite syntax. Use SQLite date functions or date-range comparisons; dates in this snapshot are ISO text."
DATE_MATH = "DATEDIFF(), PostgreSQL intervals, and subtracting date strings are not portable to SQLite. Use SQLite date/time functions for elapsed days and date-based calculations."
MONEY = "SQLite NUMERIC values can use floating point rather than PostgreSQL exact decimals. Financial totals and percentages may need explicit rounding; integer division also differs."

SQLITE_NOTES = {
    **{f"basic-{n}": DATES for n in ("2", "9", "10a", "14", "15", "16", "17", "18")},
    "basic-5": "PostgreSQL's ~ / ~* operators are not SQLite regex syntax. The SQLite solution uses REGEXP, backed by the Python regex function registered by this app.",
    "basic-8": DATE_MATH,
    "basic-10b": "LEFT() is not a SQLite string function. Use SQLite's substr() for character-based truncation.",
    "basic-11": "SQL Server LEN() and PostgreSQL char_length() are not SQLite string functions. SQLite provides length() and substr().",
    "basic-12": DATES + " " + DATE_MATH,
    "intermediate-1": MONEY,
    "intermediate-6": MONEY,
    "business-1": MONEY,
    "business-2": MONEY,
    "business-4": MONEY,
    "business-6": MONEY,
    "business-7": DATES,
}
