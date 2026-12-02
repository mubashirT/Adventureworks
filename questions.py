"""Hardcoded question sets with tested, editable SQL solutions."""
from dataclasses import dataclass, replace
from solutions import POSTGRES_SOLUTIONS


@dataclass(frozen=True)
class Question:
    id: str
    title: str
    question: str
    sql: str = ""
    hint: str = ""
    note: str = ""
    source_page: int | None = None
    expected_rows: int | None = None
    requires_write: bool = False
    tables: tuple[str, ...] = ()
    expected_columns: tuple[str, ...] = ()
    rule: str = ""
    sort: str = ""


@dataclass(frozen=True)
class QuestionSet:
    id: str
    title: str
    questions: tuple[Question, ...]
    description: str = ""
    source: str = ""


BASIC_SQL_QUESTIONS = (
    Question(
        id="basic-1a", title="Question 1a · Sales order product details",
        question="Display the Sales Order Number, Product Name, Product Sub Category Name, Product Category Name, Unit Price, Unit Price Discount, and Line Total. Display the result in the alphabetical order of products.",
        source_page=1, expected_rows=120364,
    ),
    Question(
        id="basic-1b", title="Question 1b · Products and missing categories",
        question="Display the ProductID, Product, ProductSubCategoryID, ProductSubCategory, ProductCategoryID, and Product Category. Display the result in the alphabetical order of products. Explain why you see NULLs in all columns except ProductID and Product.",
        source_page=1, expected_rows=502,
    ),
    Question(
        id="basic-2", title="Question 2 · December 2023 subtotals",
        question="Display Product Category, Order Date, and SubTotal in the month of December 2023. Order the result set in ascending order of Order Date.",
        source_page=2, expected_rows=94,
    ),
    Question(
        id="basic-3", title="Question 3 · Exclude sales reasons",
        question="Display the Sales Order ID, Sale Reason, Reason Type, ShipDate, SubTotal, Tax Amount, Freight, and Total Due for those orders which do not have Sale Reason Quality and Manufacturer.",
        source_page=2, expected_rows=24350,
    ),
    Question(
        id="basic-4", title="Question 4 · Discounts and product names",
        question="List the products having DiscountPct less than or equal to 0.45. Exclude products starting with R. Arrange the products from Z to A.",
        source_page=3, expected_rows=245,
    ),
    Question(
        id="basic-5", title="Question 5 · Regular expressions",
        question="Find all the product names which have any special character or number (0-9) within their name using a regular expression.",
        source_page=3, expected_rows=372,
    ),
    Question(
        id="basic-6", title="Question 6 · Highest tax rate",
        question="Find the province which has the highest tax rate.",
        source_page=3, expected_rows=1,
    ),
    Question(
        id="basic-7", title="Question 7 · Sales by category and territory",
        question="Display total sales for each category for each territory.",
        source_page=4, expected_rows=40,
    ),
    Question(
        id="basic-8", title="Question 8 · Sales by employee experience",
        question="Find total sales for employees having work experience of less than 15 years, between 15 and 18 years, and greater than 18 years.",
        hint="Use the Hire Date column from the HR schema to calculate work experience.",
        source_page=4, expected_rows=2,
    ),
    Question(
        id="basic-9", title="Question 9 · Average units sold",
        question="List the average units sold for each category in the months of April 2023 and May 2023.",
        source_page=4, expected_rows=4,
    ),
    Question(
        id="basic-10a", title="Question 10a · Clothing versus bikes",
        question="Find those months of 2023 for which products in Clothing have been sold less than products in Bikes (OrderQty). Also display the sales quantity for the Clothing category for those months.",
        source_page=5, expected_rows=7,
    ),
    Question(
        id="basic-10b", title="Question 10b · Shortened product names",
        question="Truncate the product name to 10 characters and display the shortened name and the actual description of the products.",
        source_page=5, expected_rows=1752,
    ),
    Question(
        id="basic-11", title="Question 11 · Characters removed",
        question="For Question 10b, also display the number of characters deleted for each product name.",
        source_page=6, expected_rows=1752,
    ),
    Question(
        id="basic-12", title="Question 12 · Married employee sales",
        question="Find the total products sold by married employees aged between 40 and 50 in quarter 3 of 2023.",
        source_page=6, expected_rows=1,
    ),
    Question(
        id="basic-13", title="Question 13 · Customers buying every category",
        question="Find the count of customers who have purchased products from all the categories.",
        source_page=6, expected_rows=1,
    ),
    Question(
        id="basic-14", title="Question 14 · Bikes and accessories sales share",
        question="Find the total sales percentage for the Bikes and Accessories categories in June 2024.",
        hint='Use the "Line Total" column for sales.',
        source_page=7, expected_rows=2,
    ),
    Question(
        id="basic-15", title="Question 15 · Category sales contribution",
        question="Find the percentage contribution to total sales for all categories in quarter 2 of calendar year 2023, rounded to two decimal places. List the categories by their percentage contribution in decreasing order.",
        hint='Use the "Line Total" column for sales.',
        source_page=7, expected_rows=4,
    ),
    Question(
        id="basic-16", title="Question 16 · Largest unit-sales range",
        question="List the category for which the difference between the maximum and minimum units sold is greatest in 2023.",
        source_page=7, expected_rows=1,
    ),
    Question(
        id="basic-17", title="Question 17 · Subcategory intersection",
        question="List those subcategories from which products were sold in January 2023 and February 2024, with and without using INTERSECT, for the Clothing category.",
        source_page=7, expected_rows=4,
    ),
    Question(
        id="basic-18", title="Question 18 · Least average sales by category",
        question="Find the product in each category having the least average sales shares in 2023.",
        source_page=8, expected_rows=4,
    ),
)


INTERMEDIATE_SQL_QUESTIONS = (
    Question(
        id='intermediate-1',
        title='Exercise 1: Customer spending with a CTE',
        question='Use a CTE to add up how much each customer has spent. Show customers who spent more than $10,000.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('CustomerID', 'TotalSpent'),
        sort='TotalSpent descending.',
        rule='Use one CTE to calculate total spending for each customer.',
    ),
    Question(
        id='intermediate-2',
        title='Exercise 2: Rank products by price',
        question='Show the three highest price ranks in each product subcategory.',
        tables=('Production.Product',),
        expected_columns=('ProductSubcategoryID', 'ProductName', 'ListPrice', 'RankInSubcategory'),
        sort='ProductSubcategoryID ascending, RankInSubcategory ascending.',
        rule='Use DENSE_RANK() on ListPrice, highest first. Keep ties and exclude products without a subcategory.',
    ),
    Question(
        id='intermediate-3',
        title='Exercise 3: Look at the previous order',
        question='For each customer, show each order amount and the amount of their previous order.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('CustomerID', 'SalesOrderID', 'OrderDate', 'OrderAmount', 'PreviousOrderAmount'),
        sort='CustomerID ascending, OrderDate ascending, SalesOrderID ascending.',
        rule='Use LAG(). Sort each customer’s orders by OrderDate, then SalesOrderID. The first order has no previous amount.',
    ),
    Question(
        id='intermediate-4',
        title='Exercise 4: Product stock with a CTE',
        question='Use a CTE to total the stock for each product across all locations. Join it to Product to show the product name.',
        tables=('Production.ProductInventory', 'Production.Product'),
        expected_columns=('ProductID', 'ProductName', 'TotalStock'),
        sort='TotalStock descending.',
        rule='Show products that have inventory records.',
    ),
    Question(
        id='intermediate-5',
        title='Exercise 5: Running total of vacation hours',
        question='List current employees in hire-date order. Show their vacation hours and a running total of vacation hours.',
        tables=('HumanResources.Employee',),
        expected_columns=('EmployeeID', 'HireDate', 'VacationHours', 'RunningVacationHours'),
        sort='HireDate ascending, EmployeeID ascending.',
        rule='Include CurrentFlag = true. Use SUM() OVER with a ROWS frame. Break hire-date ties with BusinessEntityID.',
    ),
    Question(
        id='intermediate-6',
        title='Exercise 6: Compare orders with the customer average',
        question='Show each order amount next to the average order amount for that customer.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('CustomerID', 'SalesOrderID', 'OrderAmount', 'AverageCustomerOrderAmount'),
        sort='CustomerID ascending, SalesOrderID ascending.',
        rule='Use AVG() OVER with PARTITION BY CustomerID.',
    ),
)


BUSINESS_QUESTIONS = (
    Question(
        id='business-1',
        title='Exercise 1: Sales with and without discounts',
        question='Compare discounted order lines with full-price order lines. Show the number of lines and total sales for each group.',
        tables=('Sales.SalesOrderDetail',),
        expected_columns=('PricingTier', 'OrderLineCount', 'TotalSales'),
        sort='PricingTier ascending.',
        rule='A line is discounted when UnitPriceDiscount > 0. Use LineTotal for sales.',
    ),
    Question(
        id='business-2',
        title='Exercise 2: Our top 10 customers',
        question='Which 10 customers have spent the most? Show their customer ID, number of orders, and total spending.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('CustomerID', 'TotalOrders', 'TotalSpent'),
        sort='TotalSpent descending.',
        rule='Use SubTotal for spending.',
    ),
    Question(
        id='business-3',
        title='Exercise 3: Customers who ordered again',
        question='Find customers who have placed more than one order. Show their customer ID and order count.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('CustomerID', 'OrderCount'),
        sort='OrderCount descending.',
        rule='Count orders even if they were placed on the same date.',
    ),
    Question(
        id='business-4',
        title='Exercise 4: Sales by salesperson',
        question='How much has each salesperson sold? Show the salesperson ID and total sales.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('SalesPersonID', 'TotalSales'),
        sort='TotalSales descending.',
        rule='Use SubTotal. Leave out orders with no SalesPersonID.',
    ),
    Question(
        id='business-5',
        title='Exercise 5: Orders from each vendor',
        question='How many purchase orders have we placed with each vendor? Show the vendor name and order count.',
        tables=('Purchasing.PurchaseOrderHeader', 'Purchasing.Vendor'),
        expected_columns=('VendorName', 'PurchaseOrderCount'),
        sort='PurchaseOrderCount descending.',
        rule='Count each purchase order once.',
    ),
    Question(
        id='business-6',
        title='Exercise 6: Online and reseller sales',
        question='Compare online orders with reseller orders. Show the number of orders and total sales for each channel.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('SalesChannel', 'OrderCount', 'TotalSales'),
        sort='SalesChannel ascending.',
        rule='OnlineOrderFlag = true means Online; false means Reseller. Use SubTotal for sales.',
    ),
    Question(
        id='business-7',
        title='Exercise 7: Monthly sales',
        question='Show the number of orders and total sales for each year and month in the data.',
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('OrderYear', 'OrderMonth', 'OrderCount', 'TotalSales'),
        sort='OrderYear ascending, OrderMonth ascending.',
        rule='Use OrderDate for the year and month, and SubTotal for sales.',
    ),
    Question(
        id='business-8',
        title='Exercise 8: Common scrap reasons',
        question='Which scrap reasons account for the most scrapped units? Show each reason and its total scrapped quantity.',
        tables=('Production.WorkOrder', 'Production.ScrapReason'),
        expected_columns=('ScrapReason', 'TotalScrappedUnits'),
        sort='TotalScrappedUnits descending.',
        rule='Include work orders with ScrappedQty > 0 and a recorded scrap reason.',
    ),
)

EXAMPLE_QUESTIONS = (
    Question(
        id="example-products",
        title="Example: Most expensive products",
        question="Show the 10 most expensive products, including their ID, name, and list price.",
        sql="""SELECT productid, name, listprice
FROM production.product
ORDER BY listprice DESC, productid
LIMIT 10;""",
    ),
)


BASIC_SQL_QUESTIONS = tuple(replace(q, sql=POSTGRES_SOLUTIONS[q.id]) for q in BASIC_SQL_QUESTIONS)
INTERMEDIATE_SQL_QUESTIONS = tuple(replace(q, sql=POSTGRES_SOLUTIONS[q.id]) for q in INTERMEDIATE_SQL_QUESTIONS)
BUSINESS_QUESTIONS = tuple(replace(q, sql=POSTGRES_SOLUTIONS[q.id]) for q in BUSINESS_QUESTIONS)


QUESTION_SETS = (
    QuestionSet(
        id="basic-sql", title="Basic SQL: select, join, group by", questions=BASIC_SQL_QUESTIONS,
        description="Question set 1 · 20 read-only exercises with editable solutions.",
        source="AdventureWorks SQL Questions and Output Document 1.3.pdf",
    ),
    QuestionSet(
        id="intermediate-sql", title="Intermediate SQL: CTEs Window functions",
        questions=INTERMEDIATE_SQL_QUESTIONS,
        description="6 easy CTE and window-function exercises with editable solutions.",
    ),
    QuestionSet(
        id="business", title="business questions", questions=BUSINESS_QUESTIONS,
        description="8 easy business questions with editable solutions.",
    ),
    QuestionSet(id="examples", title="Examples", questions=EXAMPLE_QUESTIONS),
)
