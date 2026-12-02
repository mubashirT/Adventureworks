# SQL solutions

All 34 exercises have editable solutions: 20 basic, 6 intermediate, and 8 business questions. `solutions.py` defines PostgreSQL and SQLite versions; the app selects the appropriate one for the active database. `questions.py` exposes the PostgreSQL defaults in each question's `sql` field. No solution runs until **Run query** is pressed. **Restore solution** replaces the current editor draft with the supplied answer.

Date-based basic exercises use 2023 and 2024, complete years present in the imported data. Both prompts and PostgreSQL/SQLite answers use the updated dates, including the alternate INTERSECT solution. The intermediate and business exercises use all available records. Tests verify nonempty results for every date-based basic answer on both engines, including a positive quantity for Question 12, and use synthetic datasets to test business edge cases.

## Interpretation choices

- **Basic 1a:** The prompt asks for a sales order number, so the query returns `SalesOrderNumber`; the PDF example instead displays the numeric `SalesOrderID`.
- **Basic 1b:** Left joins preserve products with no subcategory; their subcategory and category values are NULL. The SQL comment supplies this explanation.
- **Basic 2:** Category subtotals are the sum of their line totals. Repeating the order header subtotal for every joined line would overstate sales.
- **Basic 3:** An order is excluded if any linked reason is Quality or Manufacturer, even when it also has an allowed reason. Orders without a recorded reason remain included.
- **Basic 5:** Spaces are not considered special characters. SQLite uses the app's registered `REGEXP` function; PostgreSQL uses its regex operator.
- **Basic 8:** Experience is completed years of service as of the execution date. Each employee is counted once, including employees without sales.
- **Basic 12:** Age is measured at the order date, not at today's date.
- **Basic 14:** Bikes and Accessories shares use sales of all categories as the denominator.
- **Basic 17:** The executable answer uses INTERSECT. The complete alternative using EXISTS is in a block comment in the same editor; replace the first query with it to run the alternative as a single statement.
- **Basic 18:** Average sales means mean order-line `LineTotal` per product. Ties at the minimum are retained.
- **Intermediate 1:** One CTE totals customer spending; the final SELECT filters totals strictly above $10,000.
- **Intermediate 2:** Products are ranked by price within each subcategory. DENSE_RANK keeps ties, so the top three price ranks may include more than three products. Products without a subcategory are excluded.
- **Intermediate 3:** LAG shows the previous order within the same customer. SalesOrderID breaks OrderDate ties. A customer's first previous-order value is NULL.
- **Intermediate 4:** One CTE sums inventory across locations, then a single join adds the product name. Only products with inventory records are included.
- **Intermediate 5:** Current employees are ordered by HireDate and BusinessEntityID. An explicit ROWS frame adds their vacation hours one employee at a time.
- **Intermediate 6:** AVG OVER shows the customer's average alongside every order without collapsing the rows.
- **Business 1:** Split order lines into Discounted and Full Price; count lines and sum LineTotal. No margin or causal analysis is required.
- **Business 2:** Group orders by customer and return the ten highest spend totals. CustomerID breaks ties at the limit.
- **Business 3:** More than one order qualifies as a repeat customer, including same-date orders.
- **Business 4:** Sum SubTotal by salesperson, excluding NULL salesperson IDs.
- **Business 5:** Count header records per vendor using one join. No purchase-order detail join is needed.
- **Business 6:** Group orders into Online and Reseller channels using OnlineOrderFlag.
- **Business 7:** Group by both year and month so January records from different years stay separate.
- **Business 8:** Sum positive scrapped quantities by recorded scrap reason. No routing, ranking, or cost allocation is required.

SQLite still uses floating point for some financial values. The dialect-specific starter queries address supported syntax, not all engine differences. Existing compatibility notes remain useful when editing the queries.
