"""Exercise the same workflow against snapshot copies and an opt-in isolated PostgreSQL DB."""
from contextlib import contextmanager
import os
from decimal import Decimal
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from streamlit.testing.v1 import AppTest

import data_pipeline as pipeline
from query_runner import ROOT, SCHEMAS, connection_settings, open_sqlite


class WorkflowChecks:
    def test_full_partial_fake_history_truncate(self):
        initial = pipeline.load_star('full', **self.options)
        n = initial['tables']['factinternetsales']
        self.assertGreater(n, 60000)
        with self.db() as db:
            self.assertEqual(n, db.execute('''SELECT count(*) FROM sales.salesorderheader h
                JOIN sales.salesorderdetail d ON d.salesorderid=h.salesorderid
                WHERE h.onlineorderflag=''' + ('true' if self.backend == 'postgres' else '1')).fetchone()[0])
            self.assertEqual(0, db.execute('''SELECT count(*) FROM star.factinternetsales f
                LEFT JOIN star.dimcustomer c ON c.customer_sk=f.customer_sk
                LEFT JOIN star.dimproduct p ON p.product_sk=f.product_sk
                WHERE c.customer_sk IS NULL OR p.product_sk IS NULL''').fetchone()[0])
        again = pipeline.load_star('partial', **self.options)
        self.assertEqual(again['inserted'], 0)
        self.assertEqual(again['tables'], initial['tables'])
        pipeline.generate_fake_data(2, seed=11, order_date='2026-12-07', **self.options)
        partial = pipeline.load_star('partial', start_date='2026-12-07', end_date='2026-12-07', **self.options)
        self.assertEqual(partial['inserted'], 2)
        self.assertEqual(partial['tables']['factinternetsales'], n+2)
        with self.db() as db:
            customer = db.execute('SELECT max(customerid) FROM sales.customer').fetchone()[0]
            old_fact = db.execute('SELECT customer_sk,standard_cost FROM star.factinternetsales WHERE order_id=(SELECT max(salesorderid) FROM sales.salesorderheader)').fetchone()
            db.execute("UPDATE person.person SET lastname='Changed' WHERE businessentityid=(SELECT personid FROM sales.customer WHERE customerid=?)", (customer,))
            db.execute('UPDATE production.product SET standardcost=standardcost+1000')
        changed = pipeline.load_star('partial', start_date='2026-12-07', **self.options)
        self.assertEqual(changed['inserted'], 0)
        self.assertEqual(changed['customer_versions_added'], 1)
        with self.db() as db:
            versions = db.rows('SELECT * FROM star.dimcustomer WHERE customer_id=? ORDER BY effective_date', (customer,))
            self.assertEqual(len(versions), 2)
            self.assertEqual(versions[0]['end_date'], versions[1]['effective_date'])
            self.assertEqual(sum(v['is_current'] for v in versions), 1)
            self.assertEqual(old_fact, db.execute('SELECT customer_sk,standard_cost FROM star.factinternetsales WHERE order_id=(SELECT max(salesorderid) FROM sales.salesorderheader)').fetchone())
            source_count = db.execute('SELECT count(*) FROM sales.salesorderheader').fetchone()[0]
        removed = pipeline.truncate_star(**self.options)
        self.assertEqual(removed['factinternetsales'], n+2)
        with self.db() as db:
            self.assertTrue(all(v == 0 for v in pipeline.star_counts(db).values()))
            self.assertEqual(source_count, db.execute('SELECT count(*) FROM sales.salesorderheader').fetchone()[0])
        self.assertEqual(pipeline.load_star('partial', start_date='2026-12-07', **self.options)['tables']['factinternetsales'], 2)
        self.assertEqual(pipeline.load_star('full', **self.options)['tables']['factinternetsales'], n+2)

    def test_rollback_and_validation(self):
        with self.db() as db:
            before = db.execute('SELECT count(*) FROM person.businessentity').fetchone()[0]
        execute = pipeline.Database.execute

        def fail(db, statement, params=()):
            if statement.startswith('INSERT INTO sales.salesorderdetail'):
                raise ValueError('Injected failure')
            return execute(db, statement, params)
        with patch.object(pipeline.Database, 'execute', fail):
            with self.assertRaisesRegex(ValueError, 'Injected'):
                pipeline.generate_fake_data(1, **self.options)
        with self.db() as db:
            self.assertEqual(before, db.execute('SELECT count(*) FROM person.businessentity').fetchone()[0])
        for count in [0, -1, 10001, True, 1.5]:
            with self.assertRaises(ValueError):
                pipeline.generate_fake_data(count, **self.options)
        for mode, dates in [('bad', {}), ('full', {'start_date':'2020-01-01'}),
                            ('partial', {'start_date':'2026-12-07', 'end_date':'2020-01-01'})]:
            with self.assertRaises(ValueError):
                pipeline.load_star(mode, **dates, **self.options)

    def test_dated_customer_moves_and_sale_margins(self):
        from customer_scenarios import change_customer_address, make_customer_sale, update_product_pricing
        from data_management import history_report_sql
        customer = pipeline.generate_fake_data(1,create_orders=False,state_code='CA',**self.options)['customer_ids'][0]
        product = 771
        update_product_pricing(product,standard_cost=60,list_price=100,**self.options)
        first = make_customer_sale(customer,product,order_date='2026-02-01',quantity=2,discount='.1',**self.options)
        pipeline.load_star('partial',start_date='2026-01-01',**self.options)
        with self.db() as db:
            original = db.rows('SELECT * FROM star.factinternetsales WHERE order_id=?',(first['order_id'],))[0]
            address = db.execute('SELECT billtoaddressid FROM sales.salesorderheader WHERE salesorderid=?',(first['order_id'],)).fetchone()[0]
            shared = db.rows('SELECT * FROM person.address WHERE addressid=?',(address,))[0]
        change_customer_address(customer,effective_date='2026-07-01',state_code='TX',city='Austin',
                                address_line='100 Test Street',postal_code='78701',**self.options)
        update_product_pricing(product,standard_cost=70,list_price=120,**self.options)
        second = make_customer_sale(customer,product,order_date='2026-07-01',quantity=2,discount='.2',**self.options)
        for operation in [lambda: pipeline.load_star('partial',start_date='2026-01-01',**self.options),
                          lambda: pipeline.load_star('partial',start_date='2026-01-01',**self.options),
                          lambda: pipeline.load_star('full',**self.options)]:
            operation()
            with self.db() as db:
                rows = db.rows(history_report_sql(customer))
                self.assertEqual(len(rows),2)
                self.assertEqual([r['state_province'] for r in rows],['California','Texas'])
                self.assertEqual([r['quarter'] for r in rows],[1,3])
                self.assertEqual([Decimal(str(r['revenue'])) for r in rows],[Decimal(180),Decimal(192)])
                self.assertEqual([Decimal(str(r['gross_profit'])) for r in rows],[Decimal(60),Decimal(52)])
                self.assertEqual([Decimal(str(r['discount_amount'])) for r in rows],[Decimal(20),Decimal(48)])
                self.assertEqual(db.rows('SELECT * FROM person.address WHERE addressid=?',(address,))[0],shared)
                self.assertEqual(db.execute('SELECT billtoaddressid FROM sales.salesorderheader WHERE salesorderid=?',(first['order_id'],)).fetchone()[0],address)
                versions=db.rows('SELECT * FROM star.dimcustomer WHERE customer_id=? ORDER BY effective_date',(customer,))
                self.assertEqual(len(versions),2)
                self.assertEqual(versions[0]['end_date'],versions[1]['effective_date'])
                self.assertEqual(sum(r['is_current'] for r in versions),1)
        # Source history survives truncation; no observation-time dependency between steps.
        pipeline.truncate_star(**self.options)
        pipeline.load_star('partial',start_date='2026-01-01',**self.options)
        with self.db() as db:
            self.assertEqual(len(db.rows(history_report_sql(customer))),2)
        # A later product update cannot change recorded scenario costs on a full rebuild.
        update_product_pricing(product,standard_cost=900,list_price=1200,**self.options)
        pipeline.load_star('full',**self.options)
        with self.db() as db:
            self.assertEqual([Decimal(str(r['gross_profit'])) for r in db.rows(history_report_sql(customer))],
                             [Decimal(60),Decimal(52)])
        # Backdated sales resolve their historical address; moves cannot rewrite existing sales.
        late = make_customer_sale(customer,product,order_date='2026-03-01',**self.options)
        self.assertEqual(late['state_province'],'California')
        for invalid in ['2026-02-01','2026-07-01']:
            with self.assertRaises(ValueError):
                change_customer_address(customer,effective_date=invalid,state_code='TX',city='Austin',
                                        address_line='Test',postal_code='78701',**self.options)
        with self.assertRaises(ValueError):
            make_customer_sale(customer,product,order_date='2026-08-01',discount='1.1',**self.options)
        with self.assertRaises(ValueError):
            update_product_pricing(product,standard_cost='NaN',list_price=1,**self.options)

    def test_reset_restores_original_source_tables_and_data(self):
        from database_reset import reset_adventureworks
        pipeline.generate_fake_data(1,**self.options)
        pipeline.load_star('partial',start_date='2026-01-01',**self.options)
        with self.db() as db:
            db.execute('ALTER TABLE production.product ADD COLUMN custom_note TEXT')
            db.execute("UPDATE production.product SET name='Changed product',standardcost=900 WHERE productid=771")
            db.execute('CREATE TABLE sales.custom_test_table (id INTEGER)')
            db.execute('DROP TABLE production.productreview' + (' CASCADE' if self.backend=='postgres' else ''))
        result=reset_adventureworks(**self.options)
        self.assertEqual(result['tables'],69)
        self.assertEqual(result['rows'],759240)
        with self.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sales.salesorderheader').fetchone()[0],31465)
            self.assertEqual(db.execute('SELECT count(*) FROM sales.customer').fetchone()[0],19820)
            self.assertEqual(db.execute('SELECT count(*) FROM production.productreview').fetchone()[0],4)
            self.assertNotEqual(db.execute('SELECT name FROM production.product WHERE productid=771').fetchone()[0],'Changed product')
            if self.backend=='postgres':
                names=db.execute("SELECT tablename FROM pg_tables WHERE schemaname='sales'").fetchall()
                self.assertNotIn(('custom_test_table',),names)
                self.assertNotIn(('customeraddresshistory',),names)
                self.assertIsNone(db.execute("SELECT to_regclass('star.factinternetsales')").fetchone()[0])
            else:
                names=db.execute("SELECT name FROM sales.sqlite_master WHERE type='table'").fetchall()
                self.assertNotIn(('custom_test_table',),names)
                self.assertNotIn(('customeraddresshistory',),names)
                self.assertEqual(db.execute("SELECT count(*) FROM star.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone()[0],0)
        # Management still works after a reset, and sequence defaults cannot collide.
        created=pipeline.generate_fake_data(1,**self.options)
        self.assertTrue(created['customer_ids'])

    def test_reset_rolls_back_when_validation_fails(self):
        from database_reset import reset_adventureworks
        pipeline.generate_fake_data(1,**self.options)
        with self.db() as db:
            db.execute('CREATE TABLE sales.keep_on_failure (id INTEGER)')
            db.execute('INSERT INTO sales.keep_on_failure VALUES (42)')
            before=db.execute('SELECT count(*) FROM sales.customer').fetchone()[0]
        with patch('database_reset._validate_restored',side_effect=ValueError('Injected validation failure')):
            with self.assertRaisesRegex(ValueError,'Injected'):
                reset_adventureworks(**self.options)
        with self.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sales.customer').fetchone()[0],before)
            self.assertEqual(db.execute('SELECT id FROM sales.keep_on_failure').fetchone()[0],42)

    @contextmanager
    def db(self):
        with pipeline.managed_database(**self.options) as db:
            yield db


class SQLitePipelineTests(WorkflowChecks, unittest.TestCase):
    backend = 'sqlite'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        for schema in SCHEMAS:
            shutil.copyfile(ROOT / 'sqlite' / f'{schema}.sqlite3', self.directory / f'{schema}.sqlite3')
        self.options = dict(backend=self.backend, directory=self.directory)

    def test_readonly_star_queries(self):
        pipeline.load_star('partial', start_date='2026-12-07', **self.options)
        db = open_sqlite(self.directory)
        try:
            self.assertEqual(db.execute('SELECT count(*) FROM star.factinternetsales').fetchone()[0], 0)
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute('DELETE FROM star.dimproduct')
        finally:
            db.close()

    def test_full_load_failure_preserves_previous_star(self):
        pipeline.load_star('partial', start_date='2026-12-07', **self.options)
        with self.db() as db:
            before = pipeline.star_counts(db)
        with patch.object(pipeline.Database, 'upsert', side_effect=ValueError('Injected')):
            with self.assertRaises(ValueError):
                pipeline.load_star('full', **self.options)
        with self.db() as db:
            self.assertEqual(before, pipeline.star_counts(db))


@unittest.skipUnless(os.environ.get('AW_TEST_POSTGRES') == '1', 'Set AW_TEST_POSTGRES=1 for isolated PostgreSQL integration')
class PostgresPipelineTests(WorkflowChecks, unittest.TestCase):
    backend = 'postgres'

    def setUp(self):
        settings = connection_settings()
        settings['options'] = '-c default_transaction_read_only=off'
        name = 'aw_pipeline_test_' + uuid4().hex[:12]
        admin = {**settings, 'dbname':'postgres'}
        with psycopg.connect(**admin, autocommit=True) as db:
            db.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        def drop():
            with psycopg.connect(**admin, autocommit=True) as db:
                db.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
        self.addCleanup(drop)
        env = {**os.environ, 'PGPASSWORD':settings['password']}
        flags = ['-h', settings['host'], '-p', str(settings['port']), '-U', settings['user']]
        with tempfile.TemporaryFile() as dump:
            subprocess.run(['pg_dump', *flags, '-Fc', settings['dbname']], env=env, stdout=dump, check=True)
            dump.seek(0)
            subprocess.run(['pg_restore', *flags, '-d', name, '--exit-on-error'], env=env, stdin=dump, check=True, capture_output=True)
        override = patch('data_pipeline.connection_settings', return_value={**settings, 'dbname':name})
        override.start()
        self.addCleanup(override.stop)
        self.options = dict(backend='postgres')


class ManagementUITests(unittest.TestCase):
    def setUp(self):
        self.config=patch.dict(os.environ,{'DB_BACKEND':'sqlite'})
        self.config.start()
        self.addCleanup(self.config.stop)
        self.customers=[]
        self.states=[dict(stateprovinceid=9,state_code='CA',country_code='US',name='California',city='Los Angeles',postalcode='90001'),
                     dict(stateprovinceid=79,state_code='TX',country_code='US',name='Texas',city='Austin',postalcode='78701')]
        self.products=[dict(productid=771,name='Mountain Bike',listprice=100,standardcost=60,category='Bikes')]
        self.choices=patch('data_management.load_choices',side_effect=lambda backend:
            dict(customers=list(self.customers),products=self.products,states=self.states))
        self.choices.start()
        self.addCleanup(self.choices.stop)

    def page(self):
        return AppTest.from_string('from data_management import render_data_management\nrender_data_management()').run()

    def existing_customer(self):
        self.customers=[dict(customerid=999,full_name='Alex Smith',city='Los Angeles',state_province='California',last_sale=None)]

    def test_customer_sale_move_and_backend_selection(self):
        from datetime import date
        page=self.page()
        self.assertFalse(page.exception)
        self.assertTrue(page.selectbox(key='management_customer_sqlite').disabled)
        self.assertFalse(any(x.label=='Customer ID for sale' for x in page.number_input))
        def create(*args,**kwargs):
            self.existing_customer()
            return dict(customer_ids=[999])
        with patch('data_management.generate_fake_data',side_effect=create) as generate:
            next(b for b in page.button if b.label=='Create customers').click().run()
            self.assertEqual(generate.call_args.args,(1,))
            self.assertEqual(generate.call_args.kwargs['state_code'],'CA')
            self.assertFalse(generate.call_args.kwargs['create_orders'])
        self.assertEqual(page.selectbox(key='management_customer_sqlite').value,999)
        page.radio(key='management_step_sqlite').set_value('Record a sale').run()
        self.assertFalse(page.exception)
        with patch('data_management.make_customer_sale',return_value={'order_id':1}) as sale:
            next(b for b in page.button if b.label=='Record sale').click().run()
            self.assertEqual(sale.call_args.args,(999,771))
            self.assertEqual(sale.call_args.kwargs['order_date'],date(date.today().year,2,1))
        page.radio(key='management_step_sqlite').set_value('Move customer').run()
        self.assertEqual(page.selectbox(key='destination_state_sqlite').value,79)
        with patch('data_management.change_customer_address',return_value={'state_province':'Texas'}) as move:
            next(b for b in page.button if b.label=='Move customer').click().run()
            self.assertEqual(move.call_args.args,(999,))
            self.assertEqual(move.call_args.kwargs['state_code'],'TX')
        page.radio(key='management_step_sqlite').set_value('Record a sale').run()
        with patch('data_management.make_customer_sale',return_value={'order_id':2}) as sale:
            next(b for b in page.button if b.label=='Record sale').click().run()
            self.assertEqual(sale.call_args.kwargs['order_date'],date(date.today().year,8,1))
        self.customers=[]
        page.selectbox(key='management_backend').set_value('postgres').run()
        self.assertIsNone(page.selectbox(key='management_customer_postgres').value)
        self.assertFalse(page.exception)

    def test_load_report_and_truncate_confirmation(self):
        from types import SimpleNamespace
        import pandas as pd
        self.existing_customer()
        page=self.page()
        page.radio(key='management_step_sqlite').set_value('Load & compare').run()
        with patch('data_management.load_star',return_value={'inserted':2}) as load, patch('data_management.run_query',return_value=SimpleNamespace(data=pd.DataFrame())):
            next(b for b in page.button if b.label=='Load and show report').click().run()
            load.assert_called_once_with('partial',backend='sqlite',start_date=None,end_date=None)
        with patch('data_management.truncate_star',return_value={}) as truncate:
            next(b for b in page.button if b.label=='Empty star tables').click().run()
            truncate.assert_not_called()
            self.assertTrue(page.error)
            page.checkbox(key='confirm_star_truncate_sqlite').check()
            next(b for b in page.button if b.label=='Empty star tables').click().run()
            truncate.assert_called_once_with(backend='sqlite')
            self.assertNotIn('history_report_sqlite_999',page.session_state)
        self.assertFalse(page.exception)

    def test_connection_error_and_retry(self):
        with patch('data_management.load_choices',side_effect=ValueError('Data unavailable')):
            page=self.page()
            self.assertTrue(page.error)
            self.assertFalse(page.exception)
        next(b for b in page.button if b.label=='Refresh customers and products').click().run()
        self.assertFalse(page.error)
        self.assertFalse(page.exception)

    def test_loading_is_available_before_creating_customers(self):
        page=self.page()
        page.radio(key='management_step_sqlite').set_value('Load & compare').run()
        with patch('data_management.load_star',return_value={'inserted':1}) as load:
            next(b for b in page.button if b.label=='Load star schema').click().run()
            load.assert_called_once_with('partial',backend='sqlite',start_date=None,end_date=None)
        self.assertTrue(any(b.label=='Empty star tables' for b in page.button))
        self.assertFalse(page.exception)

    def test_report_error_remains_visible_after_successful_load(self):
        self.existing_customer()
        page=self.page()
        page.radio(key='management_step_sqlite').set_value('Load & compare').run()
        with patch('data_management.load_star',return_value={'inserted':2}), patch('data_management.run_query',side_effect=ValueError('Report unavailable')):
            next(b for b in page.button if b.label=='Load and show report').click().run()
        self.assertTrue(any(e.value=='Report unavailable' for e in page.error))
        self.assertFalse(page.exception)

    def test_reset_requires_confirmation_and_clears_backend_state(self):
        self.existing_customer()
        page=self.page()
        page.session_state['history_report_sqlite_999']='old report'
        page.radio(key='management_section_sqlite').set_value('Reset AdventureWorks').run()
        def reset(**kwargs):
            self.customers=[]
            return dict(tables=69,rows=759240)
        with patch('data_management.reset_adventureworks',side_effect=reset) as operation:
            next(b for b in page.button if b.label=='Reset SQLite to original AdventureWorks').click().run()
            operation.assert_not_called()
            self.assertTrue(page.error)
            page.checkbox(key='confirm_source_reset_sqlite').check()
            next(b for b in page.button if b.label=='Reset SQLite to original AdventureWorks').click().run()
            operation.assert_called_once_with(backend='sqlite')
        self.assertNotIn('history_report_sqlite_999',page.session_state)
        self.assertIsNone(page.selectbox(key='management_customer_sqlite').value)
        self.assertFalse(page.exception)

    def test_reset_is_available_when_source_tables_are_missing(self):
        with patch('data_management.load_choices',side_effect=ValueError('Missing source table')):
            page=self.page()
            page.radio(key='management_section_sqlite').set_value('Reset AdventureWorks').run()
        self.assertTrue(any(b.label=='Reset SQLite to original AdventureWorks' for b in page.button))
        self.assertFalse(page.exception)
