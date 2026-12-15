-- Read-only queries used by the SCD2 validation report. PostgreSQL.

SELECT count(*) AS fact_rows,count(DISTINCT order_id) AS orders,
 count(DISTINCT c.customer_id) AS customers_with_sales,COALESCE(sum(f.order_qty),0) AS units,
 COALESCE(sum(f.line_total),0) AS revenue,COALESCE(sum(f.order_qty*f.standard_cost),0) AS cost,
 COALESCE(sum(f.net_profit),0) AS gross_profit,
 (SELECT count(*) FROM star.dimcustomer) AS customer_versions,
 (SELECT count(DISTINCT customer_id) FROM star.dimcustomer) AS distinct_customers
 FROM star.factinternetsales f JOIN star.dimcustomer c USING(customer_sk);

SELECT c.state_province,t.territory_name,d.year,d.quarter,p.category,
 count(*) AS sales_lines,sum(f.order_qty) AS units,sum(f.line_total) AS revenue,
 sum(f.order_qty*f.standard_cost) AS cost,sum(f.net_profit) AS gross_profit
 FROM star.factinternetsales f JOIN star.dimcustomer c USING(customer_sk)
 JOIN star.dimterritory t USING(territory_sk) JOIN star.dimdate d ON d.date_sk=f.order_date_sk
 JOIN star.dimproduct p USING(product_sk)
 GROUP BY c.state_province,t.territory_name,d.year,d.quarter,p.category
 ORDER BY c.state_province,t.territory_name,d.year,d.quarter,p.category;

SELECT c.customer_id,c.full_name,c.state_province,d.year,d.quarter,p.category,
 count(*) AS sales_lines,sum(f.order_qty) AS units,sum(f.line_total) AS revenue,
 sum(f.order_qty*f.standard_cost) AS cost,sum(f.net_profit) AS gross_profit
 FROM star.factinternetsales f JOIN star.dimcustomer c USING(customer_sk)
 JOIN star.dimdate d ON d.date_sk=f.order_date_sk JOIN star.dimproduct p USING(product_sk)
 WHERE c.customer_id=ANY(ARRAY[11015,11016,30129,30130])
 GROUP BY c.customer_id,c.full_name,c.state_province,d.year,d.quarter,p.category
 ORDER BY c.customer_id,d.year,d.quarter,c.state_province,p.category;
