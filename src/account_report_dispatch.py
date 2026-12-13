"""Backend orchestration for a verified report; transport is injected.
No HTTP route or production transport is installed by this module.
"""
import hashlib

from src.account_delivery_tickets import issue_ticket, _digest
from src.whatsapp_gateway import connect_log_db, utc_now


def dispatch_verified_report(config, *, account_id, group_id, delivery_key,
                             batch_id, caption, png, png_sha256, approved,
                             source_confirmed, authorize, transport):
    """Caller must verify archive, financial rules and runtime before calling.

    authorize performs the final pre-ticket policy check. Transport must claim
    the ticket durably before sending. No retry is attempted on any outcome.
    """
    if approved is not True or source_confirmed is not True or authorize() is not True:
        raise ValueError('Delivery not authorized')
    ticket = issue_ticket(config, account_id=account_id, group_id=group_id,
                          delivery_key=delivery_key, batch_id=batch_id, caption=caption,
                          png=png, png_sha256=png_sha256, approved=approved,
                          source_confirmed=source_confirmed)
    key = f'{delivery_key}:{group_id}'
    if ticket is None:
        return 'REVIEW_REQUIRED'
    receipt = None
    try:
        if authorize() is True:
            receipt = transport(id=account_id, groupId=group_id, ticket=ticket)
    except Exception:
        pass
    conn = connect_log_db(config.db_path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('''SELECT t.claimed, r.status FROM whatsapp_v2_delivery_tickets t
            JOIN whatsapp_live_reservations r ON r.idempotency_key=t.reservation_key
            WHERE t.token_sha256=? AND t.reservation_key=? AND t.account_id=? AND t.group_id=?''',
            (_digest(ticket), key, account_id, group_id)).fetchone()
        if not row or row['status'] != 'IN_PROGRESS':
            return 'REVIEW_REQUIRED'
        sent = (row['claimed'] == 1 and isinstance(receipt, dict)
                and set(receipt) == {'id', 'groupId', 'status', 'actualSent', 'messageId'}
                and receipt['id'] == account_id and receipt['groupId'] == group_id
                and receipt['status'] == 'SENT' and receipt['actualSent'] is True
                and isinstance(receipt['messageId'], str)
                and 0 < len(receipt['messageId']) <= 512 and bool(receipt['messageId'].strip()))
        now = utc_now().isoformat()
        digest = hashlib.sha256(group_id.encode() + b'\0' + caption.strip().encode() + b'\0' + png).hexdigest()
        conn.execute('''INSERT INTO whatsapp_dispatch_log
            (idempotency_key,delivery_key,group_id,payload_sha256,dry_run,approved_by,
             service_accepted,actual_sent,message_id,status,error_message,attempt_count,created_at_utc,updated_at_utc)
            VALUES (?,?,?,?,0,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(idempotency_key) DO UPDATE SET payload_sha256=excluded.payload_sha256,
             dry_run=0,approved_by=excluded.approved_by,service_accepted=excluded.service_accepted,
             actual_sent=excluded.actual_sent,message_id=excluded.message_id,status=excluded.status,
             error_message=excluded.error_message,attempt_count=excluded.attempt_count,updated_at_utc=excluded.updated_at_utc
            WHERE whatsapp_dispatch_log.actual_sent=0 AND whatsapp_dispatch_log.dry_run=1''',
            (key, delivery_key, group_id, digest, 'manual-v2', int(sent), int(sent),
             receipt['messageId'] if sent else None, 'SENT' if sent else 'FAILED',
             None if sent else 'Delivery outcome unverified', 1, now, now))
        conn.execute('UPDATE whatsapp_v2_delivery_tickets SET png=NULL,claimed=1 WHERE token_sha256=?', (_digest(ticket),))
        conn.execute('UPDATE whatsapp_live_reservations SET status=?,updated_at_utc=? WHERE idempotency_key=?',
                     ('SENT' if sent else 'REVIEW_REQUIRED', now, key))
        conn.commit()
        return 'SENT' if sent else 'REVIEW_REQUIRED'
    finally:
        conn.close()
