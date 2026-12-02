"""Hardcoded question sets. Add the user's SQL solutions to each sql field."""
from dataclasses import dataclass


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
        id="basic-2", title="Question 2 · December 2003 subtotals",
        question="Display Product Category, Order Date, and SubTotal in the month of December 2003. Order the result set in ascending order of Order Date.",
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
        question="List the average units sold for each category in the months of April 2003 and May 2003.",
        source_page=4, expected_rows=4,
    ),
    Question(
        id="basic-10a", title="Question 10a · Clothing versus bikes",
        question="Find those months of 2003 for which products in Clothing have been sold less than products in Bikes (OrderQty). Also display the sales quantity for the Clothing category for those months.",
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
        question="Find the total products sold by married employees aged between 40 and 50 in quarter 3 of 2003.",
        source_page=6, expected_rows=1,
    ),
    Question(
        id="basic-13", title="Question 13 · Customers buying every category",
        question="Find the count of customers who have purchased products from all the categories.",
        source_page=6, expected_rows=1,
    ),
    Question(
        id="basic-14", title="Question 14 · Bikes and accessories sales share",
        question="Find the total sales percentage for the Bikes and Accessories categories in June 2004.",
        hint='Use the "Line Total" column for sales.',
        source_page=7, expected_rows=2,
    ),
    Question(
        id="basic-15", title="Question 15 · Category sales contribution",
        question="Find the percentage contribution to total sales for all categories in quarter 2 of calendar year 2003, rounded to two decimal places. List the categories by their percentage contribution in decreasing order.",
        hint='Use the "Line Total" column for sales.',
        source_page=7, expected_rows=4,
    ),
    Question(
        id="basic-16", title="Question 16 · Largest unit-sales range",
        question="List the category for which the difference between the maximum and minimum units sold is greatest in 2003.",
        source_page=7, expected_rows=1,
    ),
    Question(
        id="basic-17", title="Question 17 · Subcategory intersection",
        question="List those subcategories from which products were sold in January 2003 and February 2004, with and without using INTERSECT, for the Clothing category.",
        source_page=7, expected_rows=4,
    ),
    Question(
        id="basic-18", title="Question 18 · Least average sales by category",
        question="Find the product in each category having the least average sales shares in 2003.",
        source_page=8, expected_rows=4,
    ),
)


INTERMEDIATE_SQL_QUESTIONS = (
    Question(
        id="intermediate-1", title="Exercise 1: High-Value Customer Retention (CTEs + Joins)",
        question="Find all individual customers (PersonType = 'IN') who placed orders in both 2013 and 2014, and whose total combined spend (SubTotal) across those two years exceeded $10,000.",
        tables=("Sales.SalesOrderHeader", "Sales.Customer", "Person.Person"),
        expected_columns=("CustomerID", "FullName", "Spend_2013", "Spend_2014", "TotalCombinedSpend"),
        sort="TotalCombinedSpend descending.",
    ),
    Question(
        id="intermediate-2", title="Exercise 2: Top 3 Products per Subcategory (Window Functions)",
        question="Rank every product within its subcategory by total units sold (OrderQty). Return only the top 3 products per subcategory.",
        tables=("Sales.SalesOrderDetail", "Production.Product", "Production.ProductSubcategory"),
        expected_columns=("SubcategoryName", "ProductName", "TotalUnitsSold", "RankInSubcategory"),
        rule="Use DENSE_RANK() so ties are preserved, and exclude products that have no subcategory (ProductSubcategoryID IS NULL).",
    ),
    Question(
        id="intermediate-3", title="Exercise 3: Month-over-Month Territory Growth (LAG + CTEs)",
        question="Calculate the total monthly revenue (SubTotal) for each sales territory during the year 2013, alongside the previous month's revenue and the percentage change from the prior month.",
        tables=("Sales.SalesOrderHeader", "Sales.SalesTerritory"),
        expected_columns=("TerritoryName", "OrderMonth (1–12)", "MonthlyRevenue", "PrevMonthRevenue", "MoM_Growth_Pct"),
        sort="TerritoryName ascending, OrderMonth ascending.",
    ),
    Question(
        id="intermediate-4", title="Exercise 4: Unsold Inventory Valuation (Left Join / Anti-Join)",
        question="Identify all finished goods (FinishedGoodsFlag = 1) currently in inventory that have never appeared on any sales order. Calculate the total tied-up capital (Quantity * StandardCost) for each of these products across all warehouse locations.",
        tables=("Production.Product", "Production.ProductInventory", "Sales.SalesOrderDetail"),
        expected_columns=("ProductID", "ProductName", "TotalStockQty", "StandardCost", "TiedUpCapital"),
        sort="TiedUpCapital descending.",
    ),
    Question(
        id="intermediate-5", title="Exercise 5: Running Total of Employee Sick & Vacation Hours by Department",
        question="For every current employee (CurrentFlag = 1), calculate a running cumulative total of VacationHours within their current department, ordered by their HireDate (oldest hire first).",
        tables=("HumanResources.Employee", "HumanResources.EmployeeDepartmentHistory", "HumanResources.Department", "Person.Person"),
        expected_columns=("DepartmentName", "EmployeeName", "HireDate", "VacationHours", "CumulativeDeptVacationHours"),
        rule="Filter EmployeeDepartmentHistory where EndDate IS NULL to get each employee's active department.",
    ),
    Question(
        id="intermediate-6", title="Exercise 6: Order Processing Delay Outliers (Window Averages)",
        question="Find all sales orders shipped in 2014 where the processing time (DATEDIFF(DAY, OrderDate, ShipDate)) was strictly greater than the average processing time for that specific shipping method (ShipMethodID).",
        tables=("Sales.SalesOrderHeader", "Purchasing.ShipMethod"),
        expected_columns=("SalesOrderID", "ShipMethodName", "OrderDate", "ShipDate", "DaysToShip", "AvgDaysForMethod"),
        sort="DaysToShip descending.",
    ),
)


BUSINESS_QUESTIONS = (
    Question(
        id='business-1',
        title='Exercise 1: Discount Cannibalization & Margin Analysis',
        question='Analyze whether offering line-item discounts (UnitPriceDiscount > 0) actually increases net profit or erodes margins across product categories.\n\n**Metrics to compute:**\n- Separate discounted lines (UnitPriceDiscount > 0) from full-price lines (UnitPriceDiscount = 0) per category.\n- Calculate total revenue (LineTotal), total cost (OrderQty * StandardCost), gross profit (Revenue - Cost), and gross margin percentage.',
        tables=('Sales.SalesOrderDetail', 'Production.Product', 'Production.ProductSubcategory', 'Production.ProductCategory'),
        expected_columns=('CategoryName', 'PricingTier (Discounted vs. Full Price)', 'OrderLineCount', 'TotalUnitsSold', 'TotalRevenue', 'TotalGrossProfit', 'GrossMarginPct'),
        sort='CategoryName ascending, PricingTier ascending.',
    ),
    Question(
        id='business-2',
        title='Exercise 2: RFM (Recency, Frequency, Monetary) Customer Segmentation',
        question="Segment all individual customers (PersonType = 'IN') into behavioral tiers using the latest order date in the database (MAX(OrderDate)) as the reference date.\n\n**Metrics to compute:**\n- RecencyDays: Days between the customer's last order and the dataset's maximum OrderDate.\n- Frequency: Total distinct orders (SalesOrderID).\n- Monetary: Lifetime SubTotal spend.\n- Score each metric from 1 to 4 using NTILE(4) (ensure lower RecencyDays receives a higher score of 4).",
        tables=('Sales.SalesOrderHeader', 'Sales.Customer', 'Person.Person'),
        expected_columns=('CustomerID', 'FullName', 'RecencyDays', 'Frequency', 'Monetary', 'R_Score', 'F_Score', 'M_Score', 'CombinedRFM (e.g.', "'444')"),
        sort='CombinedRFM descending, Monetary descending.',
    ),
    Question(
        id='business-3',
        title='Exercise 3: Second-Order Conversion & Time-to-Repeat Analysis',
        question='Evaluate customer onboarding retention by measuring how many first-time buyers return for a second purchase, and how long it takes them to convert.\n\n**Metrics to compute:**\n- Group customers by their first-ever order year (CohortYear).\n- Count total customers in each cohort, how many placed a second order (on a strictly later OrderDate), the repeat conversion rate (%), and the average days between Order 1 and Order 2.',
        tables=('Sales.SalesOrderHeader', 'Sales.Customer'),
        expected_columns=('CohortYear', 'TotalCustomers', 'RepeatCustomers', 'RepeatConversionRatePct', 'AvgDaysToSecondOrder'),
        sort='CohortYear ascending.',
    ),
    Question(
        id='business-4',
        title='Exercise 4: Salesperson Quota Attainment & Performance Variance',
        question="Compare each salesperson's actual fiscal/calendar year sales against their assigned SalesQuota to identify consistent over-performers and under-performers.\n\n**Metrics to compute:**\n- Aggregate SubTotal per SalesPersonID for the year 2013 (exclude online orders where SalesPersonID IS NULL).\n- Compare against SalesQuota (NULL quotas should be excluded or flagged).",
        tables=('Sales.SalesOrderHeader', 'Sales.SalesPerson', 'Person.Person'),
        expected_columns=('SalesPersonID', 'SalesPersonName', 'SalesQuota', 'ActualSales2013', 'VarianceAmount', 'QuotaAttainmentPct'),
        sort='QuotaAttainmentPct descending.',
    ),
    Question(
        id='business-5',
        title='Exercise 5: Vendor Delivery Lead-Time & Rejection Rate Scorecard',
        question='Evaluate supplier reliability by measuring actual delivery delays and defective goods across all purchase orders.\n\n**Metrics to compute:**\n- Total purchase orders and total units ordered (OrderQty).\n- Rejection rate percentage: SUM(RejectedQty) * 100.0 / SUM(OrderQty).\n- Average actual lead time in days (DATEDIFF(DAY, OrderDate, ShipDate)) for completed orders (Status = 4).',
        tables=('Purchasing.PurchaseOrderHeader', 'Purchasing.PurchaseOrderDetail', 'Purchasing.Vendor'),
        expected_columns=('VendorID', 'VendorName', 'CreditRating', 'TotalPOs', 'TotalUnitsOrdered', 'RejectionRatePct', 'AvgLeadTimeDays'),
        sort='RejectionRatePct descending.',
        rule='Include only vendors with at least 10 purchase orders.',
    ),
    Question(
        id='business-6',
        title='Exercise 6: Online vs. Reseller Channel Mix by Territory',
        question='Compare B2C (OnlineOrderFlag = 1) versus B2B reseller (OnlineOrderFlag = 0) performance across geographic sales territories.\n\n**Metrics to compute:**\n- For each territory, compute total revenue (SubTotal), order count, average order value (AOV), and the percentage share of territory revenue generated by the Online channel.',
        tables=('Sales.SalesOrderHeader', 'Sales.SalesTerritory'),
        expected_columns=('TerritoryName', 'CountryRegionCode', 'OnlineOrders', 'ResellerOrders', 'OnlineRevenue', 'ResellerRevenue', 'OnlineAOV', 'ResellerAOV', 'OnlineRevenueSharePct'),
        sort='OnlineRevenueSharePct descending.',
    ),
    Question(
        id='business-7',
        title='Exercise 7: Seasonal Day-of-Week & Quarter Demand Heatmap',
        question="Identify peak ordering patterns across quarters and days of the week to guide warehouse staffing and inventory staging.\n\n**Metrics to compute:**\n- Group orders across all years by DATEPART(QUARTER, OrderDate) and day of week (DATENAME(WEEKDAY, OrderDate)).\n- Calculate total orders, total revenue (SubTotal), and each day's percentage contribution to that quarter's total revenue.",
        tables=('Sales.SalesOrderHeader',),
        expected_columns=('OrderQuarter', 'DayOfWeek', 'OrderCount', 'TotalRevenue', 'PctOfQuarterRevenue'),
        sort='OrderQuarter ascending, TotalRevenue descending.',
    ),
    Question(
        id='business-8',
        title='Exercise 8: Scrap & Manufacturing Loss Root-Cause Analysis',
        question='Pinpoint which manufacturing locations and scrap reasons generate the highest financial loss on work orders.\n\n**Metrics to compute:**\n- Filter work orders where ScrappedQty > 0 and ScrapReasonID IS NOT NULL.\n- Estimate scrap cost as ScrappedQty * StandardCost (from Production.Product).\n- Rank scrap reasons within each production Location by total scrap cost.',
        tables=('Production.WorkOrder', 'Production.WorkOrderRouting', 'Production.Location', 'Production.ScrapReason', 'Production.Product'),
        expected_columns=('LocationName', 'ScrapReasonName', 'AffectedWorkOrders', 'TotalScrappedUnits', 'EstimatedScrapCost', 'CostRankInLocation'),
        sort='LocationName ascending, CostRankInLocation ascending.',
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


QUESTION_SETS = (
    QuestionSet(
        id="basic-sql", title="Basic SQL: select, join, group by", questions=BASIC_SQL_QUESTIONS,
        description="Question set 1 · 20 read-only exercises. SQL solutions are blank until you provide them.",
        source="AdventureWorks SQL Questions and Output Document 1.3.pdf",
    ),
    QuestionSet(
        id="intermediate-sql", title="Intermediate SQL: CTEs Window functions",
        questions=INTERMEDIATE_SQL_QUESTIONS,
        description="6 self-practice exercises. SQL solutions are blank until you provide them.",
    ),
    QuestionSet(
        id="business", title="business questions", questions=BUSINESS_QUESTIONS,
        description="8 business diagnostics exercises. SQL solutions are blank until you provide them.",
    ),
    QuestionSet(id="examples", title="Examples", questions=EXAMPLE_QUESTIONS),
)
