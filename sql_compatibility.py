"""Exercise-specific SQLite notes; these describe dialect differences, not solutions."""
DATES = "YEAR(), MONTH(), DATEPART(), and PostgreSQL EXTRACT/:: casts are not SQLite syntax. Use SQLite date functions or date-range comparisons; dates in this snapshot are ISO text."
DATE_MATH = "DATEDIFF(), PostgreSQL intervals, and subtracting date strings are not portable to SQLite. Use SQLite date/time functions for elapsed days and date-based calculations."
MONEY = "SQLite NUMERIC values can use floating point rather than PostgreSQL exact decimals. Financial totals and percentages may need explicit rounding; integer division also differs."

SQLITE_NOTES = {
    **{f"basic-{n}": DATES for n in ("2", "9", "10a", "14", "15", "16", "17", "18")},
    "basic-5": "PostgreSQL's ~ / ~* operators and SQL Server's pattern matching are not SQLite regex syntax. This app does not register a REGEXP function, so use supported SQLite pattern matching or provide a regex implementation.",
    "basic-8": DATE_MATH,
    "basic-10b": "LEFT() is not a SQLite string function. Use SQLite's substr() for character-based truncation.",
    "basic-11": "SQL Server LEN() and PostgreSQL char_length() are not SQLite string functions. SQLite provides length() and substr().",
    "basic-12": DATES + " " + DATE_MATH,
    "intermediate-1": DATES + " " + MONEY,
    "intermediate-3": DATES + " " + MONEY,
    "intermediate-4": MONEY,
    "intermediate-6": DATE_MATH + " " + DATES,
    "business-1": MONEY,
    "business-2": DATE_MATH + " NTILE(4) is supported by SQLite.",
    "business-3": DATE_MATH + " " + MONEY,
    "business-4": DATES + " " + MONEY,
    "business-5": DATE_MATH + " " + MONEY,
    "business-6": MONEY,
    "business-7": "DATEPART(QUARTER, ...) and DATENAME(WEEKDAY, ...) are SQL Server functions and are not available in SQLite. Use SQLite date functions to derive quarters and weekday labels.",
    "business-8": MONEY,
}
