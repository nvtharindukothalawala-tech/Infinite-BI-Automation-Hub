import hashlib
import pytest
from src.account_report_dispatch import dispatch_verified_report
from src.account_delivery_tickets import claim_ticket
from src.whatsapp_gateway import WhatsAppGatewayConfig, get_dispatch_record

ID = '01234567-89ab-4cde-8123-456789abcdef'
GROUP = '123@g.us'
KEY = 'report-v1-2026-12-13-run-1'
PNG = b'\x89PNG\r\n\x1a\nfictional'

@pytest.fixture
def args(tmp_path):
    return dict(config=WhatsAppGatewayConfig(db_path=tmp_path/'test.db'), account_id=ID,
                group_id=GROUP, delivery_key=KEY, batch_id='fictional', caption='report',
                png=PNG, png_sha256=hashlib.sha256(PNG).hexdigest(), approved=True,
                source_confirmed=True, authorize=lambda: True)

@pytest.mark.parametrize('case', ['sent','no-claim','wrong-id','wrong-group','false-sent','exception','extra','missing-message'])
def test_dispatch(args, case):
    calls = []
    def transport(**request):
        calls.append(request)
        if case != 'no-claim':
            assert claim_ticket(args['config'], account_id=request['id'], group_id=request['groupId'], ticket=request['ticket'])
        if case == 'exception':
            raise RuntimeError('private error')
        result = dict(id=ID, groupId=GROUP, status='SENT', actualSent=True, messageId='fictional-receipt')
        if case == 'wrong-id': result['id'] = 'wrong'
        if case == 'wrong-group': result['groupId'] = '456@g.us'
        if case == 'false-sent': result['actualSent'] = False
        if case == 'extra': result['private'] = True
        if case == 'missing-message': del result['messageId']
        return result
    expected = 'SENT' if case == 'sent' else 'REVIEW_REQUIRED'
    assert dispatch_verified_report(**args, transport=transport) == expected
    row = get_dispatch_record(f'{KEY}:{GROUP}', args['config'].db_path)
    assert bool(row['actual_sent']) == (case == 'sent')
    assert dispatch_verified_report(**args, transport=transport) == 'REVIEW_REQUIRED'
    assert len(calls) == 1

@pytest.mark.parametrize('field', ['approved','source_confirmed','authorize'])
def test_denied(args, field):
    args[field] = (lambda: False) if field == 'authorize' else False
    with pytest.raises(ValueError):
        dispatch_verified_report(**args, transport=lambda **kw: pytest.fail('unexpected send'))
    assert not args['config'].db_path.exists()

def test_authorization_changed(args):
    checks = iter([True, False])
    args['authorize'] = lambda: next(checks)
    assert dispatch_verified_report(**args, transport=lambda **kw: pytest.fail('unexpected send')) == 'REVIEW_REQUIRED'
