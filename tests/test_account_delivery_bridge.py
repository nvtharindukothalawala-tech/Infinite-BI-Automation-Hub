import base64
import hashlib
import io
import json
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from backend.app.services import account_delivery_bridge as bridge
from backend.app.services.whatsapp_accounts import DELIVERY_FLAGS
from src.account_delivery_tickets import issue_ticket
from src.whatsapp_gateway import WhatsAppGatewayConfig

ID = '01234567-89ab-4cde-8123-456789abcdef'
GROUP = '123@g.us'
TOKEN = 'fictional-internal-' + 'a'*32
TICKET = 'a'*64
PNG = b'\x89PNG\r\n\x1a\nfictional'

@pytest.fixture(autouse=True)
def environment(monkeypatch):
    for flag in DELIVERY_FLAGS:
        monkeypatch.setenv(flag, 'false')
    for k,v in {'WHATSAPP_V2_ACCOUNT_MODE':'true','INFINITE_TRUSTED_WORKSTATION_MODE':'true',
                'INFINITE_LOCAL_REPORTING_ENABLED':'true','INFINITE_RUNTIME_PROFILE':'local',
                'WHATSAPP_V2_REPORT_DELIVERY_ENABLED':'true','WHATSAPP_INTERNAL_API_TOKEN':TOKEN,
                'WHATSAPP_SERVICE_URL':bridge.SERVICE_URL}.items():
        monkeypatch.setenv(k,v)
    monkeypatch.setattr(bridge.urllib.request, 'build_opener', Mock(side_effect=AssertionError('Unexpected HTTP')))


def test_claim_is_durable_and_serializable(tmp_path):
    config = WhatsAppGatewayConfig(db_path=tmp_path/'test.db')
    ticket = issue_ticket(config, account_id=ID, group_id=GROUP, delivery_key='report-v1-2026-12-13-run-1',
                          batch_id='fictional', caption='Report', png=PNG, png_sha256=hashlib.sha256(PNG).hexdigest(),
                          approved=True, source_confirmed=True)
    args = dict(id=ID, groupId=GROUP, ticket=ticket)
    with pytest.raises(HTTPException) as error:
        bridge.claim_delivery_payload(config, **args, internal_token='wrong')
    assert error.value.status_code == 401
    claim = bridge.claim_delivery_payload(config, **args, internal_token=TOKEN)
    assert base64.b64decode(claim['png']) == PNG
    assert json.loads(json.dumps(claim)) == claim
    with pytest.raises(HTTPException) as error:
        bridge.claim_delivery_payload(config, **args, internal_token=TOKEN)
    assert error.value.status_code == 409

@pytest.mark.parametrize('changes', [{}, {'id':'wrong'}, {'groupId':'456@g.us'}, {'actualSent':1}, {'messageId':''}, {'secret':'x'}, {'status':'UNKNOWN'}])
def test_receipt_contract(changes):
    expected = dict(id=ID,groupId=GROUP,status='SENT',actualSent=True,messageId='fictional')
    response = io.BytesIO(json.dumps({**expected, **changes}).encode()); response.status = 200
    opener = Mock(); opener.open.return_value = response
    build = bridge.urllib.request.build_opener; build.side_effect=None; build.return_value=opener
    actual = bridge.send_delivery_ticket(id=ID,groupId=GROUP,ticket=TICKET)
    assert actual == (expected if not changes else dict(id=ID,groupId=GROUP,status='REVIEW_REQUIRED',actualSent=False))
    req = opener.open.call_args.args[0]
    assert req.full_url == f'{bridge.SERVICE_URL}{bridge.ACCOUNT_PATH}/{ID}/delivery/send'
    assert json.loads(req.data) == dict(groupId=GROUP,ticket=TICKET)
    assert req.get_header('X-whatsapp-token') == TOKEN
    assert opener.open.call_count == 1


def test_disabled_no_http_or_claim(monkeypatch,tmp_path):
    monkeypatch.setenv('WHATSAPP_V2_REPORT_DELIVERY_ENABLED','false')
    config=WhatsAppGatewayConfig(db_path=tmp_path/'test.db')
    for run in (lambda:bridge.send_delivery_ticket(id=ID,groupId=GROUP,ticket=TICKET),
                lambda:bridge.claim_delivery_payload(config,id=ID,groupId=GROUP,ticket=TICKET,internal_token=TOKEN)):
        with pytest.raises(HTTPException) as error: run()
        assert error.value.status_code == 403
    bridge.urllib.request.build_opener.assert_not_called()
    assert not config.db_path.exists()


def test_timeout_is_not_retried():
    opener=Mock(); opener.open.side_effect=TimeoutError('secret')
    build=bridge.urllib.request.build_opener; build.side_effect=None; build.return_value=opener
    assert bridge.send_delivery_ticket(id=ID,groupId=GROUP,ticket=TICKET)['status']=='REVIEW_REQUIRED'
    assert opener.open.call_count==1
