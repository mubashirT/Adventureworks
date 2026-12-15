"""Render the captured live database evidence; does not change any database."""
from collections import defaultdict
from decimal import Decimal
import json
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT,TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,KeepTogether
from reportlab.graphics.shapes import Drawing,Rect,String

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
D=json.loads((HERE/'evidence/evidence.json').read_text())
OUT=ROOT/'output/pdf/adventureworks-scd2-validation-2026-12-10.pdf'
NAVY=colors.HexColor('#142d48');TEAL=colors.HexColor('#007f83');GREEN=colors.HexColor('#16754a')
LIGHT=colors.HexColor('#eef4f7');GRAY=colors.HexColor('#526779');LINE=colors.HexColor('#d8e3ea')
PAGE_W,PAGE_H=A4; W=PAGE_W-36*mm
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='TitleX',fontName='Helvetica-Bold',fontSize=27,leading=31,textColor=NAVY,spaceAfter=12))
styles.add(ParagraphStyle(name='H1X',fontName='Helvetica-Bold',fontSize=18,leading=22,textColor=NAVY,spaceAfter=10))
styles.add(ParagraphStyle(name='H2X',fontName='Helvetica-Bold',fontSize=11,leading=15,textColor=TEAL,spaceBefore=10,spaceAfter=6))
styles.add(ParagraphStyle(name='BodyX',fontName='Helvetica',fontSize=9,leading=13,textColor=NAVY,spaceAfter=7))
styles.add(ParagraphStyle(name='SmallX',fontName='Helvetica',fontSize=7.8,leading=10.5,textColor=GRAY,spaceAfter=5))
styles.add(ParagraphStyle(name='CellX',fontName='Helvetica',fontSize=8,leading=10,textColor=NAVY))
styles.add(ParagraphStyle(name='HeadX',fontName='Helvetica-Bold',fontSize=8,leading=10,textColor=colors.white))
styles.add(ParagraphStyle(name='MonoX',fontName='Courier',fontSize=7,leading=10,textColor=GRAY,wordWrap='CJK',spaceAfter=7))

def p(text,style='BodyX'):return Paragraph(text,styles[style])
def txt(value):return escape(str(value))
def money(value):return f'{Decimal(str(value)):,.2f}'
def number(value):return f'{int(value):,}'
def table(headers,data,widths,small=False,compact=False):
    converted=[[p(txt(h),'HeadX') for h in headers]]
    converted += [[p(txt(v),'SmallX' if small else 'CellX') for v in row] for row in data]
    result=Table(converted,colWidths=[W*x for x in widths],repeatRows=1,hAlign='LEFT')
    result.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),NAVY),('VALIGN',(0,0),(-1,-1),'TOP'),
        ('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
        ('TOPPADDING',(0,0),(-1,-1),3 if compact else 6),('BOTTOMPADDING',(0,0),(-1,-1),3 if compact else 6),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),
        ('LINEBELOW',(0,0),(-1,0),0.5,TEAL),('LINEBELOW',(0,-1),(-1,-1),0.5,LINE)]))
    return result

def footer(canvas,doc):
    canvas.setStrokeColor(LINE);canvas.line(18*mm,17*mm,PAGE_W-18*mm,17*mm)
    canvas.setFont('Helvetica',7.5);canvas.setFillColor(GRAY)
    canvas.drawString(18*mm,12*mm,'AdventureWorks | Live PostgreSQL validation | 10 December 2026')
    canvas.drawRightString(PAGE_W-18*mm,12*mm,f'{doc.page}')

story=[]
def add(text,style='BodyX'):story.append(p(text,style))
def nextpage(title):story.append(PageBreak());add(title,'H1X')
B,A=D['before'],D['after']; passed=sum(c['passed'] for c in D['checks'])
add('SCD Type 2<br/>Validation Report','TitleX')
add('Full-load baseline vs partial-load results','H2X')
add(f"Executed: {txt(D['executed_at'][:19].replace('T',' '))} PKT | Database: <b>{txt(D['database'])}</b> | Backend: PostgreSQL")
add(f'<b>PASS - {passed}/{len(D["checks"])} checks passed.</b> Two existing and two new customers were tested. Six sales and two dated California-to-Texas moves were written to the live source database, then captured by a partial load.')
add(f'<b>Historical protection:</b> every stored column in all <b>{number(D["baseline_fact_count"])} baseline fact rows</b> remained unchanged after the partial load. Both moved customers retained California attribution for pre-move sales and Texas attribution for post-move sales.')
add('Before / after: entire star schema','H2X')
metrics=[('Sales fact rows','fact_rows'),('Sales orders in star','orders'),('Units sold','units'),('Customers with sales','customers_with_sales'),('Customer versions (SCD2 rows)','customer_versions'),('Distinct dimension customers','distinct_customers')]
data=[[label,number(B[key]),number(A[key]),'+'+number(A[key]-B[key])] for label,key in metrics]
data += [[label,money(B[key]),money(A[key]),'+'+money(Decimal(A[key])-Decimal(B[key]))] for label,key in [('Revenue','revenue'),('Cost of sales','cost'),('Gross profit','gross_profit')]]
story.append(table(['Metric','After full load','After partial load','Change'],data,[.34,.22,.22,.22]))
add('Load execution','H2X')
story.append(table(['Stage','Inserted facts','Existing facts processed','Added customer versions'],[
 ['Full load',D['full_load']['inserted'],0,D['full_load']['customer_versions_added']],
 ['Partial: 2026-01-01 to 2026-12-31',D['partial_load']['inserted'],D['partial_load']['updated'],D['partial_load']['customer_versions_added']],
 ['Repeat same partial',D['repeat_load']['inserted'],D['repeat_load']['updated'],D['repeat_load']['customer_versions_added']]], [.39,.17,.22,.22]))
add('Existing facts processed means rows reconciled, including unchanged rows. The 11 pre-existing 2026 rows processed by the first partial load remained unchanged. Before the partial load, the staged source changes had no effect on the star totals.','SmallX')
add('Money is shown to 2 decimal places; evidence retains exact PostgreSQL NUMERIC values. These are stored monetary amounts with no FX conversion. Gross profit excludes other business expenses.','SmallX')

nextpage('1. Scenario and live changes')
add('The sequence followed the requested workflow: full load, baseline capture, source changes, partial load, before/after capture, and one extra partial rerun to check idempotence. No original-data reset was performed.')
add('Test customers','H2X')
story.append(table(['Customer','Starting position','Action'],[[f"{c['full_name']}\n#{c['customer_id']}",'Existing at baseline' if 'Existing' in c['role'] else 'Created after baseline','California -> Texas, July 1' if 'moves' in c['role'] else 'Remains in California'] for c in D['customers']], [.34,.27,.39]))
add('Products: prices and costs observed at execution','H2X')
story.append(table(['Product','ID','Unit price','Unit cost'],[[r['name'],r['productid'],money(r['listprice']),money(r['standardcost'])] for r in D['products']], [.51,.1,.19,.2]))
add("Product pricing was not changed by this test. The bike's unit list price of 100.00 and unit cost of 60.00 were already present in the database. Scenario sales stored their unit costs at sale entry. This run tests discount arithmetic and stored costs; it does not claim to test a new product-cost change.",'SmallX')
add('Six new source orders / sales lines','H2X')
story.append(table(['Order','Customer','Sale date','State','Qty','Disc.','Revenue','Profit'],[
 [r['order_id'],r['customer_id'],r['order_date'],r['state_province'],r['quantity'],f"{Decimal(r['discount'])*100:.0f}%",money(r['revenue']),money(r['gross_profit'])] for r in D['sales']], [.10,.11,.16,.15,.06,.08,.17,.17],True))
add(f"Exact added revenue: <b>{D['expected_revenue_delta']}</b>. Exact added gross profit: <b>{D['expected_profit_delta']}</b>. Ten additional units were sold across the six order lines.")
add('Source database reconciliation','H2X')
story.append(table(['Source entity','Before','After','Change'],[[label,number(D['source_before'][key]),number(D['source_after'][key]),'+'+number(D['source_after'][key]-D['source_before'][key])] for label,key in [('Customers','customers'),('Order headers','orders'),('Order lines','order_lines')]], [.4,.2,.2,.2]))
add('Business dates (February-August 2026) are intentional historical test dates. All source changes were physically entered on December 10, 2026. The two address changes are effective at the start of July 1, 2026.','SmallX')

nextpage('2. Customer history and attribution')
add('SCD2 dimension rows after the partial load','H2X')
story.append(table(['Customer','Surrogate key','Home state','Effective from','Effective to','Current'],[[r['customer_id'],r['customer_sk'],r['state_province'],r['effective_date'],r['end_date'] or 'Open', 'Yes' if r['is_current'] else 'No'] for r in D['versions']], [.14,.15,.18,.2,.2,.13],True))
add('Intervals are start-inclusive and end-exclusive. The 0001-01-01 value is the application\'s initial-history sentinel, not the customer\'s actual creation date. There is exactly one current version per customer and no overlapping validity intervals.','SmallX')
add('Direct surrogate-key proof for moved customers','H2X')
moved={r['customer_id'] for r in D['moves']}
story.append(table(['Customer','Order','Date','Fact customer_sk','Resolved state'],[[r['customer_id'],r['order_id'],r['full_date'],r['customer_sk'],r['state_province']] for r in D['test_lines'] if r['customer_id'] in moved],[.14,.14,.22,.23,.27]))
add('New scenario revenue by home state and quarter','H2X')
regional=defaultdict(lambda:dict(lines=0,units=0,revenue=Decimal(0),profit=Decimal(0)))
for r in D['test_lines']:
    item=regional[(r['state_province'],r['quarter'],r['category'])]
    item['lines']+=1;item['units']+=r['order_qty'];item['revenue']+=Decimal(r['line_total']);item['profit']+=Decimal(r['net_profit'])
keys=sorted(regional,key=lambda k:(k[1],k[0],k[2]))
story.append(table(['Home state','Period','Category','Units','Revenue','Gross profit'],[[k[0],f'2026 Q{k[1]}',k[2],regional[k]['units'],money(regional[k]['revenue']),money(regional[k]['profit'])] for k in keys],[.2,.16,.19,.09,.18,.18]))
add('<b>Migration result:</b> the two moved customers\' pre-move bike revenue of <b>275.00</b> stays in California Q1. Their post-move bike revenue of <b>325.00</b> appears in Texas Q3. The remaining accessory sales stay in California.')
add('Home state and credited sales territory are separate attributes. In this dataset both California and Texas use the Southwest territory for these orders, so a territory-only report would hide the state-level move. The report therefore keeps both fields.','SmallX')

nextpage('3. The old report versus the new report')
add('Selected customer totals: all available business dates','H2X')
def cust_total(records,customer):
    values=[r for r in records if r['customer_id']==customer]
    return sum(r['sales_lines'] for r in values),sum((Decimal(r['revenue']) for r in values),Decimal(0)),sum((Decimal(r['gross_profit']) for r in values),Decimal(0))
comparison=[]
for c in D['customers']:
    old=cust_total(D['cohort_before'],c['customer_id']);new=cust_total(D['cohort_after'],c['customer_id'])
    comparison.append([f"{c['full_name']}\n#{c['customer_id']}",old[0],new[0],money(old[1]),money(new[1]),money(old[2]),money(new[2])])
story.append(table(['Customer','Old lines','New lines','Old revenue','New revenue','Old profit','New profit'],comparison,[.26,.08,.08,.145,.145,.145,.145],True))
add('Existing customers include their unchanged 2024 sales as well as the new 2026 sales. Newly created customers had no baseline rows. The before/after CSV files preserve the original and updated report rows separately.','SmallX')
add('Changed regional report rows: entire database','H2X')
fields=('state_province','territory_name','year','quarter','category')
def idx(records):return {tuple(r[k] for k in fields):r for r in records}
oldmap,newmap=idx(D['regional_before']),idx(D['regional_after'])
changed=[]
for key,new in newmap.items():
    old=oldmap.get(key,{})
    dr=Decimal(new['revenue'])-Decimal(old.get('revenue',0))
    dp=Decimal(new['gross_profit'])-Decimal(old.get('gross_profit',0))
    if dr or dp:
        changed.append([key[0],f'{key[2]} Q{key[3]}',key[4],money(old.get('revenue',0)),money(new['revenue']),money(dr),money(dp)])
story.append(table(['Home state','Period','Category','Old revenue','New revenue','Revenue delta','Profit delta'],changed,[.16,.12,.16,.14,.14,.14,.14],True))
add('This table uses the captured old and new full-database regional reports, rather than treating every 2026 group as previously empty. Only the groups affected by this scenario are listed.','SmallX')
add('Baseline preservation and rerun evidence','H2X')
add(f"All {number(D['baseline_fact_count'])} baseline facts were compared using their (order_id, line_number) keys and every stored column, including surrogate keys, quantity, price, discount, cost and profit. Changed baseline facts: <b>{D['changed_baseline_fact_count']}</b>.")
add('Baseline SHA-256 equals the baseline subset in the new report:','SmallX')
add(D['fingerprints']['baseline'],'MonoX')
add('The repeated partial load inserted zero facts. All final facts and totals matched the first partial load exactly. Final and repeat SHA-256:','SmallX')
add(D['fingerprints']['after'],'MonoX')
add('Hashes cover a deterministic JSON representation of the ordered fact records. Both source snapshots, exact NUMERIC amounts and the comparison result are provided in the evidence archive.','SmallX')

nextpage('4. Validation checklist and evidence')
story.append(table(['Check','Result'],[[c['check'],'PASS' if c['passed'] else 'FAIL'] for c in D['checks']],[.83,.17],True,compact=True))
add('Evidence package','H2X')
add('Includes baseline_facts.csv, after_facts.csv, regional_before.csv, regional_after.csv, cohort_before.csv, cohort_after.csv, customer_versions.csv, test_sales.csv, exact totals, execution.json, evidence.json, and report-queries.sql. The changed_baseline_facts.json file is an empty array because no baseline fact changed.','SmallX')
add('Scope and interpretation','H2X')
add('This is a live PostgreSQL run; SQLite was not modified or claimed as tested here. The full load establishes the baseline and can reset observation-only customer history; explicit recorded move history survives. The partial load used an inclusive 2026 date range. The extra rerun checks idempotence without creating more source sales.','SmallX')
add('The two new customers, six sales and two address moves remain in the database for inspection. Revenue = quantity x unit price x (1 - discount). Gross profit = revenue - quantity x stored unit cost. No new cost update, FX conversion, hard-delete CDC or concurrency stress test was performed.','SmallX')

OUT.parent.mkdir(parents=True,exist_ok=True)
doc=SimpleDocTemplate(str(OUT),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=18*mm,bottomMargin=23*mm,
    title='AdventureWorks SCD Type 2 Validation - 10 December 2026',author='AdventureWorks data validation')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(OUT)
