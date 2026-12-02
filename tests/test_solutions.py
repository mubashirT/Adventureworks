"""Check every solution and use counterexamples to test its business semantics."""
import json
import os
import re
import sqlite3
import unittest
from unittest.mock import patch

from questions import BASIC_SQL_QUESTIONS, INTERMEDIATE_SQL_QUESTIONS, BUSINESS_QUESTIONS
from query_runner import ROOT, SCHEMAS, run_query
from solutions import BASIC_DATE_QUESTIONS, POSTGRES_SOLUTIONS, SQLITE_SOLUTIONS

EXERCISES = (*BASIC_SQL_QUESTIONS, *INTERMEDIATE_SQL_QUESTIONS, *BUSINESS_QUESTIONS)


class SolutionExecutionTests(unittest.TestCase):
    def check_backend(self, backend):
        solutions = SQLITE_SOLUTIONS if backend == 'sqlite' else POSTGRES_SOLUTIONS
        self.assertEqual(set(solutions), {q.id for q in EXERCISES})
        self.assertEqual(len(solutions), 34)
        with patch.dict(os.environ, {'DB_BACKEND': backend}):
            for question in EXERCISES:
                with self.subTest(backend=backend, question=question.id):
                    result = run_query(solutions[question.id])
                    self.assertTrue(len(result.data.columns))
                    if question.id.startswith(('intermediate-', 'business-')) or question.id in BASIC_DATE_QUESTIONS:
                        self.assertFalse(result.data.empty)
                    if question.id == 'basic-12':
                        self.assertGreater(result.data.iloc[0]['TotalProductsSold'], 0)
                    if question.expected_columns:
                        self.assertEqual(list(result.data.columns), [c.split(' (')[0] for c in question.expected_columns])
            alternative = re.search(r'/\* Version 2:.*?\n(.*?)\n\*/', solutions['basic-17'], re.S)[1]
            self.assertFalse(run_query(alternative).data.empty)

    def test_every_sqlite_solution(self):
        self.check_backend('sqlite')

    @unittest.skipUnless(os.environ.get('RUN_DB_TESTS') == '1', 'Set RUN_DB_TESTS=1 for PostgreSQL')
    def test_every_postgres_solution(self):
        self.check_backend('postgres')


class SolutionSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        for schema in SCHEMAS:
            self.db.execute(f"ATTACH DATABASE ':memory:' AS {schema}")
        catalog = json.loads((ROOT / 'docs/schema/catalog.json').read_text())
        for table in catalog['tables']:
            columns = []
            for c in table['columns']:
                kind = c['type'].lower()
                affinity = 'NUMERIC' if any(t in kind for t in ('int', 'numeric', 'boolean', 'flag')) else 'TEXT'
                columns.append('"'+c['name']+'" '+affinity)
            self.db.execute(f"CREATE TABLE {table['id']} ({','.join(columns)})")

    def add(self, table, **row):
        self.db.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' for _ in row)})", list(row.values()))

    def result(self, name):
        return [dict(row) for row in self.db.execute(SQLITE_SOLUTIONS[name])]

    def category(self, name, category, subcategory=None):
        subcategory = subcategory or category
        self.add('production.productcategory', productcategoryid=category, name=name)
        self.add('production.productsubcategory', productsubcategoryid=subcategory, productcategoryid=category, name=name)

    def test_price_rank_preserves_ties_and_excludes_uncategorized_products(self):
        for n, price in enumerate([10, 10, 8, 7, 6], 1):
            self.add('production.product', productid=n, name=f'P{n}', productsubcategoryid=1, listprice=price)
        self.add('production.product', productid=99, name='No category', listprice=999)
        rows = self.result('intermediate-2')
        self.assertEqual([r['RankInSubcategory'] for r in rows], [1, 1, 2, 3])

    def test_lag_uses_customer_partition_and_stable_same_date_order(self):
        for order, customer, amount in [(2,1,30),(1,1,10),(3,2,100)]:
            self.add('sales.salesorderheader', salesorderid=order, customerid=customer,
                     orderdate='2024-01-01', subtotal=amount)
        rows = self.result('intermediate-3')
        self.assertEqual([r['PreviousOrderAmount'] for r in rows], [None, 10, None])

    def test_repeat_customer_counts_same_date_orders(self):
        for number, customer in enumerate([1,1,1,2], 1):
            self.add('sales.salesorderheader', salesorderid=number, customerid=customer, orderdate='2024-01-01')
        self.assertEqual(self.result('business-3'), [{'CustomerID':1, 'OrderCount':3}])

    def test_vendor_order_count_is_not_inflated_by_details(self):
        self.add('purchasing.vendor', businessentityid=1, name='Vendor')
        for number in range(1, 4):
            self.add('purchasing.purchaseorderheader', purchaseorderid=number, vendorid=1)
            for _ in range(2):
                self.add('purchasing.purchaseorderdetail', purchaseorderid=number, orderqty=10)
        self.assertEqual(self.result('business-5'), [{'VendorName':'Vendor', 'PurchaseOrderCount':3}])

    def test_scrap_sums_units_and_excludes_zero_or_missing_reasons(self):
        self.add('production.scrapreason', scrapreasonid=1, name='Damage')
        for n, (qty, reason) in enumerate([(2,1),(3,1),(0,1),(10,None)],1):
            self.add('production.workorder', workorderid=n, scrappedqty=qty, scrapreasonid=reason)
        self.assertEqual(self.result('business-8'), [{'ScrapReason':'Damage', 'TotalScrappedUnits':5}])

    def test_stock_cte_sums_locations_once(self):
        self.add('production.product', productid=1, name='Part')
        self.add('production.product', productid=2, name='No inventory')
        for qty in (2,3):
            self.add('production.productinventory', productid=1, quantity=qty)
        self.assertEqual(self.result('intermediate-4'), [{'ProductID':1, 'ProductName':'Part', 'TotalStock':5}])

    def test_vacation_running_total_has_stable_ties_and_current_filter(self):
        for employee, hours, current in [(2,20,1),(1,10,1),(3,100,0)]:
            self.add('humanresources.employee', businessentityid=employee, hiredate='2024-01-01',
                     vacationhours=hours, currentflag=current)
        self.assertEqual([r['RunningVacationHours'] for r in self.result('intermediate-5')], [10,30])

    def test_revenue_share_denominator_includes_unselected_categories(self):
        self.add('sales.salesorderheader', salesorderid=1, orderdate='2024-06-10', subtotal=100)
        for number, (name, revenue) in enumerate([('Bikes', 60), ('Accessories', 20), ('Clothing', 20)], 1):
            self.category(name, number)
            self.add('production.product', productid=number, productsubcategoryid=number)
            self.add('sales.salesorderdetail', salesorderid=1, productid=number, linetotal=revenue)
        rows = self.result('basic-14')
        self.assertEqual([r['PercentToTotal'] for r in rows], [60, 20])

    def test_any_excluded_reason_removes_whole_order_but_missing_reason_is_retained(self):
        for n, reason in enumerate(['Price', 'Quality', 'Manufacturer'], 1):
            self.add('sales.salesreason', salesreasonid=n, name=reason)
        for n in range(1, 5):
            self.add('sales.salesorderheader', salesorderid=n)
        for order, reason in [(1,1), (1,2), (2,3), (3,1)]:
            self.add('sales.salesorderheadersalesreason', salesorderid=order, salesreasonid=reason)
        self.assertEqual([r['SalesOrderID'] for r in self.result('basic-3')], [3, 4])

    def test_window_average_is_per_customer(self):
        for order, customer, amount in [(1,1,10),(2,1,30),(3,2,100)]:
            self.add('sales.salesorderheader', salesorderid=order, customerid=customer, subtotal=amount)
        self.assertEqual([r['AverageCustomerOrderAmount'] for r in self.result('intermediate-6')], [20,20,100])

    def test_spending_cte_uses_all_years_and_strict_threshold(self):
        for customer, amount in [(1,5000),(1,6000),(2,10000),(3,12000)]:
            self.add('sales.salesorderheader', customerid=customer, subtotal=amount)
        self.assertEqual([r['CustomerID'] for r in self.result('intermediate-1')], [3,1])

    def test_monthly_sales_keeps_years_separate(self):
        for date, amount in [('2023-01-01',10),('2024-01-01',20),('2024-01-02',30)]:
            self.add('sales.salesorderheader', orderdate=date, subtotal=amount)
        rows = self.result('business-7')
        self.assertEqual([(r['OrderYear'],r['OrderMonth'],r['OrderCount'],r['TotalSales']) for r in rows],
                         [(2023,1,1,10),(2024,1,2,50)])


if __name__ == '__main__':
    unittest.main()
