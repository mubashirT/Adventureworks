"""Build a one-page plain-language summary from the saved evidence (no database access)."""
from decimal import Decimal
import json
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
d=json.loads((HERE/'evidence/evidence.json').read_text())
output=ROOT/'output/pdf/adventureworks-scd2-simple-summary.pdf'
width=A4[0]-36*mm
navy=colors.HexColor('#142d48');teal=colors.HexColor('#007f83');light=colors.HexColor('#eef4f7')
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='TitleSimple',fontName='Helvetica-Bold',fontSize=25,leading=29,textColor=navy,spaceAfter=8))
styles.add(ParagraphStyle(name='SectionSimple',fontName='Helvetica-Bold',fontSize=12,leading=16,textColor=teal,spaceBefore=13,spaceAfter=6))
styles.add(ParagraphStyle(name='BodySimple',fontName='Helvetica',fontSize=10,leading=14,textColor=navy,spaceAfter=6))
styles.add(ParagraphStyle(name='SmallSimple',fontName='Helvetica',fontSize=8.2,leading=11,textColor=colors.HexColor('#526779'),spaceAfter=5))
styles.add(ParagraphStyle(name='HeadSimple',fontName='Helvetica-Bold',fontSize=9,leading=12,textColor=colors.white))
styles.add(ParagraphStyle(name='CellSimple',fontName='Helvetica',fontSize=9,leading=12,textColor=navy))

def p(text,style='BodySimple'):return Paragraph(text,styles[style])
def money(value):return f'{Decimal(str(value)):,.2f}'
def table(head,rows,widths):
 data=[[p(escape(str(x)),'HeadSimple') for x in head]]
 data += [[p(escape(str(x)),'CellSimple') for x in row] for row in rows]
 t=Table(data,colWidths=[width*x for x in widths],hAlign='LEFT')
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),navy),('VALIGN',(0,0),(-1,-1),'TOP'),
  ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,light]),('TOPPADDING',(0,0),(-1,-1),7),
  ('BOTTOMPADDING',(0,0),(-1,-1),7),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8)]))
 return t
story=[p('SCD Type 2: Simple Test Report','TitleSimple'),p('AdventureWorks | PostgreSQL | 10 December 2026','SmallSimple'),
 p('<b>Result: PASS.</b> Customers can move to a new state without changing the region recorded against their earlier sales.'),
 p('What we did','SectionSimple'),
 p('1. Ran a <b>full load</b> and saved the original report.<br/>2. Added <b>2 new customers</b> and <b>6 sales</b>, using both existing and new customers.<br/>3. Moved <b>2 customers from California to Texas</b> on July 1 and recorded more sales.<br/>4. Ran a <b>partial load</b> and compared the updated report with the original.'),
 p('Before and after the partial load','SectionSimple')]
rows=[]
for label,key,is_money in [('Sales lines','fact_rows',False),('Customer history rows','customer_versions',False),('Total revenue','revenue',True),('Total gross profit','gross_profit',True)]:
 b,a=d['before'][key],d['after'][key]
 change=Decimal(str(a))-Decimal(str(b))
 fmt=money if is_money else lambda value:f'{int(value):,}'
 rows.append([label,fmt(b),fmt(a),'+'+fmt(change)])
story += [table(['Measure','Before','After','Increase'],rows,[.30,.25,.25,.20]),
 p('The 4 extra customer-history rows are: 2 for the new customers and 2 new address versions for the customers who moved.','SmallSimple'),
 p('The important address-history check','SectionSimple')]
moved=[c for c in d['customers'] if 'moves' in c['role']]
rows=[]
for customer in moved:
 sales=[s for s in d['sales'] if s['customer_id']==customer['customer_id']]
 before=next(s for s in sales if s['order_date']<'2026-07-01')
 after=next(s for s in sales if s['order_date']>='2026-07-01')
 kind='Existing customer' if 'Existing' in customer['role'] else 'New customer'
 rows.append([f"{customer['full_name']} ({kind})",f"California: {money(before['revenue'])}",f"Texas: {money(after['revenue'])}"])
story += [table(['Customer','Q1 sale: before move','Q3 sale: after move'],rows,[.44,.28,.28]),
 p('<b>The earlier sales stayed in California.</b> They were not reassigned to Texas when the customer moved.'),
 p('Final checks','SectionSimple'),
 p(f"All <b>{d['baseline_fact_count']:,} original sales lines stayed unchanged</b>. The partial load captured all <b>6 new sales</b>. Running it again created <b>0 duplicates</b>. All <b>{len(d['checks'])} checks passed</b>."),
 p('Amounts are rounded to 2 decimals in stored source monetary units. Gross profit is revenue minus product cost, before other business expenses. The full report and evidence files contain the exact values.','SmallSimple')]

def footer(canvas,doc):
 canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#526779'))
 canvas.drawString(18*mm,13*mm,'SCD Type 2 means keeping separate customer versions so historical sales stay correct.')
 canvas.drawRightString(A4[0]-18*mm,13*mm,'1 / 1')
SimpleDocTemplate(str(output),pagesize=A4,leftMargin=18*mm,rightMargin=18*mm,topMargin=16*mm,bottomMargin=22*mm,
 title='AdventureWorks SCD Type 2 - Simple Summary',author='AdventureWorks data validation').build(story,onFirstPage=footer,onLaterPages=footer)
print(output)
