from contextlib import closing
import json
import pytest
from src.database import connect_database, initialize_database, file_hash
from src.daily_financial_metrics import build_financial_comparison, FinancialMetricsError


@pytest.fixture
def snapshot(tmp_path):
    path = tmp_path / 'mapping.json'
    path.write_text(json.dumps({'schema_version':1,'approval_status':'pending_business_review',
      'location_mapping':{},'blocked_locations':{},
      'reporting_entities':{'A':{'sector':'Fashion','segment':'Fashion'},
                            'B':{'sector':'Non-Fashion','segment':'Non-Fashion'},
                            'C':{'sector':'Non-Fashion','segment':'Non-Fashion'}},
      'reporting_groups':{'FASHION':['A'],'NON FASHION':['B','C'],'GRAND TOTAL':['A','B','C']}}))
    with closing(connect_database(tmp_path/'test.db')) as db:
        initialize_database(db)
        db.execute('INSERT INTO pipeline_runs VALUES (1,?,?,?,?,?,?)',('a'*64,'b'*64,file_hash(path),'2026-12-09',4,2))
        db.execute('INSERT INTO pipeline_runs VALUES (2,?,?,?,?,?,?)',('c'*64,'b'*64,file_hash(path),'2026-12-09',1,0))
        db.executemany('INSERT INTO dim_date VALUES (?,?,?,?)',[('2026-12-08',2026,12,8),('2026-12-09',2026,12,9)])
        db.executemany('INSERT INTO dim_reporting_entity VALUES (?,?,?,?)',[(1,'A','Fashion','Fashion'),(2,'B','Non-Fashion','Non-Fashion'),(3,'C','Non-Fashion','Non-Fashion')])
        def sale(run,line,entity,day,bill,amount,vat):
            db.execute('''INSERT INTO fact_sales (run_id,source_line_no,entity_id,date_id,bill_no,transaction_at,source_location,product,sold_qty,sales_amount_cents,cost_amount_cents,vat_amount_cents,sales_including_vat_cents)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',(run,line,entity,day,bill,day,'Outlet','Product',1,amount,0,vat,amount+vat))
        sale(1,1,1,'2026-12-09','S1',10000,1800)
        sale(1,2,1,'2026-12-09','S1',5000,900)
        sale(1,3,2,'2026-12-09','S1',30000,0)
        sale(1,4,1,'2026-12-08','S2',20000,3600)
        sale(2,1,1,'2026-12-09','OTHER',99999,0)
        for line, entity, bill, code, amount in [(1,3,'RET','R1',1000),(2,3,'RET','R2',500)]:
            db.execute('''INSERT INTO fact_returns (run_id,source_line_no,entity_id,date_id,bill_no,return_code,created_at,source_warehouse,product,return_qty,return_amount_cents,cost_amount_cents)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',(1,line,entity,'2026-12-09',bill,code,'2026-12-09','Outlet','Product',1,amount,0))
        db.commit()
        yield db,path


def report(snapshot):
    db,path=snapshot
    return build_financial_comparison(db,1,'2026-12-09',path)


def test_vat_excluded_and_snapshot_isolation(snapshot):
    r=report(snapshot)
    assert r['total']['today_cents']==43500
    assert r['total']['yesterday_cents']==20000
    assert r['total']['delta_cents']==23500
    assert r['today']['total']['legacy_revenue_cents']==43500
    assert r['today']['total']['revenue_cents']==43500


def test_same_bill_multiple_lines(snapshot):
    r=report(snapshot)
    assert r['entities']['A']['today_bill_count']==1
    assert r['entities']['A']['today_atv_cents']==15000


def test_cross_entity_and_weighted_atv(snapshot):
    r=report(snapshot)
    assert r['total']['cross_entity_bill_collision'] is True
    assert r['total']['today_bill_count']==1
    assert r['total']['today_atv_cents']==43500
    assert r['today']['total']['sales_bill_count']==2


def test_returns_and_negative_count(snapshot):
    r=report(snapshot)
    c=r['today']['entities']['C']
    assert (c['return_bill_count'],c['return_code_count'],c['bill_count'])==(1,2,-1)
    assert c['atv_cents'] is None and c['atv_review_required']
    assert r['yesterday']['entities']['C']['atv_cents']==0


def test_zero_bill_nonzero_revenue(snapshot):
    r=report(snapshot)
    assert r['groups']['NON FASHION']['today_bill_count']==0
    assert r['groups']['NON FASHION']['today_atv_cents'] is None


def test_missing_vat_does_not_affect_revenue(snapshot):
    db,_=snapshot
    db.execute('UPDATE fact_sales SET vat_amount_cents=NULL,sales_including_vat_cents=NULL WHERE run_id=1 AND source_line_no=1')
    assert report(snapshot)['total']['today_cents']==43500


def test_mismatched_vat_does_not_affect_revenue(snapshot):
    db,_=snapshot
    db.execute('UPDATE fact_sales SET sales_including_vat_cents=123 WHERE run_id=1 AND source_line_no=1')
    assert report(snapshot)['total']['today_cents']==43500


def test_missing_date_fails(snapshot):
    db,path=snapshot
    with pytest.raises(FinancialMetricsError,match='Missing sales coverage'):
        build_financial_comparison(db,1,'2026-12-10',path)


def test_row_count_reconciliation(snapshot):
    db,_=snapshot
    db.execute('DELETE FROM fact_sales WHERE run_id=1 AND source_line_no=1')
    with pytest.raises(FinancialMetricsError,match='row count mismatch'):
        report(snapshot)


def test_archive_replay_preserves_live_database(tmp_path, monkeypatch):
    from openpyxl import Workbook
    from src.ingestion import SALES_COLUMNS, RETURNS_COLUMNS
    from src.database import load_database
    import src.daily_financial_metrics as mod
    day='2026-12-09'
    archive=tmp_path/'data'/'archive'/day/'test-batch'
    archive.mkdir(parents=True)
    mapping=archive/'business_mapping.json'
    mapping.write_text(json.dumps({'schema_version':1,'approval_status':'pending_business_review',
        'location_mapping':{'outlet':'A'},'blocked_locations':{},
        'reporting_entities':{'A':{'sector':'Fashion','segment':'Fashion'},'B':{'sector':'Non-Fashion','segment':'Non-Fashion'}},
        'reporting_groups':{'FASHION':['A'],'NON FASHION':['B'],'GRAND TOTAL':['A','B']}}))
    def write(path,headers,rows):
        wb=Workbook(); ws=wb.active; ws.title='Report'; ws.append(headers)
        for row in rows: ws.append([row.get(c) for c in headers])
        wb.save(path); wb.close()
    def sale(d,b):
        return {'Bill No':b,'Location':'Outlet','Product':'P','Date':d+' 09:00:00',
                'Delivery Amount':0,'Cost Price':20,'Sales Price':100,'Discount':0,'Sold Qty':1,
                'Cost Amount':20,'Sales Amount':100,'VAT Amount':18,'Total (incl. VAT)':118}
    sp=archive/'sales.xlsx'; rp=archive/'returns.xlsx'
    write(sp,SALES_COLUMNS+['VAT Amount','Total (incl. VAT)'],[sale('2026-12-08','S1'),sale(day,'S2')])
    write(rp,RETURNS_COLUMNS,[])
    dbpath=tmp_path/'analytics.db'
    load=load_database(database_path=dbpath,sales_path=sp,returns_path=rp,mapping_path=mapping)
    run_id=load['run_id']
    with closing(connect_database(dbpath)) as db:
        db.execute('UPDATE fact_sales SET vat_amount_cents=NULL,sales_including_vat_cents=NULL'); db.commit()
    (archive/'manifest.json').write_text(json.dumps({'run_id':run_id,'report_date':day,'status':'COMPLETED'}))
    before=file_hash(dbpath)
    monkeypatch.chdir(tmp_path); monkeypatch.setattr(mod,'DATABASE_PATH',dbpath)
    result=mod.preview_archive(run_id,day)
    assert result['total']['today_cents']==10000
    assert result['total']['today_bill_count']==1
    assert result['total']['today_atv_cents']==10000
    assert file_hash(dbpath)==before

def test_separate_daily_snapshots(snapshot):
    db, path = snapshot

    result = build_financial_comparison(
        db,
        run_id=2,
        report_date="2026-12-09",
        mapping_path=path,
        yesterday_run_id=1,
    )

    assert result["run_id"] == 2
    assert result["yesterday_run_id"] == 1
    assert result["total"]["today_cents"] == 99999
    assert result["total"]["yesterday_cents"] == 20000
    assert result["total"]["delta_cents"] == 79999
    assert result["total"]["today_bill_count"] == 1
    assert result["total"]["today_atv_cents"] == 99999
    assert result["reconciled"] is True


def test_default_two_day_snapshot_compatibility(snapshot):
    db, path = snapshot

    result = build_financial_comparison(
        db, 1, "2026-12-09", path
    )

    assert result["run_id"] == 1
    assert result["yesterday_run_id"] == 1
    assert result["total"]["today_cents"] == 43500
    assert result["total"]["yesterday_cents"] == 20000


def test_separate_snapshot_missing_historical_date(snapshot):
    db, path = snapshot

    with pytest.raises(
        FinancialMetricsError,
        match="Missing sales coverage",
    ):
        build_financial_comparison(
            db, 1, "2026-12-09", path,
            yesterday_run_id=2,
        )


def test_separate_snapshot_row_count_mismatch(snapshot):
    db, path = snapshot

    db.execute(
        "DELETE FROM fact_sales "
        "WHERE run_id=1 AND source_line_no=4"
    )

    with pytest.raises(
        FinancialMetricsError,
        match="Snapshot row count mismatch",
    ):
        build_financial_comparison(
            db, 2, "2026-12-09", path,
            yesterday_run_id=1,
        )
