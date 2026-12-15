"""Dated customer moves and repeat sales for reproducible migration experiments."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from data_pipeline import ROOT, managed_database, quote, _day


def initialize_scenarios(db):
    for statement in (ROOT / 'migrations/002_customer_scenarios.sql').read_text().split(';'):
        if statement.strip():
            db.execute(statement)


def _lock(db, tables):
    if db.backend == 'postgres':
        db.execute('LOCK TABLE ' + ','.join(tables) + ' IN SHARE ROW EXCLUSIVE MODE')


def _money(value, name):
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f'{name} must be a finite nonnegative number.') from None
    if not result.is_finite() or result < 0:
        raise ValueError(f'{name} must be a finite nonnegative number.')
    return result


def _insert(db, table, key, template, **changes):
    # Callers lock source tables before allocating IDs, including for external writers.
    next_id = db.execute(f'SELECT COALESCE(max({key}),0)+1 FROM {table}').fetchone()[0]
    row = {**template, **changes, key: next_id, 'rowguid': str(uuid4()),
           'modifieddate': datetime.now().isoformat(' ')}
    if db.backend == 'postgres':
        schema, name = table.split('.')
        generated = {r['column_name'] for r in db.rows('''SELECT column_name FROM information_schema.columns
            WHERE table_schema=? AND table_name=? AND is_generated='ALWAYS' ''', (schema, name))}
        row = {k:v for k,v in row.items() if k not in generated}
    db.execute(f'INSERT INTO {table} ({",".join(map(quote,row))}) VALUES ({",".join("?" for _ in row)})',
               tuple(row.values()))
    if db.backend == 'postgres':
        db.execute('SELECT setval(pg_get_serial_sequence(?,?),?,true)', (table, key, next_id))
    return row


def customer_snapshot(db, customer_id):
    rows = db.rows('''SELECT c.customerid AS customer_id,c.personid,c.territoryid AS territory_id,
        p.firstname || ' ' || p.lastname AS full_name,
        (SELECT min(e.emailaddress) FROM person.emailaddress e WHERE e.businessentityid=c.personid) AS email,
        a.addressid AS address_id,a.city,sp.name AS state_province,sp.countryregioncode AS country
        FROM sales.customer c JOIN person.person p ON p.businessentityid=c.personid
        LEFT JOIN person.address a ON a.addressid=(SELECT min(ba.addressid)
            FROM person.businessentityaddress ba WHERE ba.businessentityid=c.personid)
        LEFT JOIN person.stateprovince sp ON sp.stateprovinceid=a.stateprovinceid
        WHERE c.customerid=? AND c.storeid IS NULL''', (customer_id,))
    if not rows or rows[0]['address_id'] is None:
        raise ValueError('Choose an individual customer with a linked address.')
    return rows[0]


def record_address(db, snapshot, effective_date):
    row = {k:v for k,v in snapshot.items() if k != 'personid'}
    row['effective_date'] = effective_date
    db.execute(f'INSERT INTO sales.customeraddresshistory ({",".join(row)}) VALUES ({",".join("?" for _ in row)})',
               tuple(row.values()))


def region_address(db, state_code, country_code='US'):
    rows = db.rows('''SELECT a.*,s.territoryid FROM person.address a JOIN person.stateprovince s
        ON s.stateprovinceid=a.stateprovinceid WHERE trim(s.stateprovincecode)=?
        AND s.countryregioncode=? ORDER BY a.addressid LIMIT 1''',
        (state_code.strip().upper(), country_code.strip().upper()))
    if not rows:
        raise ValueError('No source address matches that state and country code.')
    return rows[0]


def change_customer_address(customer_id, *, effective_date, state_code, country_code='US',
                            city, address_line, postal_code, backend=None, directory=None):
    """Move one individual to a new private address, recording the business effective date.

    Moves must be chronological and later than that customer's existing sales.
    This prevents silently reinterpreting already-recorded orders.
    """
    day = _day(effective_date).isoformat()
    if day == '0001-01-01':
        raise ValueError('Move date must follow the initial address baseline.')
    for name, value, maximum in [('City',city,30), ('Street address',address_line,60), ('Postal code',postal_code,15)]:
        if not value.strip() or len(value.strip()) > maximum:
            raise ValueError(f'{name} is required and must be at most {maximum} characters.')
    with managed_database(backend, directory) as db:
        initialize_scenarios(db)
        _lock(db, ['sales.customer','sales.salesorderheader','person.person','person.emailaddress',
                   'person.businessentityaddress','person.address'])
        old = customer_snapshot(db, customer_id)
        latest = db.execute('SELECT max(effective_date) FROM sales.customeraddresshistory WHERE customer_id=?',
                            (customer_id,)).fetchone()[0]
        if latest and day <= latest:
            raise ValueError('Move date must be later than the previous address effective date.')
        last_sale = db.execute('SELECT max(orderdate) FROM sales.salesorderheader WHERE customerid=?',
                               (customer_id,)).fetchone()[0]
        if last_sale and day <= _day(last_sale).isoformat():
            raise ValueError('Move date must be after all existing sales for this customer. Record the earlier sale first.')
        template = region_address(db, state_code, country_code)
        territory = template.pop('territoryid')
        address = _insert(db, 'person.address','addressid',template, city=city.strip(),
                          addressline1=address_line.strip(), addressline2=None,
                          postalcode=postal_code.strip(), spatiallocation=None)
        if not latest:
            record_address(db, old, '0001-01-01')
        # Change links for this person only; shared addresses and old order headers stay intact.
        links = db.rows('SELECT * FROM person.businessentityaddress WHERE businessentityid=?',(old['personid'],))
        db.execute('DELETE FROM person.businessentityaddress WHERE businessentityid=?',(old['personid'],))
        for link in {r['addresstypeid']:r for r in links}.values():
            link.update(addressid=address['addressid'],modifieddate=datetime.now().isoformat(' '))
            db.execute(f'INSERT INTO person.businessentityaddress ({",".join(link)}) VALUES ({",".join("?" for _ in link)})',
                       tuple(link.values()))
        db.execute('UPDATE sales.customer SET territoryid=?,modifieddate=? WHERE customerid=?',
                   (territory, datetime.now().isoformat(' '), customer_id))
        current = customer_snapshot(db, customer_id)
        record_address(db, current, day)
        return dict(customer_id=customer_id, effective_date=day, address_id=address['addressid'],
                    city=current['city'], state_province=current['state_province'], territory_id=territory)


def make_customer_sale(customer_id, product_id, *, order_date, quantity=1, unit_price=None,
                       discount=0, backend=None, directory=None):
    """Add one source order/line using the customer's address valid on its order date.

    discount is a fraction in [0,1]. Current product cost is frozen in a source-side
    sale snapshot so rebuilding the star does not reprice past scenario sales.
    """
    day = _day(order_date)
    if isinstance(quantity,bool) or not isinstance(quantity,int) or not 1 <= quantity <= 32767:
        raise ValueError('Quantity must be an integer from 1 to 32,767.')
    discount = _money(discount, 'Discount')
    if discount > 1:
        raise ValueError('Discount must be between 0 and 1.')
    with managed_database(backend, directory) as db:
        initialize_scenarios(db)
        _lock(db, ['sales.customer','sales.salesorderheader','sales.salesorderdetail',
                   'production.product','person.businessentityaddress','person.address'])
        snapshot = customer_snapshot(db, customer_id)
        history = db.rows('''SELECT * FROM sales.customeraddresshistory WHERE customer_id=?
            AND effective_date<=? ORDER BY effective_date DESC LIMIT 1''', (customer_id,day.isoformat()))
        if history:
            snapshot = history[0]
        elif db.execute('SELECT count(*) FROM sales.customeraddresshistory WHERE customer_id=?', (customer_id,)).fetchone()[0]:
            raise ValueError('Order date predates the first recorded address for this customer.')
        else:
            record_address(db, snapshot, '0001-01-01')
        products = db.rows('SELECT * FROM production.product WHERE productid=?', (product_id,))
        if not products:
            raise ValueError('Product does not exist.')
        product = products[0]
        offers = db.rows('SELECT specialofferid FROM sales.specialofferproduct WHERE productid=? ORDER BY specialofferid LIMIT 1',
                         (product_id,))
        if not offers:
            raise ValueError('Product has no valid special-offer/product pair for an order line.')
        price = _money(product['listprice'] if unit_price is None else unit_price, 'Unit price')
        cost = _money(product['standardcost'], 'Product standard cost')
        total = price * quantity * (1-discount)
        header = db.rows('SELECT * FROM sales.salesorderheader ORDER BY salesorderid LIMIT 1')[0]
        detail = db.rows('SELECT * FROM sales.salesorderdetail ORDER BY salesorderdetailid LIMIT 1')[0]
        next_order = db.execute('SELECT COALESCE(max(salesorderid),0)+1 FROM sales.salesorderheader').fetchone()[0]
        order = _insert(db,'sales.salesorderheader','salesorderid',header, customerid=customer_id,
                        salespersonid=None, onlineorderflag=True if db.backend=='postgres' else 1,
                        territoryid=snapshot['territory_id'], billtoaddressid=snapshot['address_id'],
                        shiptoaddressid=snapshot['address_id'], orderdate=day.isoformat(),
                        duedate=(day+timedelta(days=7)).isoformat(),shipdate=None,status=1,
                        salesordernumber=f'SO{next_order}',purchaseordernumber=None,
                        creditcardid=None,creditcardapprovalcode=None,currencyrateid=None,
                        subtotal=total,taxamt=0,freight=0,totaldue=total,comment='Customer migration scenario')
        line = _insert(db,'sales.salesorderdetail','salesorderdetailid',detail,salesorderid=order['salesorderid'],
                       productid=product_id,specialofferid=offers[0]['specialofferid'],orderqty=quantity,
                       carriertrackingnumber=None,unitprice=price,unitpricediscount=discount,linetotal=total)
        db.execute('INSERT INTO sales.scenariosalecost (order_id,line_number,standard_cost) VALUES (?,?,?)',
                   (order['salesorderid'],line['salesorderdetailid'],cost))
        return dict(customer_id=customer_id,order_id=order['salesorderid'],product_id=product_id,
                    order_date=day.isoformat(),state_province=snapshot['state_province'],
                    revenue=str(total),standard_cost=str(cost),gross_profit=str(total-cost*quantity))


def update_product_pricing(product_id, *, standard_cost, list_price, backend=None, directory=None):
    """Update current source pricing; scenario sales retain their recorded cost snapshots."""
    cost, price = _money(standard_cost,'Standard cost'), _money(list_price,'List price')
    with managed_database(backend, directory) as db:
        _lock(db, ['production.product'])
        cursor = db.execute('UPDATE production.product SET standardcost=?,listprice=?,modifieddate=? WHERE productid=?',
                            (cost,price,datetime.now().isoformat(' '),product_id))
        if cursor.rowcount != 1:
            raise ValueError('Product does not exist.')
        return dict(product_id=product_id,standard_cost=str(cost),list_price=str(price))


def load_address_history(db):
    """Synchronize source-dated versions while keeping existing surrogate keys stable."""
    histories = db.rows('SELECT * FROM sales.customeraddresshistory ORDER BY customer_id,effective_date')
    grouped = {}
    for row in histories:
        grouped.setdefault(row['customer_id'],[]).append(row)
    added = 0
    for customer_id, rows in grouped.items():
        # Close observation-only versions before reactivating the authoritative timeline.
        db.execute('UPDATE star.dimcustomer SET is_current=0 WHERE customer_id=?', (customer_id,))
        for index,row in enumerate(rows):
            end = rows[index+1]['effective_date'] if index+1<len(rows) else None
            fields = ('customer_id','full_name','email','city','state_province','country','effective_date')
            values = tuple(row[k] for k in fields)+(end,int(end is None))
            found = db.execute('SELECT customer_sk FROM star.dimcustomer WHERE customer_id=? AND effective_date=?',
                               (customer_id,row['effective_date'])).fetchone()
            if found:
                db.execute('''UPDATE star.dimcustomer SET customer_id=?,full_name=?,email=?,city=?,state_province=?,
                    country=?,effective_date=?,end_date=?,is_current=? WHERE customer_sk=?''', values+(found[0],))
            else:
                db.execute('''INSERT INTO star.dimcustomer (customer_id,full_name,email,city,state_province,country,
                    effective_date,end_date,is_current) VALUES (?,?,?,?,?,?,?,?,?)''',values)
                added += 1
        # Old observation-only versions are retained if referenced by facts, but not eligible
        # for new attribution. Their empty intervals avoid overlapping the dated timeline.
        for old in db.rows('SELECT customer_sk,effective_date FROM star.dimcustomer WHERE customer_id=?',(customer_id,)):
            if old['effective_date'] not in {r['effective_date'] for r in rows}:
                db.execute('UPDATE star.dimcustomer SET end_date=effective_date WHERE customer_sk=?',(old['customer_sk'],))
    return set(grouped), added
