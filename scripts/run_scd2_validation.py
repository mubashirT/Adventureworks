#!/usr/bin/env python3
"""Execute a live PostgreSQL SCD2 validation and save exact before/after evidence.

Requires --execute because full load replaces the star snapshot and the scenario
adds real test customers, sales and two customer moves to the selected database.
"""
import argparse
import csv
from datetime import date,datetime,timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import psycopg
from query_runner import connection_settings
from data_pipeline import load_star,generate_fake_data
from customer_scenarios import make_customer_sale,change_customer_address


def encode(value):
    if isinstance(value,Decimal):return str(value)
    if isinstance(value,(date,datetime)):return value.isoformat()
    raise TypeError(type(value).__name__)


def rows(query,params=()):
    settings=connection_settings()
    settings['application_name']='adventureworks-scd2-validation'
    with psycopg.connect(**settings) as db:
        db.read_only=True
        cursor=db.execute(query,params)
        return [dict(zip([c.name for c in cursor.description],r)) for r in cursor.fetchall()]


def write_json(path,value):
    path.write_text(json.dumps(value,default=encode,indent=2)+'\n')


def write_csv(path,records):
    if not records:
        path.write_text('');return
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(records[0]))
        writer.writeheader();writer.writerows(records)


TOTALS='''SELECT count(*) AS fact_rows,count(DISTINCT order_id) AS orders,
 count(DISTINCT c.customer_id) AS customers_with_sales,COALESCE(sum(f.order_qty),0) AS units,
 COALESCE(sum(f.line_total),0) AS revenue,COALESCE(sum(f.order_qty*f.standard_cost),0) AS cost,
 COALESCE(sum(f.net_profit),0) AS gross_profit,
 (SELECT count(*) FROM star.dimcustomer) AS customer_versions,
 (SELECT count(DISTINCT customer_id) FROM star.dimcustomer) AS distinct_customers
 FROM star.factinternetsales f JOIN star.dimcustomer c USING(customer_sk)'''
SOURCE='''SELECT (SELECT count(*) FROM sales.customer) AS customers,
 (SELECT count(*) FROM sales.salesorderheader) AS orders,
 (SELECT count(*) FROM sales.salesorderdetail) AS order_lines'''
REGIONAL='''SELECT c.state_province,t.territory_name,d.year,d.quarter,p.category,
 count(*) AS sales_lines,sum(f.order_qty) AS units,sum(f.line_total) AS revenue,
 sum(f.order_qty*f.standard_cost) AS cost,sum(f.net_profit) AS gross_profit
 FROM star.factinternetsales f JOIN star.dimcustomer c USING(customer_sk)
 JOIN star.dimterritory t USING(territory_sk) JOIN star.dimdate d ON d.date_sk=f.order_date_sk
 JOIN star.dimproduct p USING(product_sk)
 GROUP BY c.state_province,t.territory_name,d.year,d.quarter,p.category
 ORDER BY c.state_province,t.territory_name,d.year,d.quarter,p.category'''
COHORT='''SELECT c.customer_id,c.full_name,c.state_province,d.year,d.quarter,p.category,
 count(*) AS sales_lines,sum(f.order_qty) AS units,sum(f.line_total) AS revenue,
 sum(f.order_qty*f.standard_cost) AS cost,sum(f.net_profit) AS gross_profit
 FROM star.factinternetsales f JOIN star.dimcustomer c USING(customer_sk)
 JOIN star.dimdate d ON d.date_sk=f.order_date_sk JOIN star.dimproduct p USING(product_sk)
 WHERE c.customer_id=ANY(%s)
 GROUP BY c.customer_id,c.full_name,c.state_province,d.year,d.quarter,p.category
 ORDER BY c.customer_id,d.year,d.quarter,c.state_province,p.category'''
FACTS='SELECT * FROM star.factinternetsales ORDER BY order_id,line_number'


def execute(output):
    output.mkdir(parents=True,exist_ok=True)
    if any(output.iterdir()):
        raise ValueError('Output directory must be empty. Refusing to rerun and duplicate live test sales.')
    ledger=dict(started_at=datetime.now(ZoneInfo('Asia/Karachi')).isoformat(),database=rows('SELECT current_database() AS name')[0]['name'],backend='postgres',actions=[])
    def log(kind,result):
        ledger['actions'].append(dict(action=kind,at=datetime.now(timezone.utc).isoformat(),result=result))
        write_json(output/'execution.json',ledger)
        print(kind,json.dumps(result,default=encode),flush=True)
    log('source_before',rows(SOURCE)[0])
    full=load_star('full',backend='postgres')
    log('full_load',full)
    before=rows(TOTALS)[0]
    baseline_facts=rows(FACTS)
    write_csv(output/'baseline_facts.csv',baseline_facts)
    regional_before=rows(REGIONAL)
    write_csv(output/'regional_before.csv',regional_before)
    write_json(output/'baseline_totals.json',before)
    # Choose original individual customers with real baseline sales and no existing
    # scenario history; their last sale must precede the planned 2026 events.
    candidates=rows('''SELECT c.customerid AS customer_id,p.firstname || ' ' || p.lastname AS full_name,
        a.city,s.name AS state_province,max(h.orderdate) AS last_sale
        FROM sales.customer c JOIN person.person p ON p.businessentityid=c.personid
        JOIN person.address a ON a.addressid=(SELECT min(b.addressid) FROM person.businessentityaddress b WHERE b.businessentityid=c.personid)
        JOIN person.stateprovince s ON s.stateprovinceid=a.stateprovinceid
        JOIN sales.salesorderheader h ON h.customerid=c.customerid
        WHERE c.storeid IS NULL AND c.accountnumber NOT LIKE 'FAKE%%'
        AND trim(s.stateprovincecode)='CA' AND s.countryregioncode='US'
        AND NOT EXISTS(SELECT 1 FROM sales.customeraddresshistory x WHERE x.customer_id=c.customerid)
        AND (SELECT count(*) FROM sales.customer x WHERE x.personid=c.personid)=1
        AND EXISTS(SELECT 1 FROM star.factinternetsales f JOIN star.dimcustomer d USING(customer_sk) WHERE d.customer_id=c.customerid)
        GROUP BY c.customerid,p.firstname,p.lastname,a.city,s.name
        HAVING max(h.orderdate)<'2026-01-01' ORDER BY c.customerid LIMIT 2''')
    if len(candidates)!=2:raise ValueError('Two suitable original California customers are required.')
    primary=rows('SELECT productid,name,listprice,standardcost FROM production.product WHERE productid=771')[0]
    accessory=rows('''SELECT p.productid,p.name,p.listprice,p.standardcost FROM production.product p
        JOIN production.productsubcategory s USING(productsubcategoryid)
        JOIN production.productcategory c USING(productcategoryid)
        WHERE c.name='Accessories' AND p.listprice>p.standardcost AND p.standardcost>0
        AND EXISTS(SELECT 1 FROM sales.specialofferproduct x WHERE x.productid=p.productid)
        ORDER BY p.productid LIMIT 1''')[0]
    log('selected_existing_customers',candidates)
    log('products_used',[primary,accessory])
    old_a,old_b=[c['customer_id'] for c in candidates]
    cohort_before=rows(COHORT,([old_a,old_b],))
    write_csv(output/'cohort_before.csv',cohort_before)
    new=generate_fake_data(2,backend='postgres',create_orders=False,state_code='CA',seed=20261210)
    log('create_new_customers',new)
    new_a,new_b=new['customer_ids']
    cohort=[old_a,old_b,new_a,new_b]
    identities=rows('''SELECT c.customerid AS customer_id,p.firstname || ' ' || p.lastname AS full_name
        FROM sales.customer c JOIN person.person p ON p.businessentityid=c.personid
        WHERE c.customerid=ANY(%s) ORDER BY c.customerid''',(cohort,))
    roles={old_a:'Existing customer - moves',old_b:'Existing customer - stays',new_a:'New customer - moves',new_b:'New customer - stays'}
    for person in identities:person['role']=roles[person['customer_id']]
    sales=[]
    def sale(customer,product,when,quantity,discount,label):
        event=make_customer_sale(customer,product,order_date=when,quantity=quantity,discount=discount,backend='postgres')
        event.update(quantity=quantity,discount=discount,label=label)
        sales.append(event);log('sale',event)
    sale(old_a,primary['productid'],'2026-02-10',2,'0.10','Existing customer, before move')
    sale(old_b,accessory['productid'],'2026-03-10',1,'0','Existing customer, no move')
    sale(new_a,primary['productid'],'2026-02-15',1,'0.05','New customer, before move')
    sale(new_b,accessory['productid'],'2026-05-01',2,'0.05','New customer, no move')
    moves=[]
    for customer,street in [(old_a,'10 SCD2 Existing Test Street'),(new_a,'20 SCD2 New Test Street')]:
        event=change_customer_address(customer,effective_date='2026-07-01',state_code='TX',country_code='US',
            city='Austin',address_line=street,postal_code='78701',backend='postgres')
        moves.append(event);log('move',event)
    sale(old_a,primary['productid'],'2026-08-10',1,'0.15','Existing customer, after move')
    sale(new_a,primary['productid'],'2026-08-15',3,'0.20','New customer, after move')
    staged=rows(TOTALS)[0]
    log('source_after_staging',rows(SOURCE)[0])
    write_json(output/'staged_totals_before_partial.json',staged)
    partial=load_star('partial',backend='postgres',start_date='2026-01-01',end_date='2026-12-31')
    log('partial_load',partial)
    after=rows(TOTALS)[0]
    final_facts=rows(FACTS)
    by_key={(r['order_id'],r['line_number']):r for r in final_facts}
    changed=[dict(order_id=r['order_id'],line_number=r['line_number'],before=r,after=by_key.get((r['order_id'],r['line_number'])))
             for r in baseline_facts if by_key.get((r['order_id'],r['line_number']))!=r]
    write_json(output/'changed_baseline_facts.json',changed)
    write_csv(output/'after_facts.csv',final_facts)
    regional_after=rows(REGIONAL)
    write_csv(output/'regional_after.csv',regional_after)
    cohort_after=rows(COHORT,(cohort,))
    write_csv(output/'cohort_after.csv',cohort_after)
    write_json(output/'after_totals.json',after)
    versions=rows('''SELECT customer_id,customer_sk,full_name,city,state_province,effective_date,end_date,is_current
        FROM star.dimcustomer WHERE customer_id=ANY(%s) ORDER BY customer_id,effective_date''',(cohort,))
    write_csv(output/'customer_versions.csv',versions)
    order_ids=[s['order_id'] for s in sales]
    test_lines=rows('''SELECT f.order_id,f.line_number,c.customer_id,c.full_name,c.customer_sk,c.city,c.state_province,
        t.territory_name,d.full_date,d.quarter,p.product_id,p.product_name,p.category,
        f.order_qty,f.unit_price,f.unit_discount,f.line_total,f.standard_cost,f.net_profit
        FROM star.factinternetsales f JOIN star.dimcustomer c USING(customer_sk)
        JOIN star.dimterritory t USING(territory_sk) JOIN star.dimdate d ON d.date_sk=f.order_date_sk
        JOIN star.dimproduct p USING(product_sk) WHERE f.order_id=ANY(%s) ORDER BY f.order_id''',(order_ids,))
    write_csv(output/'test_sales.csv',test_lines)
    # A second partial load is a read/write reconciliation only; it creates no source sales.
    repeat=load_star('partial',backend='postgres',start_date='2026-01-01',end_date='2026-12-31')
    log('idempotence_partial_reload',repeat)
    repeated=rows(TOTALS)[0]
    repeated_facts=rows(FACTS)
    expected_revenue=sum((Decimal(s['revenue']) for s in sales),Decimal(0))
    expected_profit=sum((Decimal(s['gross_profit']) for s in sales),Decimal(0))
    failures=[]
    checks=[]
    def check(name,passed,detail):
        checks.append(dict(check=name,passed=bool(passed),detail=detail))
        if not passed:failures.append(name)
    source_before=ledger['actions'][0]['result']
    source_after=rows(SOURCE)[0]
    check('New source customers',source_after['customers']-source_before['customers']==2,'Expected +2 customers')
    check('New source orders and lines',source_after['orders']-source_before['orders']==6 and source_after['order_lines']-source_before['order_lines']==6,'Expected +6 orders and +6 lines')
    check('Star unchanged until partial load',staged==before,'Source changes were staged without automatically refreshing the star')
    check('Partial insert count',partial['inserted']==6,'Expected six inserted facts')
    check('Fact count reconciliation',after['fact_rows']==before['fact_rows']+6,'Baseline facts + six new sales lines')
    check('All baseline facts preserved',len(changed)==0,f'Compared every stored column in {len(baseline_facts):,} baseline facts')
    check('Revenue delta',after['revenue']-before['revenue']==expected_revenue,f'Expected {expected_revenue}')
    check('Profit delta',after['gross_profit']-before['gross_profit']==expected_profit,f'Expected {expected_profit}')
    check('SCD2 version growth',after['customer_versions']-before['customer_versions']==4,'Two initial new-customer versions plus two moved-customer versions')
    check('Unique customer growth',after['distinct_customers']-before['distinct_customers']==2,'Expected +2 natural customer keys')
    for customer in [old_a,new_a]:
        history=[r for r in versions if r['customer_id']==customer]
        check(f'Customer {customer}: two versions',len(history)==2,'Expected California history and Texas current version')
        check(f'Customer {customer}: effective dates',len(history)==2 and history[0]['end_date']=='2026-07-01' and history[1]['effective_date']=='2026-07-01','Contiguous start-inclusive / end-exclusive boundary on July 1')
        check(f'Customer {customer}: one current version',sum(r['is_current'] for r in history)==1,'Exactly one current row')
        lines=[r for r in test_lines if r['customer_id']==customer]
        check(f'Customer {customer}: historical geography',len(lines)==2 and all(r['state_province']==('California' if r['full_date']<'2026-07-01' else 'Texas') for r in lines),'Pre-move sale stays California; post-move sale is Texas')
        check(f'Customer {customer}: distinct surrogate keys',len({r['customer_sk'] for r in lines})==2,'Each sale uses its correct historical dimension key')
    duplicate=rows('''SELECT count(*) AS n FROM (SELECT order_id,line_number FROM star.factinternetsales GROUP BY order_id,line_number HAVING count(*)>1) x''')[0]['n']
    orphans=rows('''SELECT count(*) AS n FROM star.factinternetsales f LEFT JOIN star.dimcustomer c USING(customer_sk)
        LEFT JOIN star.dimproduct p USING(product_sk) LEFT JOIN star.dimterritory t USING(territory_sk)
        LEFT JOIN star.dimdate d ON d.date_sk=f.order_date_sk
        WHERE c.customer_sk IS NULL OR p.product_sk IS NULL OR t.territory_sk IS NULL OR d.date_sk IS NULL''')[0]['n']
    overlaps=rows('''SELECT count(*) AS n FROM star.dimcustomer a JOIN star.dimcustomer b
        ON a.customer_id=b.customer_id AND a.customer_sk<b.customer_sk
        WHERE a.effective_date<COALESCE(a.end_date,'9999-12-31') AND b.effective_date<COALESCE(b.end_date,'9999-12-31')
        AND a.effective_date<COALESCE(b.end_date,'9999-12-31') AND b.effective_date<COALESCE(a.end_date,'9999-12-31')''')[0]['n']
    check('No duplicate fact keys',duplicate==0,f'Duplicate groups: {duplicate}')
    check('All dimension links resolve',orphans==0,f'Orphan facts: {orphans}')
    check('No overlapping customer versions',overlaps==0,f'Overlapping pairs: {overlaps}')
    check('Repeat partial is idempotent',repeat['inserted']==0 and repeated==after and repeated_facts==final_facts,'No new facts and exact stored facts/totals unchanged on rerun')
    def digest(data):return hashlib.sha256(json.dumps(data,default=encode,sort_keys=True).encode()).hexdigest()
    evidence=dict(executed_at=ledger['started_at'],finished_at=datetime.now(ZoneInfo('Asia/Karachi')).isoformat(),
        database=ledger['database'],backend='postgres',scenario_year=2026,full_load=full,partial_load=partial,repeat_load=repeat,
        before=before,staged=staged,after=after,source_before=source_before,source_after=source_after,
        customers=identities,products=[primary,accessory],sales=sales,moves=moves,versions=versions,
        test_lines=test_lines,cohort_before=cohort_before,cohort_after=cohort_after,
        regional_before=regional_before,regional_after=regional_after,
        checks=checks,passed=not failures,baseline_fact_count=len(baseline_facts),changed_baseline_fact_count=len(changed),
        expected_revenue_delta=expected_revenue,expected_profit_delta=expected_profit,
        fingerprints=dict(baseline=digest(baseline_facts),baseline_subset_after=digest([by_key[(r['order_id'],r['line_number'])] for r in baseline_facts]),after=digest(final_facts),repeat=digest(repeated_facts)))
    write_json(output/'evidence.json',evidence)
    sql_text='-- Read-only queries used by the SCD2 validation report. PostgreSQL.\n\n'+TOTALS+';\n\n'+REGIONAL+';\n\n'+COHORT.replace('%s','ARRAY['+','.join(map(str,cohort))+']')+';\n'
    (output/'report-queries.sql').write_text(sql_text)
    log('validation_complete',dict(passed=not failures,checks=len(checks),failed_checks=failures))
    if failures:raise ValueError('Validation checks failed; see evidence.json: '+', '.join(failures))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not args.execute:parser.error('--execute is required to run the requested live scenario')
    execute(args.output)
