"""Executable solutions for both SQL dialects; basic exercise dates use the available dataset."""


def build_solutions(dialect):
    sqlite = dialect == 'sqlite'
    def year(x):
        return f"CAST(strftime('%Y', {x}) AS INTEGER)" if sqlite else f'CAST(EXTRACT(YEAR FROM {x}) AS INTEGER)'
    def month(x):
        return f"CAST(strftime('%m', {x}) AS INTEGER)" if sqlite else f'CAST(EXTRACT(MONTH FROM {x}) AS INTEGER)'
    def age(birthday, asof):
        if sqlite:
            return f"({year(asof)} - {year(birthday)} - CASE WHEN strftime('%m-%d', {asof}) < strftime('%m-%d', {birthday}) THEN 1 ELSE 0 END)"
        return f'CAST(EXTRACT(YEAR FROM AGE(CAST({asof} AS DATE), CAST({birthday} AS DATE))) AS INTEGER)'
    category_joins = '''JOIN production.product p ON p.productid = d.productid
JOIN production.productsubcategory sc ON sc.productsubcategoryid = p.productsubcategoryid
JOIN production.productcategory c ON c.productcategoryid = sc.productcategoryid'''
    desc_joins = '''FROM production.product p
JOIN production.productmodelproductdescriptionculture mc ON mc.productmodelid = p.productmodelid
JOIN production.productdescription pd ON pd.productdescriptionid = mc.productdescriptionid'''
    q = {}
    q['basic-1a'] = f'''-- The prompt asks for the order number; the PDF displays the numeric order ID.
SELECT h.salesordernumber AS "SalesOrderNumber", p.name AS "ProductName",
       sc.name AS "ProductSubCategoryName", c.name AS "ProductCategoryName",
       d.unitprice AS "UnitPrice", d.unitpricediscount AS "UnitPriceDiscount",
       d.linetotal AS "LineTotal"
FROM sales.salesorderdetail d
JOIN sales.salesorderheader h ON h.salesorderid = d.salesorderid
{category_joins}
ORDER BY p.name, h.salesorderid, d.salesorderdetailid;'''
    q['basic-1b'] = '''-- LEFT JOIN preserves products without a subcategory, so category columns are NULL.
SELECT p.productid AS "ProductID", p.name AS "Product",
       sc.productsubcategoryid AS "ProductSubCategoryID", sc.name AS "ProductSubCategory",
       c.productcategoryid AS "ProductCategoryID", c.name AS "ProductCategory"
FROM production.product p
LEFT JOIN production.productsubcategory sc ON sc.productsubcategoryid = p.productsubcategoryid
LEFT JOIN production.productcategory c ON c.productcategoryid = sc.productcategoryid
ORDER BY p.name, p.productid;'''
    q['basic-2'] = f'''-- Allocate category subtotals from line totals; repeating header SubTotal per line overcounts sales.
SELECT c.name AS "ProductCategory", CAST(h.orderdate AS {'TEXT' if sqlite else 'DATE'}){' ' if not sqlite else ''} AS "OrderDate",
       SUM(d.linetotal) AS "SubTotal"
FROM sales.salesorderheader h
JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
{category_joins}
WHERE h.orderdate >= '2023-12-01' AND h.orderdate < '2024-01-01'
GROUP BY c.productcategoryid, c.name, CAST(h.orderdate AS {'TEXT' if sqlite else 'DATE'})
ORDER BY "OrderDate", c.name;'''
    if sqlite:
        q['basic-2'] = q['basic-2'].replace('CAST(h.orderdate AS TEXT)', 'date(h.orderdate)')
    q['basic-3'] = '''-- Exclude the entire order if ANY linked reason is Quality or Manufacturer.
-- Orders with no recorded reason are retained with NULL reason fields.
SELECT h.salesorderid AS "SalesOrderID", r.name AS "SaleReason", r.reasontype AS "ReasonType",
       h.shipdate AS "ShipDate", h.subtotal AS "SubTotal", h.taxamt AS "TaxAmt",
       h.freight AS "Freight", h.totaldue AS "TotalDue"
FROM sales.salesorderheader h
LEFT JOIN sales.salesorderheadersalesreason hr ON hr.salesorderid = h.salesorderid
LEFT JOIN sales.salesreason r ON r.salesreasonid = hr.salesreasonid
WHERE NOT EXISTS (
    SELECT 1 FROM sales.salesorderheadersalesreason x
    JOIN sales.salesreason bad ON bad.salesreasonid = x.salesreasonid
    WHERE x.salesorderid = h.salesorderid AND bad.name IN ('Quality', 'Manufacturer')
)
ORDER BY h.salesorderid, r.salesreasonid;'''
    q['basic-4'] = '''SELECT DISTINCT p.name AS "ProductName"
FROM production.product p
JOIN sales.specialofferproduct op ON op.productid = p.productid
JOIN sales.specialoffer o ON o.specialofferid = op.specialofferid
WHERE o.discountpct <= 0.45 AND UPPER(p.name) NOT LIKE 'R%'
ORDER BY "ProductName" DESC;'''
    regex = "p.name REGEXP '[^A-Za-z ]'" if sqlite else "p.name ~ '[^A-Za-z ]'"
    q['basic-5'] = f'''-- Spaces are excluded from the definition of special characters.
SELECT p.name AS "ProductName" FROM production.product p
WHERE {regex}
ORDER BY p.name, p.productid;'''
    q['basic-6'] = '''SELECT sp.name AS "ProvinceName", t.taxrate AS "TaxRate", t.name AS "TaxName"
FROM sales.salestaxrate t
JOIN person.stateprovince sp ON sp.stateprovinceid = t.stateprovinceid
WHERE t.taxrate = (SELECT MAX(taxrate) FROM sales.salestaxrate)
ORDER BY sp.name, t.salestaxrateid;'''
    q['basic-7'] = f'''SELECT t.name AS "Location", c.name AS "Category", ROUND(SUM(d.linetotal), 2) AS "RevenueGenerated"
FROM sales.salesorderheader h
JOIN sales.salesterritory t ON t.territoryid = h.territoryid
JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
{category_joins}
GROUP BY t.territoryid, t.name, c.productcategoryid, c.name
ORDER BY t.name, c.name;'''
    q['basic-8'] = f'''-- Completed years of service as of today; count every employee once, including non-sales staff.
WITH employee_sales AS (
    SELECT salespersonid, SUM(subtotal) AS total_sales
    FROM sales.salesorderheader WHERE salespersonid IS NOT NULL GROUP BY salespersonid
), tenure AS (
    SELECT e.businessentityid, {age('e.hiredate', 'CURRENT_DATE')} AS years_worked,
           COALESCE(s.total_sales, 0) AS total_sales
    FROM humanresources.employee e
    LEFT JOIN employee_sales s ON s.salespersonid = e.businessentityid
), buckets AS (
    SELECT *, CASE WHEN years_worked < 15 THEN 'Less than 15 Years'
                   WHEN years_worked <= 18 THEN 'Between 15 and 18 Years'
                   ELSE 'Greater than 18 Years' END AS experience,
              CASE WHEN years_worked < 15 THEN 1 WHEN years_worked <= 18 THEN 2 ELSE 3 END AS bucket
    FROM tenure
)
SELECT experience AS "Experience", SUM(total_sales) AS "TotalSales", COUNT(*) AS "NumberOfEmployees"
FROM buckets GROUP BY bucket, experience ORDER BY bucket;'''
    q['basic-9'] = f'''SELECT c.name AS "CategoryName", ROUND(AVG(1.0 * d.orderqty), 2) AS "AverageUnitsSold"
FROM sales.salesorderheader h
JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
{category_joins}
WHERE h.orderdate >= '2023-04-01' AND h.orderdate < '2023-06-01'
GROUP BY c.productcategoryid, c.name ORDER BY c.name;'''
    q['basic-10a'] = f'''WITH quantities AS (
    SELECT {month('h.orderdate')} AS order_month,
           SUM(CASE WHEN c.name = 'Clothing' THEN d.orderqty ELSE 0 END) AS clothing_qty,
           SUM(CASE WHEN c.name = 'Bikes' THEN d.orderqty ELSE 0 END) AS bikes_qty
    FROM sales.salesorderheader h
    JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
    {category_joins}
    WHERE h.orderdate >= '2023-01-01' AND h.orderdate < '2024-01-01'
      AND c.name IN ('Clothing', 'Bikes')
    GROUP BY {month('h.orderdate')}
)
SELECT 2023 AS "Year", order_month AS "Month", clothing_qty AS "ClothingSaleQTY", bikes_qty AS "BikesSaleQTY"
FROM quantities WHERE clothing_qty < bikes_qty ORDER BY order_month;'''
    q['basic-10b'] = f'''SELECT SUBSTR(p.name, 1, 10) AS "ProductNameBroken", pd.description AS "Description"
{desc_joins}
ORDER BY p.productid, mc.cultureid, pd.productdescriptionid;'''
    q['basic-11'] = f'''SELECT SUBSTR(p.name, 1, 10) AS "BrokenProductName", pd.description AS "Description",
       LENGTH(p.name) - LENGTH(SUBSTR(p.name, 1, 10)) AS "CharactersDeleted"
{desc_joins}
ORDER BY p.productid, mc.cultureid, pd.productdescriptionid;'''
    q['basic-12'] = f'''-- Employee age is measured on the order date, not today's date.
SELECT COALESCE(SUM(d.orderqty), 0) AS "TotalProductsSold"
FROM sales.salesorderheader h
JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
JOIN humanresources.employee e ON e.businessentityid = h.salespersonid
WHERE e.maritalstatus = 'M' AND {age('e.birthdate', 'h.orderdate')} BETWEEN 40 AND 50
  AND h.orderdate >= '2023-07-01' AND h.orderdate < '2023-10-01';'''
    q['basic-13'] = f'''WITH qualified AS (
    SELECT h.customerid
    FROM sales.salesorderheader h
    JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
    {category_joins}
    GROUP BY h.customerid
    HAVING COUNT(DISTINCT c.productcategoryid) = (SELECT COUNT(*) FROM production.productcategory)
)
SELECT COUNT(*) AS "CountOfCustomers" FROM qualified;'''
    def category_shares(start, end):
        return f'''WITH category_sales AS (
    SELECT c.productcategoryid, c.name, SUM(d.linetotal) AS revenue
    FROM sales.salesorderheader h
    JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
    {category_joins}
    WHERE h.orderdate >= '{start}' AND h.orderdate < '{end}'
    GROUP BY c.productcategoryid, c.name
), shares AS (
    SELECT *, 100.0 * revenue / NULLIF(SUM(revenue) OVER (), 0) AS pct FROM category_sales
)'''
    q['basic-14'] = category_shares('2024-06-01', '2024-07-01') + '''
-- Compute the denominator across ALL categories before selecting Bikes and Accessories.
SELECT name AS "Category", revenue AS "SalesTotal", ROUND(pct, 2) AS "PercentToTotal"
FROM shares WHERE name IN ('Bikes', 'Accessories') ORDER BY revenue DESC, name;'''
    q['basic-15'] = category_shares('2023-04-01', '2023-07-01') + '''
SELECT name AS "CategoryName", ROUND(pct, 2) AS "PercentageContribution"
FROM shares ORDER BY pct DESC, name;'''
    q['basic-16'] = f'''WITH ranges AS (
    SELECT c.productcategoryid, c.name, MAX(d.orderqty) AS maximum_qty, MIN(d.orderqty) AS minimum_qty
    FROM sales.salesorderheader h
    JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
    {category_joins}
    WHERE h.orderdate >= '2023-01-01' AND h.orderdate < '2024-01-01'
    GROUP BY c.productcategoryid, c.name
), ranked AS (
    SELECT *, DENSE_RANK() OVER (ORDER BY maximum_qty - minimum_qty DESC) AS position FROM ranges
)
SELECT name AS "ProductCategory", maximum_qty AS "MaximumProductsSold", minimum_qty AS "MinimumProductsSold",
       maximum_qty - minimum_qty AS "DifferenceBetweenMinAndMax"
FROM ranked WHERE position = 1 ORDER BY name;'''
    clothing = '''FROM sales.salesorderheader h
JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
JOIN production.product p ON p.productid = d.productid
JOIN production.productsubcategory sc ON sc.productsubcategoryid = p.productsubcategoryid
JOIN production.productcategory c ON c.productcategoryid = sc.productcategoryid'''
    jan = f"SELECT sc.productsubcategoryid, sc.name {clothing} WHERE c.name = 'Clothing' AND h.orderdate >= '2023-01-01' AND h.orderdate < '2023-02-01'"
    feb = f"SELECT sc.productsubcategoryid, sc.name {clothing} WHERE c.name = 'Clothing' AND h.orderdate >= '2024-02-01' AND h.orderdate < '2024-03-01'"
    alternative = f'''WITH january AS ({jan}), february AS ({feb})
SELECT DISTINCT j.name AS "SubCategoryName" FROM january j
WHERE EXISTS (SELECT 1 FROM february f WHERE f.productsubcategoryid = j.productsubcategoryid)
ORDER BY "SubCategoryName";'''
    q['basic-17'] = f'''-- Version 1: INTERSECT
WITH common_subcategories AS (
    {jan}
    INTERSECT
    {feb}
)
SELECT name AS "SubCategoryName" FROM common_subcategories ORDER BY name;

/* Version 2: without INTERSECT (replace the query above with this to run it):
{alternative}
*/'''
    q['basic-18'] = f'''-- Interpret average sales as average sales-order LineTotal per product.
WITH averages AS (
    SELECT c.productcategoryid, c.name AS category_name, p.productid, p.name AS product_name,
           AVG(d.linetotal) AS average_sales
    FROM sales.salesorderheader h
    JOIN sales.salesorderdetail d ON d.salesorderid = h.salesorderid
    {category_joins}
    WHERE h.orderdate >= '2023-01-01' AND h.orderdate < '2024-01-01'
    GROUP BY c.productcategoryid, c.name, p.productid, p.name
), ranked AS (
    SELECT *, DENSE_RANK() OVER (PARTITION BY productcategoryid ORDER BY average_sales) AS position FROM averages
)
SELECT category_name AS "ProductCategory", product_name AS "Product", average_sales AS "MinimumAverageSales"
FROM ranked WHERE position = 1 ORDER BY category_name, product_name;'''
    q['intermediate-1'] = '''WITH customer_spending AS (
    SELECT customerid, SUM(subtotal) AS total_spent
    FROM sales.salesorderheader
    GROUP BY customerid
)
SELECT customerid AS "CustomerID", total_spent AS "TotalSpent"
FROM customer_spending
WHERE total_spent > 10000
ORDER BY total_spent DESC, customerid;'''
    q['intermediate-2'] = '''WITH ranked_products AS (
    SELECT productid, productsubcategoryid, name, listprice,
           DENSE_RANK() OVER (
               PARTITION BY productsubcategoryid ORDER BY listprice DESC
           ) AS price_rank
    FROM production.product
    WHERE productsubcategoryid IS NOT NULL
)
SELECT productsubcategoryid AS "ProductSubcategoryID", name AS "ProductName",
       listprice AS "ListPrice", price_rank AS "RankInSubcategory"
FROM ranked_products
WHERE price_rank <= 3
ORDER BY productsubcategoryid, price_rank, productid;'''
    q['intermediate-3'] = '''SELECT customerid AS "CustomerID", salesorderid AS "SalesOrderID",
       orderdate AS "OrderDate", subtotal AS "OrderAmount",
       LAG(subtotal) OVER (
           PARTITION BY customerid ORDER BY orderdate, salesorderid
       ) AS "PreviousOrderAmount"
FROM sales.salesorderheader
ORDER BY customerid, orderdate, salesorderid;'''
    q['intermediate-4'] = '''WITH stock AS (
    SELECT productid, SUM(quantity) AS total_stock
    FROM production.productinventory
    GROUP BY productid
)
SELECT p.productid AS "ProductID", p.name AS "ProductName", s.total_stock AS "TotalStock"
FROM stock s
JOIN production.product p ON p.productid = s.productid
ORDER BY s.total_stock DESC, p.productid;'''
    q['intermediate-5'] = '''SELECT businessentityid AS "EmployeeID", hiredate AS "HireDate",
       vacationhours AS "VacationHours",
       SUM(vacationhours) OVER (
           ORDER BY hiredate, businessentityid
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
       ) AS "RunningVacationHours"
FROM humanresources.employee
WHERE currentflag
ORDER BY hiredate, businessentityid;'''
    q['intermediate-6'] = '''SELECT customerid AS "CustomerID", salesorderid AS "SalesOrderID",
       subtotal AS "OrderAmount",
       AVG(subtotal) OVER (PARTITION BY customerid) AS "AverageCustomerOrderAmount"
FROM sales.salesorderheader
ORDER BY customerid, salesorderid;'''
    q['business-1'] = '''SELECT CASE WHEN unitpricediscount > 0 THEN 'Discounted' ELSE 'Full Price' END AS "PricingTier",
       COUNT(*) AS "OrderLineCount", SUM(linetotal) AS "TotalSales"
FROM sales.salesorderdetail
GROUP BY CASE WHEN unitpricediscount > 0 THEN 'Discounted' ELSE 'Full Price' END
ORDER BY "PricingTier";'''
    q['business-2'] = '''SELECT customerid AS "CustomerID", COUNT(*) AS "TotalOrders", SUM(subtotal) AS "TotalSpent"
FROM sales.salesorderheader
GROUP BY customerid
ORDER BY "TotalSpent" DESC, customerid
LIMIT 10;'''
    q['business-3'] = '''SELECT customerid AS "CustomerID", COUNT(*) AS "OrderCount"
FROM sales.salesorderheader
GROUP BY customerid
HAVING COUNT(*) > 1
ORDER BY "OrderCount" DESC, customerid;'''
    q['business-4'] = '''SELECT salespersonid AS "SalesPersonID", SUM(subtotal) AS "TotalSales"
FROM sales.salesorderheader
WHERE salespersonid IS NOT NULL
GROUP BY salespersonid
ORDER BY "TotalSales" DESC, salespersonid;'''
    q['business-5'] = '''SELECT v.name AS "VendorName", COUNT(*) AS "PurchaseOrderCount"
FROM purchasing.purchaseorderheader h
JOIN purchasing.vendor v ON v.businessentityid = h.vendorid
GROUP BY v.businessentityid, v.name
ORDER BY "PurchaseOrderCount" DESC, v.name, v.businessentityid;'''
    q['business-6'] = '''SELECT CASE WHEN onlineorderflag THEN 'Online' ELSE 'Reseller' END AS "SalesChannel",
       COUNT(*) AS "OrderCount", SUM(subtotal) AS "TotalSales"
FROM sales.salesorderheader
GROUP BY CASE WHEN onlineorderflag THEN 'Online' ELSE 'Reseller' END
ORDER BY "SalesChannel";'''
    q['business-7'] = f'''SELECT {year('orderdate')} AS "OrderYear", {month('orderdate')} AS "OrderMonth",
       COUNT(*) AS "OrderCount", SUM(subtotal) AS "TotalSales"
FROM sales.salesorderheader
GROUP BY {year('orderdate')}, {month('orderdate')}
ORDER BY "OrderYear", "OrderMonth";'''
    q['business-8'] = '''SELECT s.name AS "ScrapReason", SUM(w.scrappedqty) AS "TotalScrappedUnits"
FROM production.workorder w
JOIN production.scrapreason s ON s.scrapreasonid = w.scrapreasonid
WHERE w.scrappedqty > 0 AND w.scrapreasonid IS NOT NULL
GROUP BY s.scrapreasonid, s.name
ORDER BY "TotalScrappedUnits" DESC, s.name, s.scrapreasonid;'''
    return q


SOLUTION_REVISIONS = {f'{group}-{number}': 2 for group, count in (('intermediate', 6), ('business', 8)) for number in range(1, count + 1)}

BASIC_DATE_QUESTIONS = ('basic-2', 'basic-9', 'basic-10a', 'basic-12', 'basic-14', 'basic-15', 'basic-16', 'basic-17', 'basic-18')
SOLUTION_REVISIONS.update({key: 2 for key in BASIC_DATE_QUESTIONS})

POSTGRES_SOLUTIONS = build_solutions('postgres')
SQLITE_SOLUTIONS = build_solutions('sqlite')


def starting_query(question, backend):
    solutions = SQLITE_SOLUTIONS if backend == 'sqlite' else POSTGRES_SOLUTIONS
    return solutions.get(question.id, question.sql)
