"""Introductory course readings."""
READINGS = {
    'Week 1: Foundations': '''
## What is data engineering?
Data engineering is the work of collecting data, organizing it, and making it reliable and available for other people and applications.

For example, an online shop records orders in several systems. A data engineer builds a process that brings those orders together, fixes inconsistent formats, and delivers a useful sales table.

| Role | Main focus | Example question |
| --- | --- | --- |
| Data engineer | Build reliable data pipelines and storage | How can we deliver complete sales data every morning? |
| Data analyst | Explore data and explain business results | Which products sold best last month? |
| Data scientist | Use statistics and models to explain or predict outcomes | Which customers are likely to buy again? |

These roles often overlap. They work together and use many of the same tools, including SQL.

## A simple data lifecycle
**Collect → Store → Clean/transform → Make available**

1. **Collect:** Bring in records from applications, files, APIs, or databases. Example: collect yesterday’s orders.
2. **Store:** Save the data so it can be retrieved and processed. Example: keep an original copy of an orders file.
3. **Clean and transform:** Check the records and turn them into useful tables. Example: standardize dates, remove duplicate order IDs, and calculate sales totals.
4. **Make available:** Deliver the prepared data to reports, dashboards, applications, or other teams. Example: publish a daily sales table.

This is a repeating process. At each step, check quality, control who can access the data, and monitor failures. Keeping the original data helps you investigate problems and rerun processing when needed.

## Reading and video resources
Use these resources alongside the Week 1 notes, then try the SQL practice section.

1. **Watch:** [Fundamentals Of Data Engineering Masterclass — Darshil Parmar](https://www.youtube.com/watch?v=hf2go3E2m8g). As you watch, connect the ideas to the data lifecycle above and note questions to revisit.
2. **Read:** [Data Engineering For Beginners — Start Data Engineering](https://courses.startdataengineering.com/learn/de101/). Begin with “Start here” and use the book to explore how data pipelines are built. Work through the examples gradually as you learn the tools.
3. **Practice:** [Official PostgreSQL tutorial](https://www.postgresql.org/docs/current/tutorial.html). Start with “The SQL Language,” especially querying tables, joins, and aggregate functions, to prepare for the AdventureWorks SQL exercises.

## AdventureWorks business and schema

### Meet the business: AdventureWorks

**Adventure Works Cycles is a fictional bicycle manufacturer used in Microsoft's sample databases.** It makes and sells bicycles and related products, including components, clothing, and accessories. It sells through reseller stores and directly to individual customers online. Suppliers provide materials and products; employees handle purchasing, manufacturing, inventory, and sales.

In this course, we use a PostgreSQL version of its operational database. The company is fictional, but the relationships model everyday business operations. [Background: AdventureWorks business case](https://jise.org/Volume26/n3/JISEv26n3p177.pdf#page=3).

### What problem does the database solve?

AdventureWorks needs to keep connected, consistent records of **what it buys, makes, stocks, and sells, and who is involved**. An order needs a customer, products, quantities, prices, and delivery information. Purchasing needs to track which supplier provides each item, while production needs product, stock, and work-order records.

Keeping these facts in separate spreadsheets would make it easy to duplicate customer details, lose order lines, or record different names for the same product. The relational database gives each record an identifier and links related records with **primary keys and foreign keys**. For example, an order line must refer to an existing order.

This supports daily work such as looking up an order or checking inventory, and lets analysts answer questions such as “Which product categories generate the most sales?”, “Who are our repeat customers?”, and “How much are we buying from each vendor?”

### AdventureWorks database schema

A **schema** groups related tables. This version contains **69 tables and 90 foreign-key relationships** across six schemas:

| Schema | Business area | Example tables |
| --- | --- | --- |
| `sales` | Customers, orders, reseller stores, and sales territories | `customer`, `salesorderheader`, `salesorderdetail` |
| `production` | Products, categories, inventory, and manufacturing | `product`, `productcategory`, `workorder` |
| `purchasing` | Suppliers and orders placed with them | `vendor`, `purchaseorderheader`, `purchaseorderdetail` |
| `person` | Shared people, addresses, and contact details | `person`, `address`, `emailaddress` |
| `humanresources` | Employees, departments, and pay history | `employee`, `department`, `employeepayhistory` |
| `dbo` | Source database build information | `awbuildversion` |

The diagram below shows **11 central tables and 10 relationships**. Arrows point from the table holding a foreign key to the table it references. The complete diagram is available to download with all 69 tables and their primary and foreign key columns.

![AdventureWorks core schema](docs/schema/overview.png)

### How to read the relationships

Follow a sale through the database: `sales.salesorderheader` identifies the order and customer; `sales.salesorderdetail` records each product line with its quantity, unit price, and discount. An order containing three products has one header and three detail rows. Join the header to its lines using `salesorderid`, then join each line to `production.product` using `productid` to find what was sold.

The diagram also shows the offer/product relationship: order lines reference `sales.specialofferproduct` using the pair `(specialofferid, productid)`. This links each line to a valid product-and-offer combination. Products connect to subcategories and categories; purchase-order lines connect those same products to supplier orders.

This is an **operational database (OLTP)** designed to record business transactions. A data engineer can extract and transform these linked records into reporting tables, such as the sales star schema introduced in Week 2.

''',
    'Week 2: Dimensional Modeling': '''
## Dimensional modeling basics
Dimensional modeling organizes data so business questions are easier to answer.

- A **fact table** records business events and measurements, such as order quantity and sales amount.
- A **dimension table** describes the people, products, places, or dates related to those events.
- A **star schema** places a fact table in the center, connected to dimension tables. For example, a sales fact can link to customer, product, and date dimensions.
- **Grain** tells you exactly what one fact-table row represents. Write it down before choosing columns. For example: “one row per sales order line.”

If an order has three product lines, that grain creates three fact rows. Summing an order-level shipping charge on every line would count it three times unless you allocate it or store it separately.

## Surrogate keys
A **natural key** comes from the business, such as a customer number. A **surrogate key** is an internal identifier created for the warehouse, such as `customer_key = 101`.

Natural keys can change, collide across systems, or identify several historical versions of the same customer. A surrogate key gives each dimension row its own stable identity. Keep the natural key too, so you can match incoming records to the business entity.

Simple ways to generate surrogate keys include database identity columns or sequences, and UUIDs. Avoid using `MAX(key) + 1` when multiple loads could run together: two processes might choose the same number. When loading facts, look up the correct dimension key rather than generating a new dimension key for every fact.

## Full Load
A full load reads the entire source dataset and replaces the destination snapshot. It is useful for initial loads, small tables, or rebuilding a dataset when incremental tracking is unavailable.

A safe pattern is:

1. Load into a staging table while the current destination stays available.
2. Validate row counts, required fields, keys, and totals.
3. Publish the staged data using a transaction or an atomic table replacement supported by your database.
4. Record success and retain a recovery option.

Do not delete the destination before checking that the replacement is ready. Consider foreign keys, concurrent readers, and whether the source was read as a consistent snapshot. Replacing a current snapshot does not preserve SCD 2 history automatically.

## Change Data Capture (CDC)
CDC tracks inserts, updates, and deletes so a pipeline can process changes instead of reading everything again.

A simple incremental approach uses an `updated_at` timestamp. Save the last successful watermark, read records changed since that point, and merge them into the destination. Advance the watermark only after publishing succeeds.

Use a small overlap window and deduplicate by a stable key to handle retries or late records. Timestamp ties need careful boundaries or a key-based tie breaker. The source must update the timestamp whenever a relevant value changes.

Timestamp filtering alone usually misses hard deletes. A deleted flag, a separate deletion feed, or periodic reconciliation can help. Database transaction-log CDC is another approach that can capture changes more completely. Timestamp-based incremental loading is a practical approximation, with these limitations.

## Slowly Changing Dimensions Type 2 (SCD 2)
SCD 2 keeps a new dimension row when a tracked attribute changes. Each version gets a new surrogate key, while the natural key stays the same.

| Customer key | Customer ID | City | Effective from | Effective to | Current |
| --- | --- | --- | --- | --- | --- |
| 101 | C7 | Karachi | 2025-01-01 | 2025-06-01 | No |
| 205 | C7 | Lahore | 2025-06-01 | — | Yes |

Treat these intervals as **start inclusive, end exclusive**. A change closes the previous row and opens the new version together, ideally in one transaction. There should be one current version per customer and no overlapping effective intervals.

Facts should reference the version valid when the business event occurred. Late-arriving events may need a historical lookup rather than a lookup of only the current row. A current flag is convenient for present-day reporting; effective dates are needed to resolve historical event times.

## SCD Type 1 versus Type 2
| Approach | What happens to a changed city? | What history remains? |
| --- | --- | --- |
| Type 1 | Overwrite Karachi with Lahore | Only the latest value |
| Type 2 | Close the Karachi version and insert a Lahore version | Both historical versions |

Use Type 1 when you only need the latest value or are correcting an error. Use Type 2 when reporting needs the attribute as it was at the time of an event.

## Simple data quality checks
- **Nulls:** Required identifiers should not be missing.
- **Duplicates:** Keys should be unique at the declared grain. In an SCD 2 table, repeated natural keys are expected across versions; surrogate keys remain unique.
- **Unexpected values:** Check allowed statuses, valid date ranges, and sensible quantities.
- **Relationships:** A fact’s dimension keys should resolve to dimension rows.
- **History:** Check that effective intervals do not overlap and that each entity has only one current version.

```sql
-- Missing required IDs
SELECT COUNT(*) FROM sales.customer WHERE customerid IS NULL;

-- Duplicate IDs
SELECT customerid, COUNT(*)
FROM sales.customer
GROUP BY customerid
HAVING COUNT(*) > 1;

-- Unexpected order quantities
SELECT salesorderid, orderqty
FROM sales.salesorderdetail
WHERE orderqty <= 0;
```

Choose checks that match the business rules. Record failures and investigate them before publishing questionable data.

## Data Engineering Problem Statement

### The Business Problem: Historical Regional Sales & Customer Migration Analysis

### Scenario
Leadership at AdventureWorks wants to evaluate product sales revenue and profit margins across sales territories, while accurately tracking how customer relocations and product price/cost updates impact historical reporting.

Specifically, management needs to answer two core questions:

1. **Accurate Historical Attribution:** If a customer lived in California when they bought a mountain bike in Q1, and moved to Texas in Q3, Q1 revenue must stay attributed to California while Q3 revenue goes to Texas, instead of overwriting their address and skewing past regional numbers.
2. **Margin & Discount Impact:** How do unit discounts and changing product standard costs affect net profit across different product categories over time?

## Designed star schema

This design helps AdventureWorks compare sales and margins across regions without losing the history of customer moves or changing product costs.

### How it works

`FactInternetSales` is the center of the star. Each row represents **one product line on an internet order**, with its quantity, price, discount, cost, and profit. An order with three product lines creates three rows.

Four dimension tables add context:

| Dimension | What it tells us |
| --- | --- |
| `DimCustomer` | Who bought the product and where they lived at the time. |
| `DimProduct` | What was sold, including its category and subcategory. |
| `DimTerritory` | Which sales territory received credit for the order. |
| `DimDate` | When the order happened, for monthly, quarterly, and yearly reporting. |

### Why it was designed this way

- **Keep customer history.** `DimCustomer` uses SCD Type 2: a move creates a new customer version. A California purchase stays in California's totals after the customer moves to Texas. Each sale links to the version valid on its order date.
- **Keep historical margins accurate.** Each sale stores its actual price, discount, and unit cost at the time. Updating today's product cost cannot change yesterday's profit. Loading older sales requires dated cost records.
- **Keep product reporting simple.** `DimProduct` uses SCD Type 1, so names and categories are updated in place. Past sales therefore use the latest product descriptions and categories.
- **Use stable links.** Surrogate keys (`_sk`) connect sales to dimension rows. A new customer version gets a new key; the original customer ID stays the same.
- **Separate location from territory.** A customer's home state and the territory credited with a sale can differ, so both are recorded.
- **Refresh safely.** Date and territory tables use full loads with stable keys. This assumes territory history is unnecessary. Loads must also check for duplicate sales, missing links, and overlapping customer versions.

### A quick margin example

Two units at 100 each, with a 10% discount and a unit cost of 60, give **180 revenue, 120 cost, and 60 gross profit**. The margin is **60 ÷ 180 = 33.33%**. For a whole report, divide total profit by total revenue instead of averaging line margins.

The diagram labels this profit `net_profit`, but it is **gross profit based on standard cost**; other business expenses are not included.

''',
}


def reading_sections(week):
    """Use the reading headings as the course's individual section pages."""
    sections = READINGS[week].strip().removeprefix("## ").split("\n## ")
    return tuple((section.split("\n", 1)[0], "## " + section) for section in sections)
