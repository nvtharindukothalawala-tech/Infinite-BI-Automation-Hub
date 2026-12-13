"""Loopback delivery bridge primitives; no public route or sender is installed here."""
import base64
import hmac
import json
import urllib.request
from urllib.error import HTTPError

from fastapi import HTTPException
from backend.app.services.whatsapp_accounts import (
    _configuration, v2_report_delivery_requested, SERVICE_URL, ACCOUNT_PATH, NoRedirectHandler,
)
from src.account_delivery_tickets import ACCOUNT, GROUP, TICKET, _valid, claim_ticket


def _enabled():
    token = _configuration()
    if not v2_report_delivery_requested():
        raise HTTPException(403, 'Account delivery disabled.')
    return token


def _valid_request(id, groupId, ticket):
    return (_valid(ACCOUNT, id, 36) and _valid(GROUP, groupId, 100)
            and _valid(TICKET, ticket, 64))


def claim_delivery_payload(config, *, id, groupId, ticket, internal_token):
    """Only a protected internal route may expose this to the Node service."""
    expected = _enabled()
    if (not isinstance(internal_token, str) or not internal_token.isascii()
            or not hmac.compare_digest(expected, internal_token)):
        raise HTTPException(401, 'Unauthorized.')
    if not _valid_request(id, groupId, ticket):
        raise HTTPException(400, 'Invalid delivery request.')
    claim = claim_ticket(config, account_id=id, group_id=groupId, ticket=ticket)
    if claim is None:
        raise HTTPException(409, 'Delivery authorization unavailable.')
    return {**claim, 'png': base64.b64encode(claim['png']).decode('ascii')}


def send_delivery_ticket(*, id, groupId, ticket):
    """Send exactly one request to the fixed local Node endpoint; never retry."""
    token = _enabled()
    if not _valid_request(id, groupId, ticket):
        raise HTTPException(400, 'Invalid delivery request.')
    request = urllib.request.Request(
        SERVICE_URL + ACCOUNT_PATH + f'/{id}/delivery/send',
        data=json.dumps({'groupId': groupId, 'ticket': ticket}).encode('utf-8'),
        headers={'Accept': 'application/json', 'Content-Type': 'application/json',
                 'X-WhatsApp-Token': token}, method='POST')
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirectHandler())
        with opener.open(request, timeout=75) as response:
            raw = response.read(8193)
            if response.status != 200 or len(raw) > 8192:
                raise ValueError('Invalid receipt')
            receipt = json.loads(raw.decode('utf-8'))
        if not isinstance(receipt, dict) or receipt.get('id') != id or receipt.get('groupId') != groupId:
            raise ValueError('Invalid receipt')
        if (set(receipt) == {'id', 'groupId', 'status', 'actualSent', 'messageId'}
                and receipt['status'] == 'SENT' and receipt['actualSent'] is True
                and isinstance(receipt['messageId'], str) and receipt['messageId'].strip()
                and len(receipt['messageId']) <= 512):
            return receipt
        if (set(receipt) == {'id', 'groupId', 'status', 'actualSent'}
                and receipt['status'] == 'REVIEW_REQUIRED' and receipt['actualSent'] is False):
            return receipt
        raise ValueError('Invalid receipt')
    except HTTPError as error:
        error.close()
    except Exception:
        pass
    return {'id': id, 'groupId': groupId, 'status': 'REVIEW_REQUIRED', 'actualSent': False}
