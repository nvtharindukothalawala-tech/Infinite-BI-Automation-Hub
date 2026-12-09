import json
from pathlib import Path
from copy import deepcopy
import pytest
from openpyxl import load_workbook
from PIL import Image
from src.database import file_hash
from src.financial_report_review import (CONFIG,TEMPLATE,build_rows,write_excel,write_png,atv,warnings,REVIEW_LABEL)

@pytest.fixture
def example():
    cfg=json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    business=json.loads((CONFIG.parent/'business_mapping.json').read_text(encoding='utf-8-sig'))
    names=business['reporting_entities']
    raw={n:(10000,2,5000) for n in names}
    raw['Fit N Finish']=(-1250000,-1,0)
    def compare(members):
        c=sum(raw[n][0] for n in members); d=sum(raw[n][1] for n in members); f=sum(raw[n][2] for n in members)
        return dict(today_cents=c,today_bill_count=d,today_atv_cents=atv(c,d),yesterday_cents=f,delta_cents=c-f)
    groups={n:compare(m) for n,m in business['reporting_groups'].items()}
    entities={n:compare([n]) for n in names}
    def period(day,today):
        return dict(date=day,entities={n:dict(atv_review_required=today and n=='Fit N Finish',bill_count=raw[n][1]) for n in names},groups={n:dict(cross_entity_bill_collision=n=='GRAND TOTAL',atv_review_required=False,bill_count=1) for n in groups})
    report=dict(reconciled=True,bill_policy='PROVISIONAL_ENTITY_DISTINCT_SALES_MINUS_RETURN_BILLS',run_id=22,entities=entities,groups=groups,total=groups['GRAND TOTAL'],today=period('2026-12-09',True),yesterday=period('2026-12-08',False))
    return report,cfg

def test_subtotals_and_weighted_atv(example):
    r,c=example; rows=build_rows(r,c); assert rows[25][1][2]==atv(rows[25][1][0],rows[25][1][1]); assert rows[19][1][2] is None

def test_bad_subtotal_rejected(example):
    r,c=example; r['groups']['FASHION']['today_bill_count']+=1; r['groups']['FASHION']['today_atv_cents']=atv(r['groups']['FASHION']['today_cents'],r['groups']['FASHION']['today_bill_count'])
    with pytest.raises(ValueError,match='Subtotal mismatch'): build_rows(r,c)

def test_formula_report(example,tmp_path):
    r,c=example; p=tmp_path/'formula.xlsx'; before=file_hash(TEMPLATE); write_excel(p,r,build_rows(r,c),TEMPLATE,True)
    wb=load_workbook(p); ws=wb['Sheet1']; assert ws['D25'].value=='=D22+D23'; assert 'ROUND(C25/D25,2)' in ws['E25'].value; assert ws['G25'].value=='=C25-F25'; assert ws['B26'].value==REVIEW_LABEL; wb.close(); assert file_hash(TEMPLATE)==before

def test_values_and_warnings(example,tmp_path):
    r,c=example; p=tmp_path/'values.xlsx'; write_excel(p,r,build_rows(r,c),TEMPLATE,False)
    wb=load_workbook(p); ws=wb['Sheet1']; assert ws['E19'].value=='REVIEW'; assert ws['D19'].value==-1; assert ws['C25'].value==r['total']['today_cents']/100; assert not any(cell.data_type=='f' for row in ws.iter_rows() for cell in row); assert any('collision' in str(v) for row in wb['Review_Metadata'].values for v in row); wb.close()

def test_png(example,tmp_path):
    r,c=example; p=tmp_path/'report.png'; write_png(p,r,build_rows(r,c)); assert p.stat().st_size>1000
    with Image.open(p) as im: assert im.width==1970; im.verify()

def test_review_output_isolated(example,tmp_path,monkeypatch):
    import src.financial_report_review as mod
    r,c=example
    monkeypatch.setattr(mod,'preview_archive',lambda run,day:r)
    monkeypatch.setattr(mod.tempfile,'mkdtemp',lambda **kwargs:str(tmp_path))
    before=file_hash(TEMPLATE)
    assert mod.generate_review(22,'2026-12-09')==tmp_path
    assert {p.name for p in tmp_path.iterdir()}=={'REVIEW_formula.xlsx','REVIEW_values.xlsx','REVIEW_report.png'}
    assert file_hash(TEMPLATE)==before
