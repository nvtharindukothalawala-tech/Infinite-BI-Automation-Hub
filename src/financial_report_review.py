"""Generate isolated review-only Excel and PNG reports from verified archive replay."""
import argparse
from copy import copy
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import json
import os
import tempfile
from openpyxl import Workbook, load_workbook
from openpyxl.workbook.properties import CalcProperties
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image, ImageDraw, ImageFont
from src.daily_financial_metrics import preview_archive
from src.database import file_hash

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'data/templates/daily_update_template.xlsx'
CONFIG = ROOT / 'config/excel_report.json'
SUBTOTALS = {5:(2,3,4),12:(7,8,9,10,11),15:(12,4),16:(2,3),22:(5,12),23:(17,18,19),25:(22,23)}
HEADERS = ('Reporting Unit', "Today's Revenue", 'Bill Count', 'ATV', "Yesterday's Revenue", 'Delta')
COLORS = {2:'#D9D9D9',3:'#CFE2F3',4:'#FFE599',5:'#FFFF00',7:'#F9CB9C',8:'#CFE2F3',9:'#EAD1DC',10:'#FFF2CC',11:'#D9EAD3',12:'#FFFF00',15:'#D9D9D9',16:'#D9D9D9',17:'#C9DAF8',18:'#F4CCCC',19:'#FFE599',22:'#A64D79',23:'#666666',25:'#3C78D8'}
MONEY_FORMAT = '#,##0.00;[Red]-#,##0.00;0.00'
REVIEW_LABEL = 'REVIEW ONLY - NOT FOR DISTRIBUTION'


def atv(revenue, bills):
    if bills > 0:
        return int((Decimal(revenue)/bills).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    return 0 if bills == 0 and revenue == 0 else None


def build_rows(report, config):
    if not report['reconciled'] or report['bill_policy'] != 'PROVISIONAL_ENTITY_DISTINCT_SALES_MINUS_RETURN_BILLS':
        raise ValueError('Unexpected or unreconciled review metrics.')
    if config['report_range'] != 'A1:E25' or config['worksheet'] != 'Sheet1':
        raise ValueError('Unexpected original report configuration.')
    rows = {}
    for key, source in [('entity_cells','entities'),('group_cells','groups')]:
        for cell, name in config[key].items():
            n = int(cell[1:]); v = report[source][name]
            if n in rows or not cell.startswith('C'):
                raise ValueError('Conflicting report assignment.')
            values = tuple(v[k] for k in ('today_cents','today_bill_count','today_atv_cents','yesterday_cents','delta_cents'))
            c,d,e,f,g = values
            if any(type(x) is not int for x in (c,d,f,g)) or e != atv(c,d) or g != c-f:
                raise ValueError(f'Invalid financial row {n}.')
            rows[n] = (name, values)
    for n, members in SUBTOTALS.items():
        for index in (0,1,3,4):
            if rows[n][1][index] != sum(rows[m][1][index] for m in members):
                raise ValueError(f'Subtotal mismatch: {n}, field {index}.')
    if rows[25][0] != 'GRAND TOTAL' or rows[25][1] != tuple(report['total'][k] for k in ('today_cents','today_bill_count','today_atv_cents','yesterday_cents','delta_cents')):
        raise ValueError('Grand total mismatch.')
    return rows


def warnings(report):
    result = []
    for period in ('today','yesterday'):
        day = report[period]['date']
        for name, v in report[period]['entities'].items():
            if v['atv_review_required']:
                result.append(f"{day} {name}: bill count {v['bill_count']}; ATV undefined.")
        for name,v in report[period]['groups'].items():
            if v['cross_entity_bill_collision']:
                result.append(f'{day} {name}: cross-entity bill identifier collision.')
            if v['atv_review_required']:
                result.append(f"{day} {name}: bill count {v['bill_count']}; ATV undefined.")
    return result


def formula_for(col, n):
    if col in 'CDF' and n in SUBTOTALS:
        return '='+'+'.join(f'{col}{m}' for m in SUBTOTALS[n])
    if col == 'E':
        return f'=IF(D{n}>0,ROUND(C{n}/D{n},2),IF(AND(D{n}=0,C{n}=0),0,"REVIEW"))'
    if col == 'G':
        return f'=C{n}-F{n}'
    return None


def money_value(cents):
    return 'REVIEW' if cents is None else float(Decimal(cents)/100)


def write_excel(path, report, rows, template, formulas, *, approved=False):
    status_label = "INTERNAL DAILY FINANCIAL REPORT" if approved else REVIEW_LABEL
    original = load_workbook(template, data_only=False)
    wb = Workbook()
    try:
        source = original['Sheet1']; ws = wb.active; ws.title = 'Sheet1'
        # Copy only the visible original report styles; never copy legacy source/helper data.
        for n in range(1,26):
            for dst,src in enumerate((1,2,3,3,3,4,5),1):
                a,b=source.cell(n,src),ws.cell(n,dst)
                for attr in ('font','fill','border','alignment','protection'):
                    setattr(b,attr,copy(getattr(a,attr)))
            ws.row_dimensions[n].height = max(source.row_dimensions[n].height or 15, 20)
        ws['B1'] = ('Gross ' if approved else 'REVIEW ')+report['today']['date']
        for c,h in enumerate(HEADERS[1:],3):
            ws.cell(1,c,h); ws.cell(1,c).alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
        ws.row_dimensions[1].height=32
        for n,(label,values) in rows.items():
            ws.cell(n,1,'F' if formulas and n in SUBTOTALS else 'M' if formulas else 'V')
            ws.cell(n,2,label)
            for col,v in zip('CDEFG',values):
                cell=ws[f'{col}{n}']; formula=formula_for(col,n) if formulas else None
                cell.value=formula if formula else v if col=='D' else money_value(v)
                cell.number_format='0;[Red]-0;0' if col=='D' else MONEY_FORMAT
        ws['B14']='TOTAL BY BRAND:'; ws['B21']='SECTOR:'
        for c,w in zip('ABCDEFG',(4,43,20,13,18,22,20)):
            ws.column_dimensions[c].width=w
        ws.print_area='A1:G30'; ws.freeze_panes='C2'
        for n,line in enumerate((status_label,'Revenue: Sales Amount minus return Sale Amount (excl. VAT).', 'Bill policy provisional: distinct sales bills minus return bills per entity.', 'Export completeness not verified; see Review_Metadata for warnings.',f"Snapshot {report['run_id']} | Yesterday: {report['yesterday']['date']}"),26):
            ws.merge_cells(start_row=n,start_column=2,end_row=n,end_column=7)
            ws.cell(n,2,line); ws.cell(n,2).font=Font(bold=n==26,color='B91C1C' if n==26 else '475569',size=11)
            ws.row_dimensions[n].height=18
        meta=wb.create_sheet('Review_Metadata'); meta.append(['Field','Value'])
        for key,value in [('Status',status_label),('Snapshot ID',report['run_id']),('Today',report['today']['date']),('Yesterday',report['yesterday']['date']),('Revenue basis','VAT-exclusive sales less return Sale Amount'),('Bill policy',report['bill_policy']),('Source completeness','NOT VERIFIED'),('Business approval','DISTRIBUTION APPROVED' if approved else 'PENDING'),('Review generated (Sri Lanka)',datetime.now(timezone(timedelta(hours=5,minutes=30))).isoformat(timespec='seconds'))]:
            meta.append([key,value])
        for line in warnings(report): meta.append(['Warning',line])
        meta.column_dimensions['A'].width=32; meta.column_dimensions['B'].width=95
        wb.calculation=CalcProperties(calcMode='auto',fullCalcOnLoad=True,forceFullCalc=True)
        wb.save(path)
    finally:
        original.close(); wb.close()
    verify_excel(path,rows,formulas,approved=approved)


def verify_excel(path,rows,formulas,*,approved=False):
    status_label = "INTERNAL DAILY FINANCIAL REPORT" if approved else REVIEW_LABEL
    wb=load_workbook(path,data_only=False)
    try:
        ws=wb['Sheet1']
        for n,(label,values) in rows.items():
            if ws[f'B{n}'].value!=label: raise ValueError('Label mismatch.')
            for col,v in zip('CDEFG',values):
                formula=formula_for(col,n) if formulas else None
                expected=formula if formula else v if col=='D' else money_value(v)
                if ws[f'{col}{n}'].value != expected: raise ValueError(f'Output mismatch: {col}{n}')
        if ws['B26'].value != status_label or ws.max_column != 7: raise ValueError('Missing review label or unexpected columns.')
    finally: wb.close()


def font(size,bold=False):
    for name in [str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/('arialbd.ttf' if bold else 'arial.ttf')), 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf']:
        try: return ImageFont.truetype(name,size)
        except OSError: pass
    return ImageFont.load_default()


def write_png(path,report,rows,*,approved=False):
    status_label = "INTERNAL DAILY FINANCIAL REPORT" if approved else REVIEW_LABEL
    xs=(20,610,910,1080,1310,1630,1950); top=132; rh=52
    notes=[status_label,f"Snapshot {report['run_id']} | {report['today']['date']} vs {report['yesterday']['date']} | LKR",'VAT-exclusive sales less returns. Available today vs full recorded yesterday.',('Source export completeness not independently verified.' if approved else 'Bill counts provisional; export completeness and business approval pending.')]+warnings(report)
    footer=top+25*rh+15; height=footer+len(notes)*33+20
    with Image.new('RGB',(1970,height),'white') as im:
        draw=ImageDraw.Draw(im)
        draw.rectangle((0,0,1970,top-10),fill='#17263B')
        draw.text((20,15),'INFINITE BI | Daily financial report' if approved else 'INFINITE BI | Daily financial review',font=font(38,True),fill='white')
        draw.text((20,67),status_label,font=font(27,True),fill='#BBF7D0' if approved else '#FCA5A5')
        def cell(i,n,label,bg,fg,bold=False):
            y=top+(n-1)*rh; draw.rectangle((xs[i],y,xs[i+1],y+rh),fill=bg,outline='#D1D5DB')
            size=27
            while size>=14 and draw.textlength(label,font=font(size,bold))>xs[i+1]-xs[i]-24: size-=1
            if size<14: raise ValueError('Report text too wide.')
            draw.text((xs[i]+12 if i==0 else xs[i+1]-12,y+rh/2),label,font=font(size,bold),fill=fg,anchor='lm' if i==0 else 'rm')
        for i,h in enumerate(HEADERS): cell(i,1,h,('#FFFF00','#38761D','#38761D','#38761D','#BF9000','#B45F06')[i],'#111111' if i==0 else 'white',True)
        for n in range(2,26):
            name,values=rows.get(n,({14:'TOTAL BY BRAND:',21:'SECTOR:'}.get(n,''),None))
            bold=n in (*SUBTOTALS,14,21); dark=n in (22,23,25); base=COLORS.get(n,'#FFFFFF')
            cell(0,n,name,base,'white' if dark else '#111111',bold)
            for i in range(1,6):
                v=values[i-1] if values else None
                label='' if values is None else 'REVIEW' if v is None else f'{v:,}' if i==2 else f'{Decimal(v)/100:,.2f}'
                bg=base if bold else ('#FFF2CC','#FFF2CC','#FFF2CC','#D9EAD3','#F4CCCC')[i-1] if values else '#FFFFFF'
                cell(i,n,label,bg,'white' if dark else '#B00000' if v is None or v<0 else '#111111',bold)
        for i,line in enumerate(notes):
            draw.text((20,footer+i*33),line,font=font(24,i==0),fill='#B91C1C' if i==0 or i>=4 else '#475569')
        im.save(path,format='PNG')
    with Image.open(path) as im: im.verify()


def generate_review(run_id,day):
    report=preview_archive(run_id,day)
    config=json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    rows=build_rows(report,config)
    before=file_hash(TEMPLATE)
    # Separate, newly created directory in OS temp: never an archive or delivery path.
    out=Path(tempfile.mkdtemp(prefix=f'IBV_financial_review_{day}_run_{run_id}_'))
    try:
        write_excel(out/'REVIEW_formula.xlsx',report,rows,TEMPLATE,True)
        write_excel(out/'REVIEW_values.xlsx',report,rows,TEMPLATE,False)
        write_png(out/'REVIEW_report.png',report,rows)
        if file_hash(TEMPLATE)!=before: raise ValueError('Template changed during generation.')
    except Exception:
        for name in ('REVIEW_formula.xlsx','REVIEW_values.xlsx','REVIEW_report.png'):
            (out/name).unlink(missing_ok=True)
        out.rmdir(); raise
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--run-id',type=int,required=True); p.add_argument('--date',required=True); args=p.parse_args()
    out=generate_review(args.run_id,args.date)
    print('REVIEW ONLY: formulas, values and PNG verified. No live outputs or database changed.')
    print('Review files:',out)
    if os.name=='nt': os.startfile(str(out))

if __name__=='__main__': main()
