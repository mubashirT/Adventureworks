"""A guided Week 2 workspace for customer moves, sales, and historical reporting."""
from datetime import date, timedelta
from decimal import Decimal
import sqlite3

import psycopg
import pandas as pd
import streamlit as st

from data_pipeline import generate_fake_data, load_star, truncate_star
from customer_scenarios import change_customer_address, make_customer_sale, update_product_pricing
from query_runner import database_backend, run_query
from database_reset import reset_adventureworks

STEPS = ('Create customers', 'Record a sale', 'Move customer', 'Load & compare')


def load_choices(backend):
    """Read names and current values without opening management/write connections."""
    customers = run_query('''SELECT c.customerid,p.firstname || ' ' || p.lastname AS full_name,
        a.city,s.name AS state_province,
        (SELECT max(h.orderdate) FROM sales.salesorderheader h WHERE h.customerid=c.customerid) AS last_sale
        FROM sales.customer c JOIN person.person p ON p.businessentityid=c.personid
        LEFT JOIN person.address a ON a.addressid=(SELECT min(b.addressid)
            FROM person.businessentityaddress b WHERE b.businessentityid=c.personid)
        LEFT JOIN person.stateprovince s ON s.stateprovinceid=a.stateprovinceid
        WHERE c.accountnumber LIKE 'FAKE%' AND c.storeid IS NULL
        ORDER BY c.customerid DESC LIMIT 1000''', backend=backend).data.to_dict('records')
    products = run_query('''SELECT p.productid,p.name,p.listprice,p.standardcost,c.name AS category
        FROM production.product p LEFT JOIN production.productsubcategory s ON s.productsubcategoryid=p.productsubcategoryid
        LEFT JOIN production.productcategory c ON c.productcategoryid=s.productcategoryid
        WHERE EXISTS (SELECT 1 FROM sales.specialofferproduct x WHERE x.productid=p.productid)
        ORDER BY CASE WHEN s.name='Mountain Bikes' THEN 0 ELSE 1 END,p.name''', backend=backend).data.to_dict('records')
    states = run_query('''SELECT s.stateprovinceid,trim(s.stateprovincecode) AS state_code,
        s.countryregioncode AS country_code,s.name,
        a.city,a.postalcode FROM person.stateprovince s JOIN person.address a
        ON a.addressid=(SELECT min(x.addressid) FROM person.address x WHERE x.stateprovinceid=s.stateprovinceid)
        ORDER BY s.countryregioncode,s.name''', backend=backend).data.to_dict('records')
    for customer in customers:
        if pd.isna(customer['last_sale']):
            customer['last_sale'] = None
    return dict(customers=customers, products=products, states=states)


def _error(error):
    if isinstance(error, psycopg.OperationalError):
        st.error('Could not connect to PostgreSQL. Check the database service and connection settings, then retry.')
    elif isinstance(error, psycopg.Error):
        st.error(error.diag.message_primary or 'PostgreSQL could not complete this operation.')
    else:
        st.error(str(error))


def _run(operation, message, backend):
    try:
        with st.spinner('Saving changes…'):
            result = operation()
        st.session_state[f'management_result_{backend}'] = (message, result)
        return result
    except (ValueError, sqlite3.Error, psycopg.Error, OSError) as error:
        _error(error)


def _refresh(backend, customer_id=None):
    st.session_state.pop(f'management_choices_{backend}', None)
    # Apply selection before the widget is created on the next rerun.
    if customer_id is not None:
        st.session_state[f'pending_customer_{backend}'] = customer_id
    st.rerun()


def _state_picker(label, states, backend, default_code, purpose):
    key = f'{purpose}_{backend}'
    choices = {int(s['stateprovinceid']): s for s in states}
    if key not in st.session_state:
        st.session_state[key] = next((k for k,s in choices.items()
            if s['state_code'] == default_code and s['country_code'] == 'US'), next(iter(choices)))
    selected = st.selectbox(label, list(choices), key=key,
                           format_func=lambda k: f"{choices[k]['name']} ({choices[k]['country_code']})")
    return choices[selected]


def render_data_management():
    st.header('Data management')
    st.write('Create a customer in California, record a sale, move them to Texas, and compare the sales before and after the move.')
    backend = st.selectbox('Database', ['sqlite', 'postgres'],
        index=0 if database_backend() == 'sqlite' else 1,
        format_func=lambda value: 'PostgreSQL' if value == 'postgres' else 'SQLite', key='management_backend')
    st.caption('Changes apply to the selected database. PostgreSQL and SQLite keep separate data.')
    if st.session_state.pop(f'reset_finished_{backend}',False):
        for key in list(st.session_state):
            if backend in key.split('_') and key!=f'management_result_{backend}':
                del st.session_state[key]
    saved = st.session_state.get(f'management_result_{backend}')
    if saved:
        st.success(saved[0])
        if 'revenue' in saved[1]:
            st.caption(f"{saved[1]['state_province']} · {saved[1]['order_date']} · Revenue {saved[1]['revenue']} · Gross profit {saved[1]['gross_profit']}")
        elif 'inserted' in saved[1]:
            st.caption(f"Added {saved[1]['inserted']:,} sales lines · Updated {saved[1].get('updated',0):,} existing sales lines")
    section=st.radio('Data management section',['Customer experiments','Reset AdventureWorks'],
                     horizontal=True,key=f'management_section_{backend}')
    if section=='Reset AdventureWorks':
        _reset_source(backend)
        return
    cache_key = f'management_choices_{backend}'
    if st.button('Refresh customers and products', key='refresh_management'):
        st.session_state.pop(cache_key, None)
    if cache_key not in st.session_state:
        try:
            with st.spinner('Getting customers and products…'):
                st.session_state[cache_key] = load_choices(backend)
        except (ValueError, sqlite3.Error, psycopg.Error, OSError) as error:
            _error(error)
            return
    choices = st.session_state[cache_key]
    if not choices['states'] or not choices['products']:
        st.info('The source database needs addresses and saleable products before you can use this workspace.')
        return
    customers = {int(c['customerid']): c for c in choices['customers']}
    selection_key = f'management_customer_{backend}'
    pending = st.session_state.pop(f'pending_customer_{backend}', None)
    if pending in customers:
        st.session_state[selection_key] = pending
    if st.session_state.get(selection_key) not in customers:
        st.session_state.pop(selection_key, None)
    customer_id = st.selectbox('Customer', list(customers), key=selection_key,
        format_func=lambda key: f"{customers[key]['full_name']} · {customers[key]['city'] or 'No city'} · {customers[key]['state_province'] or 'No state'} · #{key}",
        placeholder='Create your first customer below', disabled=not customers)
    customer = customers.get(customer_id)
    if customer:
        st.caption(f"All sales, moves and reports below use {customer['full_name']}. Showing the latest 1,000 fake customers.")
    step = st.radio('Choose a step', STEPS, horizontal=True, key=f'management_step_{backend}',
                    format_func=lambda value: f'{STEPS.index(value)+1}. {value}')
    if step == STEPS[0]:
        _create_customers(backend, choices['states'])
    elif customer is None and step in (STEPS[1], STEPS[2]):
        st.info('Start with “1. Create customers”, then choose a customer to continue.')
    elif step == STEPS[1]:
        _record_sale(backend, customer, choices['products'])
    elif step == STEPS[2]:
        _move_customer(backend, customer, choices['states'])
    else:
        _load_and_compare(backend, customer_id)
    if saved:
        with st.expander('Last action details'):
            st.json(saved[1])


def _reset_source(backend):
    label='PostgreSQL' if backend=='postgres' else 'SQLite'
    st.subheader('Reset AdventureWorks')
    st.write(f'Restore **{label}** to the original AdventureWorks dataset: **69 source tables and 759,240 rows**.')
    st.warning('This removes fake customers and sales, customer moves, pricing changes, and custom tables or columns '
               'in the AdventureWorks source schemas. The star schema is also cleared. This cannot be undone by this tool.')
    st.caption('The original data is bundled with the app. Only the selected database is reset; the other backend keeps its data.')
    with st.form(f'reset_adventureworks_{backend}'):
        confirmed=st.checkbox('Delete my test data and restore original AdventureWorks',key=f'confirm_source_reset_{backend}')
        submitted=st.form_submit_button(f'Reset {label} to original AdventureWorks')
    if submitted:
        if not confirmed:
            st.error('Confirm that you want to delete test data and restore the original database before resetting.')
            return
        result=_run(lambda:reset_adventureworks(backend=backend),
                    f'{label} restored to the original AdventureWorks tables and data. The star schema is cleared.',backend)
        if result is not None:
            st.session_state[f'reset_finished_{backend}']=True
            st.rerun()


def _create_customers(backend, states):
    st.subheader('1. Create customers')
    st.caption('Start with one customer. Their name will be selected automatically after creation.')
    with st.form(f'create_customers_{backend}'):
        count = st.number_input('How many customers?', min_value=1, max_value=10000, value=1, step=1)
        state = _state_picker('Starting state / province', states, backend, 'CA', 'initial_state')
        with st.expander('Optional settings'):
            initial_orders = st.checkbox('Create an initial order for each customer', value=False)
            order_date = st.date_input('Initial order date', value=date(date.today().year, 2, 1))
            seed = st.number_input('Random seed', min_value=0, value=42, step=1,
                                   help='Use the same seed to repeat generated names and quantities.')
        submitted = st.form_submit_button('Create customers', type='primary')
    if submitted:
        result = _run(lambda: generate_fake_data(int(count), backend=backend, seed=int(seed), order_date=order_date,
            create_orders=initial_orders, state_code=state['state_code'], country_code=state['country_code']),
            f'Created {int(count)} customer(s). Next, choose “2. Record a sale”.', backend)
        if result is not None:
            _refresh(backend, next(iter(result.get('customer_ids', [])), None))


def _record_sale(backend, customer, products):
    st.subheader('2. Record a sale')
    catalog = {int(p['productid']): p for p in products}
    product_id = st.selectbox('Product', list(catalog), key=f'sale_product_{backend}',
        format_func=lambda k: f"{catalog[k]['name']} · {catalog[k]['category'] or 'Uncategorized'}")
    product = catalog[product_id]
    price, cost = float(product['listprice']), float(product['standardcost'])
    left, right = st.columns(2)
    left.metric('Current unit price', f'{price:,.2f}')
    right.metric('Current unit cost', f'{cost:,.2f}')
    # A completed move sets the next sale date, so the second sale uses the new region.
    default_date = st.session_state.get(f'next_sale_date_{backend}_{customer["customerid"]}', date(date.today().year, 2, 1))
    date_key = f'sale_date_{backend}_{customer["customerid"]}_{default_date.isoformat()}'
    with st.form(f'record_sale_{backend}'):
        when = st.date_input('Sale date', value=default_date, key=date_key)
        quantity = st.number_input('Quantity', min_value=1, max_value=32767, value=1, step=1)
        discount = st.number_input('Discount (%)', min_value=0.0, max_value=100.0, value=0.0, step=1.0)
        with st.expander('Use a different sale price'):
            override = st.checkbox('Override the current unit price')
            custom_price = st.number_input('Unit sale price', min_value=0.0, value=price,
                                           key=f'custom_sale_price_{backend}_{product_id}')
        submitted = st.form_submit_button('Record sale', type='primary')
    if submitted:
        result = _run(lambda: make_customer_sale(int(customer['customerid']), product_id, order_date=when,
            quantity=int(quantity), unit_price=custom_price if override else None,
            discount=str(Decimal(str(discount))/100), backend=backend),
            f'Sale recorded for {customer["full_name"]}. You can now move this customer or load the report.', backend)
        if result is not None:
            _refresh(backend)
    with st.expander('Change this product’s price and cost for the next sale'):
        st.caption('Earlier scenario sales keep their saved costs. Set new values before recording the next sale.')
        with st.form(f'product_pricing_{backend}'):
            new_price = st.number_input('New unit list price', min_value=0.0, value=price,
                                        key=f'new_price_{backend}_{product_id}')
            new_cost = st.number_input('New unit standard cost', min_value=0.0, value=cost,
                                       key=f'new_cost_{backend}_{product_id}')
            reprice = st.form_submit_button('Save product pricing')
        if reprice:
            result = _run(lambda: update_product_pricing(product_id, standard_cost=new_cost,
                list_price=new_price, backend=backend), f'Pricing updated for {product["name"]}.', backend)
            if result is not None:
                _refresh(backend)


def _move_customer(backend, customer, states):
    st.subheader('3. Move customer')
    st.write(f"Current home: **{customer['city'] or 'Unknown city'}, {customer['state_province'] or 'Unknown state'}**")
    last_sale = customer.get('last_sale')
    earliest = date.fromisoformat(str(last_sale)[:10])+timedelta(days=1) if last_sale is not None else date.min
    default_date = max(date(date.today().year, 7, 1), earliest)
    if last_sale is not None:
        st.caption(f'The latest sale is {str(last_sale)[:10]}. The move must be later than that sale.')
    state = _state_picker('Destination state / province', states, backend, 'TX', 'destination_state')
    with st.form(f'move_customer_{backend}'):
        effective = st.date_input('Move date', value=default_date, min_value=max(earliest,date(1900,1,1)),
                                  key=f'move_date_{backend}_{customer["customerid"]}_{earliest.isoformat()}')
        suffix = f'{backend}_{state["stateprovinceid"]}'
        city = st.text_input('City', value=state['city'], key=f'move_city_{suffix}')
        street = st.text_input('Street address', value='100 Example Street', key=f'move_street_{suffix}')
        postal = st.text_input('Postal code', value=state['postalcode'], key=f'move_postal_{suffix}')
        submitted = st.form_submit_button('Move customer', type='primary')
    if submitted:
        result = _run(lambda: change_customer_address(int(customer['customerid']), effective_date=effective,
            state_code=state['state_code'], country_code=state['country_code'], city=city,
            address_line=street, postal_code=postal, backend=backend),
            f'{customer["full_name"]} moved to {city}, {state["name"]}. Record another sale to compare regions.', backend)
        if result is not None:
            next_date = max(effective, date(effective.year,8,1))
            st.session_state[f'next_sale_date_{backend}_{customer["customerid"]}'] = next_date
            _refresh(backend)


def _show_report(backend, customer_id):
    try:
        result = run_query(history_report_sql(customer_id), backend=backend)
        st.session_state[f'history_report_{backend}_{customer_id}'] = result.data
        return True
    except (ValueError, sqlite3.Error, psycopg.Error, OSError) as error:
        st.session_state.pop(f'history_report_{backend}_{customer_id}', None)
        _error(error)
        return False


def _load_and_compare(backend, customer_id):
    st.subheader('4. Load & compare')
    mode = st.radio('Load type', ['partial','full'], horizontal=True,
        format_func=lambda value: 'Partial — add or update sales' if value=='partial' else 'Full — rebuild all star tables',
        key=f'load_mode_{backend}')
    st.caption('Partial loads keep existing sales and update matching rows. Full loads rebuild the star schema; recorded scenario moves and costs are preserved.')
    use_range = mode=='partial' and st.checkbox('Load a specific date range', key=f'load_range_{backend}')
    with st.form(f'load_compare_{backend}'):
        start = end = None
        if use_range:
            start = st.date_input('From', value=date(date.today().year,1,1))
            end = st.date_input('Through', value=date(date.today().year,12,31))
        load = st.form_submit_button('Load and show report' if customer_id is not None else 'Load star schema', type='primary')
    if load:
        result = _run(lambda: load_star(mode, backend=backend, start_date=start, end_date=end),
                       'Star schema loaded.' if customer_id is None else
                       'Star schema loaded. The report below shows this customer’s historical sales.', backend)
        if result is not None:
            if customer_id is None or _show_report(backend, customer_id):
                st.rerun()
    if st.button('Refresh report', key='refresh_history_report', disabled=customer_id is None):
        _show_report(backend, customer_id)
    report = st.session_state.get(f'history_report_{backend}_{customer_id}')
    if report is not None:
        if report.empty:
            st.info('No loaded sales for this customer yet. Record a sale, then click “Load and show report”.')
        else:
            a,b = st.columns(2)
            a.metric('Revenue', f'{float(report["revenue"].sum()):,.2f}')
            b.metric('Gross profit', f'{float(report["gross_profit"].sum()):,.2f}')
            st.dataframe(report.rename(columns={'state_province':'Home state','territory_name':'Sales territory',
                'quarter':'Quarter','year':'Year','category':'Category','units':'Units','revenue':'Revenue',
                'cost':'Cost','discount_amount':'Discount amount','gross_profit':'Gross profit','margin_percent':'Margin (%)'}), hide_index=True)
            st.caption('Compare home state and quarter to see the move. Sales territory can remain the same across states. Profit is before other business expenses.')
    elif customer_id is not None:
        st.info('Load the star schema to see revenue and profit for the selected customer before and after their move.')
    else:
        st.info('You can load the star schema now. Create a customer to also compare their sales before and after a move.')
    with st.expander('Advanced controls'):
        if customer_id is not None:
            st.code(history_report_sql(customer_id), language='sql')
        st.caption('Full rebuilds reset observation-only customer history. Scenario moves with recorded dates are retained.')
        st.write('**Empty star tables** — clears the five destination tables and retains AdventureWorks source data.')
        with st.form(f'truncate_star_{backend}'):
            confirmed = st.checkbox('Empty all star schema data', key=f'confirm_star_truncate_{backend}')
            truncate = st.form_submit_button('Empty star tables')
        if truncate:
            if not confirmed:
                st.error('Select “Empty all star schema data” before emptying the star tables.')
            elif _run(lambda: truncate_star(backend=backend), 'Star tables emptied. Run a load to rebuild them.', backend) is not None:
                for key in list(st.session_state):
                    if key.startswith(f'history_report_{backend}_'):
                        del st.session_state[key]
                st.rerun()


def history_report_sql(customer_id):
    return f'''SELECT c.customer_id,c.state_province,t.territory_name,d.year,d.quarter,p.category,
       SUM(f.order_qty) AS units,SUM(f.line_total) AS revenue,
       SUM(f.order_qty*f.standard_cost) AS cost,
       SUM(f.order_qty*f.unit_price*f.unit_discount) AS discount_amount,
       SUM(f.net_profit) AS gross_profit,
       100.0*SUM(f.net_profit)/NULLIF(SUM(f.line_total),0) AS margin_percent
FROM star.factinternetsales f
JOIN star.dimcustomer c ON c.customer_sk=f.customer_sk
JOIN star.dimproduct p ON p.product_sk=f.product_sk
JOIN star.dimterritory t ON t.territory_sk=f.territory_sk
JOIN star.dimdate d ON d.date_sk=f.order_date_sk
WHERE c.customer_id={int(customer_id)}
GROUP BY c.customer_id,c.state_province,t.territory_name,d.year,d.quarter,p.category
ORDER BY d.year,d.quarter,c.state_province,p.category'''
