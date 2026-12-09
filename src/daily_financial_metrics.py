"""VAT-inclusive daily reporting metrics (review only until policy approval).
Existing report generation and historical snapshots are not changed.
"""
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import argparse
import json
import sqlite3
import tempfile

from src.database import file_hash, load_database, connect_database, DATABASE_PATH
from src.mapping import load_mapping_config, CONFIG_PATH
from src.revenue import validate_run, validate_financial_signs
from src.reporting import validate_snapshot_config


class FinancialMetricsError(ValueError):
    pass


def summarize(records):
    """Add entity-scoped distinct bill counts; surface cross-entity collisions."""
    sales_ids = set()
    return_ids = set()
    sales_count = return_count = return_codes = legacy = vat = inclusive = 0
    collision = False
    for r in records:
        legacy += r['sales'] - r['returns']
        vat += r['vat']
        inclusive += r['inclusive'] - r['returns']
        sales_count += len(r['sales_ids'])
        return_count += len(r['return_ids'])
        return_codes += len(r['return_codes'])
        collision |= bool(sales_ids & r['sales_ids'] or return_ids & r['return_ids'])
        sales_ids.update(r['sales_ids'])
        return_ids.update(r['return_ids'])
    net = sales_count - return_count
    atv = (int((Decimal(inclusive) / net).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
           if net > 0 else (0 if net == 0 and inclusive == 0 else None))
    return dict(legacy_revenue_cents=legacy, vat_cents=vat, revenue_cents=inclusive,
                sales_bill_count=sales_count, return_bill_count=return_count,
                return_code_count=return_codes, bill_count=net, atv_cents=atv,
                cross_entity_bill_collision=collision,
                atv_review_required=atv is None)


def empty_record():
    return dict(sales=0, returns=0, vat=0, inclusive=0,
                sales_ids=set(), return_ids=set(), return_codes=set())


def calculate_day(connection, run_id, day, config):
    """Read one date of one validated snapshot; missing VAT is never zero."""
    day = date.fromisoformat(day).isoformat()
    records = {name: empty_record() for name in config['reporting_entities']}
    columns = {r[1] for r in connection.execute('PRAGMA table_info(fact_sales)')}
    if not {'vat_amount_cents', 'sales_including_vat_cents'} <= columns:
        raise FinancialMetricsError('VAT fields not available in this database.')
    def record(name, sector, segment):
        spec = config['reporting_entities'].get(name)
        if not spec or spec['sector'] != sector or spec['segment'] != segment:
            raise FinancialMetricsError('Snapshot classification differs from mapping.')
        return records[name]
    sales_rows = 0
    for name, sector, segment, bill, amount, vat, inclusive in connection.execute('''
        SELECT e.entity_name, e.sector, e.segment, s.bill_no,
               s.sales_amount_cents, s.vat_amount_cents, s.sales_including_vat_cents
        FROM fact_sales s JOIN dim_reporting_entity e ON e.entity_id=s.entity_id
        WHERE s.run_id=? AND s.date_id=?''', (run_id, day)):
        sales_rows += 1
        if vat is None or inclusive is None:
            raise FinancialMetricsError('VAT unavailable for this snapshot/date; verified source replay required.')
        if any(type(v) is not int for v in (amount, vat, inclusive)) or amount + vat != inclusive or inclusive < 0:
            raise FinancialMetricsError('Invalid VAT-inclusive financial values.')
        if not bill.strip():
            raise FinancialMetricsError('Blank sales bill identifier.')
        r = record(name, sector, segment)
        r['sales'] += amount; r['vat'] += vat; r['inclusive'] += inclusive
        r['sales_ids'].add(bill)
    if sales_rows == 0:
        raise FinancialMetricsError(f'Missing sales coverage for {day}; no zero-day assumption.')
    for name, sector, segment, bill, code, amount in connection.execute('''
        SELECT e.entity_name, e.sector, e.segment, r.bill_no, r.return_code, r.return_amount_cents
        FROM fact_returns r JOIN dim_reporting_entity e ON e.entity_id=r.entity_id
        WHERE r.run_id=? AND r.date_id=?''', (run_id, day)):
        if not bill.strip() or not code.strip():
            raise FinancialMetricsError('Blank return bill or return code.')
        r = record(name, sector, segment)
        r['returns'] += amount; r['return_ids'].add(bill); r['return_codes'].add(code)
    entities = {n: summarize([r]) for n,r in records.items()}
    groups = {n: summarize([records[m] for m in members])
              for n,members in config['reporting_groups'].items()}
    total = summarize(list(records.values()))
    definitions = config['reporting_groups']
    if set(definitions.get('GRAND TOTAL', [])) != set(records):
        raise FinancialMetricsError('Grand total does not cover all entities.')
    fashion = set(definitions.get('FASHION', [])); other = set(definitions.get('NON FASHION', []))
    if (fashion != {n for n,s in config['reporting_entities'].items() if s['sector']=='Fashion'}
        or other != {n for n,s in config['reporting_entities'].items() if s['sector']=='Non-Fashion'}
        or fashion & other or fashion | other != set(records)):
        raise FinancialMetricsError('Invalid sector coverage.')
    for key in ('legacy_revenue_cents','vat_cents','revenue_cents','sales_bill_count','return_bill_count','bill_count'):
        if not (sum(r[key] for r in entities.values()) == total[key] == groups['GRAND TOTAL'][key]
                == groups['FASHION'][key] + groups['NON FASHION'][key]):
            raise FinancialMetricsError(f'Financial reconciliation failed: {key}')
    expected = connection.execute('''SELECT COALESCE(SUM(sales_including_vat_cents),0)
        FROM fact_sales WHERE run_id=? AND date_id=?''',(run_id,day)).fetchone()[0]
    expected -= connection.execute('''SELECT COALESCE(SUM(return_amount_cents),0)
        FROM fact_returns WHERE run_id=? AND date_id=?''',(run_id,day)).fetchone()[0]
    if expected != total['revenue_cents']:
        raise FinancialMetricsError('Direct SQL reconciliation failed.')
    return dict(date=day, entities=entities, groups=groups, total=total)


def build_financial_comparison(connection, run_id, report_date, mapping_path=CONFIG_PATH):
    """Provisional metrics for integration with the future report generators."""
    digest = validate_snapshot_config(connection, run_id, mapping_path)
    run = validate_run(connection, run_id)
    validate_financial_signs(connection, run_id)
    for table, count in [('fact_sales',run[1]),('fact_returns',run[2])]:
        if connection.execute(f'SELECT COUNT(*) FROM {table} WHERE run_id=?',(run_id,)).fetchone()[0] != count:
            raise FinancialMetricsError('Snapshot row count mismatch.')
    config = load_mapping_config(mapping_path)
    day = date.fromisoformat(report_date)
    today = calculate_day(connection,run_id,day.isoformat(),config)
    yesterday = calculate_day(connection,run_id,(day-timedelta(days=1)).isoformat(),config)
    def compare(t,y):
        return dict(today_cents=t['revenue_cents'], yesterday_cents=y['revenue_cents'],
                    delta_cents=t['revenue_cents']-y['revenue_cents'],
                    today_bill_count=t['bill_count'], today_atv_cents=t['atv_cents'],
                    today_sales_bill_count=t['sales_bill_count'], today_return_bill_count=t['return_bill_count'],
                    today_atv_review_required=t['atv_review_required'],
                    cross_entity_bill_collision=t['cross_entity_bill_collision'] or y['cross_entity_bill_collision'])
    if file_hash(mapping_path) != digest:
        raise FinancialMetricsError('Mapping changed during calculation.')
    return dict(run_id=run_id, today=today, yesterday=yesterday,
                entities={n: compare(t,yesterday['entities'][n]) for n,t in today['entities'].items()},
                groups={n: compare(t,yesterday['groups'][n]) for n,t in today['groups'].items()},
                total=compare(today['total'],yesterday['total']),
                bill_policy='PROVISIONAL_ENTITY_DISTINCT_SALES_MINUS_RETURN_BILLS',
                source_completeness_verified=False, reconciled=True)


def find_archive(root, run_id, day, hashes):
    for p in sorted((root/'data'/'archive'/day).glob('*/manifest.json'),reverse=True):
        m=json.loads(p.read_text(encoding='utf-8-sig'))
        if m.get('run_id') != run_id or m.get('report_date') != day or m.get('status') != 'COMPLETED':
            continue
        paths=tuple(p.parent/name for name in ('sales.xlsx','returns.xlsx','business_mapping.json'))
        if all(p.is_file() for p in paths) and tuple(map(file_hash,paths)) == hashes:
            return paths
    raise FinancialMetricsError('No completed archive matches original snapshot hashes.')


def legacy_rows(connection, run_id, table):
    fields={'fact_sales':'f.transaction_at,f.source_location,f.product,f.sales_channel,f.payment_method,f.sold_qty,f.sales_amount_cents,f.cost_amount_cents',
            'fact_returns':'f.return_code,f.created_at,f.source_warehouse,f.product,f.return_qty,f.return_amount_cents,f.cost_amount_cents'}[table]
    return [tuple(r) for r in connection.execute(f'''SELECT f.source_line_no,f.date_id,f.bill_no,e.entity_name,e.sector,e.segment,{fields}
        FROM {table} f JOIN dim_reporting_entity e ON e.entity_id=f.entity_id
        WHERE f.run_id=? ORDER BY f.source_line_no''',(run_id,))]


def preview_archive(run_id, day):
    """Replay exact archive in a temporary SQLite DB; never write live data."""
    day=date.fromisoformat(day).isoformat()
    with closing(sqlite3.connect(DATABASE_PATH.resolve().as_uri()+'?mode=ro',uri=True)) as original:
        original.execute('PRAGMA query_only=ON'); original.execute('BEGIN')
        row=original.execute('SELECT sales_sha256,returns_sha256,mapping_sha256,sales_row_count,returns_row_count FROM pipeline_runs WHERE run_id=?',(run_id,)).fetchone()
        if row is None:
            raise FinancialMetricsError('Original snapshot not found.')
        paths=find_archive(Path.cwd(),run_id,day,tuple(row[:3]))
        with tempfile.TemporaryDirectory(prefix='ibv_financial_preview_') as tmp:
            target=Path(tmp)/'preview.db'
            loaded=load_database(database_path=target,sales_path=paths[0],returns_path=paths[1],mapping_path=paths[2])
            if (loaded['sales_rows'],loaded['returns_rows']) != tuple(row[3:]):
                raise FinancialMetricsError('Replay row counts differ.')
            new_run=loaded['run_id']
            with closing(connect_database(target)) as replay:
                replay.execute('BEGIN')
                for table in ('fact_sales','fact_returns'):
                    if legacy_rows(original,run_id,table) != legacy_rows(replay,new_run,table):
                        raise FinancialMetricsError(f'Legacy row replay mismatch: {table}')
                result=build_financial_comparison(replay,new_run,day,paths[2])
                if tuple(map(file_hash,paths)) != tuple(row[:3]):
                    raise FinancialMetricsError('Archive changed during replay.')
            result['run_id']=run_id
            return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id',type=int,required=True)
    parser.add_argument('--date',required=True)
    args=parser.parse_args()
    result=preview_archive(args.run_id,args.date)
    print(f'REVIEW ONLY | Original snapshot {args.run_id} | Exact archive replay and legacy rows MATCHED')
    print('Unit | Today LKR | Bills | ATV LKR | Yesterday LKR | Delta LKR')
    def money(value):
        return 'REVIEW' if value is None else f'{Decimal(value)/100:,.2f}'
    for name,r in list(result['entities'].items())+list(result['groups'].items()):
        print(f"{name} | {money(r['today_cents'])} | {r['today_bill_count']} | {money(r['today_atv_cents'])} | {money(r['yesterday_cents'])} | {money(r['delta_cents'])}")
        if r['cross_entity_bill_collision']:
            print('  REVIEW: Cross-entity bill identifier collision (one or both dates).')
    for period in ('today','yesterday'):
        for n,r in result[period]['entities'].items():
            if r['atv_review_required']:
                print(f"  REVIEW: {result[period]['date']} {n}: bill count {r['bill_count']}, ATV undefined.")
    print('Provisional policy: distinct sales Bill No minus distinct return Bill No per entity; group counts sum entities.')
    print('Live database, archive, report files and WhatsApp delivery unchanged. Temporary replay removed.')


if __name__=='__main__':
    main()
