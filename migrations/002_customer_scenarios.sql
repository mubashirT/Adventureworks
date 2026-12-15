-- Applied automatically on both PostgreSQL and SQLite (sales is attached on SQLite).
-- These source-side records survive star truncation and full star rebuilds.
CREATE TABLE IF NOT EXISTS sales.customeraddresshistory (
    customer_id INTEGER NOT NULL,
    effective_date TEXT NOT NULL,
    address_id INTEGER NOT NULL,
    territory_id INTEGER,
    full_name TEXT,
    email TEXT,
    city TEXT,
    state_province TEXT,
    country TEXT,
    PRIMARY KEY (customer_id, effective_date)
);
CREATE TABLE IF NOT EXISTS sales.scenariosalecost (
    order_id INTEGER NOT NULL,
    line_number INTEGER NOT NULL,
    standard_cost NUMERIC NOT NULL CHECK (standard_cost >= 0),
    PRIMARY KEY (order_id, line_number)
);
