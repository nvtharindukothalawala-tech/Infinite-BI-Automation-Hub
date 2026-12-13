from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import pytest
from src import account_delivery_tickets as tickets
from src.whatsapp_gateway import WhatsAppGatewayConfig, inspect_report_duplicate, finalize_live_reservation

A='01234567-89ab-4cde-8123-456789abcdef'
B='11234567-89ab-4cde-8123-456789abcdef'
G='123@g.us'
K='report-v1-2026-12-13-run-1'
PNG=b'\x89PNG\r\n\x1a\nfictional'

@pytest.fixture
def config(tmp_path):
    return WhatsAppGatewayConfig(db_path=tmp_path/'test.db')

def issue(config, **changes):
    args=dict(account_id=A,group_id=G,delivery_key=K,batch_id='fictional',caption='Report',png=PNG,png_sha256=sha256(PNG).hexdigest(),approved=True,source_confirmed=True)
    args.update(changes)
    return tickets.issue_ticket(config, **args)

def claim(config, ticket, account=A, group=G):
    return tickets.claim_ticket(config,account_id=account,group_id=group,ticket=ticket)

def test_one_time(config):
    token=issue(config)
    assert len(token)==64
    assert inspect_report_duplicate(config,K,G)=='REVIEW_REQUIRED'
    assert claim(config,token)['png']==PNG
    assert claim(config,token) is None
    assert issue(config,account_id=B) is None

@pytest.mark.parametrize('changes',[dict(approved=False),dict(source_confirmed=False),dict(account_id='bad'),dict(group_id='bad'),dict(png_sha256='bad'),dict(caption=''),dict(delivery_key='bad')])
def test_invalid(config,changes):
    with pytest.raises(ValueError): issue(config,**changes)
    assert not config.db_path.exists()

def test_concurrent_issue(config):
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda i:issue(config,account_id=A if i%2 else B),range(8)))
    assert sum(x is not None for x in results)==1

def test_concurrent_claim(config):
    token=issue(config)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda _:claim(config,token),range(8)))
    assert sum(x is not None for x in results)==1

def test_identity(config):
    token=issue(config)
    assert claim(config,token,B) is None
    assert claim(config,token,group='456@g.us') is None
    assert claim(config,token) is not None

def test_expired(config,monkeypatch):
    token=issue(config)
    now=tickets.time.time()
    monkeypatch.setattr(tickets.time,'time',lambda:now+121)
    assert claim(config,token) is None
    assert issue(config) is None

def test_finalized(config):
    token=issue(config)
    finalize_live_reservation(config,f'{K}:{G}','REVIEW_REQUIRED')
    assert claim(config,token) is None
    assert issue(config) is None

def test_missing_db(config):
    assert claim(config,'a'*64) is None
    assert not config.db_path.exists()
