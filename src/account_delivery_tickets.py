"""Internal durable ticket primitives. Not exposed by an HTTP route."""
import hashlib
import re
import secrets
import time

from src.whatsapp_gateway import connect_log_db, init_gateway_db, utc_now

ACCOUNT = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}")
GROUP = re.compile(r"[0-9]+(?:-[0-9]+)?@g\.us")
TICKET = re.compile(r"[a-f0-9]{64}")
REPORT = re.compile(r"report-v1-\d{4}-\d{2}-\d{2}-run-[1-9][0-9]*")


def _valid(pattern, value, limit):
    return isinstance(value, str) and len(value) <= limit and pattern.fullmatch(value) is not None


def _digest(ticket):
    return hashlib.sha256(ticket.encode('ascii')).hexdigest()


def _schema(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS whatsapp_live_reservations (
        idempotency_key TEXT PRIMARY KEY, status TEXT NOT NULL,
        created_at_utc TEXT NOT NULL, updated_at_utc TEXT NOT NULL)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS whatsapp_v2_delivery_tickets (
        token_sha256 TEXT PRIMARY KEY, reservation_key TEXT UNIQUE NOT NULL,
        account_id TEXT NOT NULL, group_id TEXT NOT NULL, batch_id TEXT NOT NULL,
        caption TEXT NOT NULL, png BLOB, png_sha256 TEXT NOT NULL,
        expires_at REAL NOT NULL, claimed INTEGER NOT NULL DEFAULT 0)''')


def issue_ticket(config, *, account_id, group_id, delivery_key, batch_id, caption,
                 png, png_sha256, approved, source_confirmed):
    """Only call after archive, financial and destination verification."""
    if not (_valid(ACCOUNT, account_id, 36) and _valid(GROUP, group_id, 100)
            and _valid(REPORT, delivery_key, 200) and group_id not in config.allowed_group_ids
            and isinstance(batch_id, str) and 0 < len(batch_id.strip()) <= 160
            and isinstance(caption, str) and 0 < len(caption.strip()) <= 500
            and isinstance(png, bytes) and 8 < len(png) <= 10 * 1024 * 1024
            and png.startswith(b'\x89PNG\r\n\x1a\n')
            and hashlib.sha256(png).hexdigest() == png_sha256
            and approved is True and source_confirmed is True):
        raise ValueError('Invalid delivery authorization')
    if len(caption) > 500 or len(batch_id) > 160:
        raise ValueError('Invalid delivery authorization')
    key = f'{delivery_key}:{group_id}'
    init_gateway_db(config.db_path)
    conn = connect_log_db(config.db_path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        # Clear expired image copies without releasing any reservation.
        conn.execute('UPDATE whatsapp_v2_delivery_tickets SET png=NULL WHERE expires_at <= ?', (time.time(),))
        row = conn.execute('SELECT actual_sent, dry_run, status, message_id FROM whatsapp_dispatch_log WHERE idempotency_key=?', (key,)).fetchone()
        if row and (row['actual_sent'] or row['dry_run'] != 1):
            return None
        if conn.execute('SELECT 1 FROM whatsapp_live_reservations WHERE idempotency_key=?', (key,)).fetchone():
            return None
        ticket = secrets.token_hex(32)
        now = utc_now().isoformat()
        conn.execute('INSERT INTO whatsapp_live_reservations VALUES (?, ?, ?, ?)', (key, 'IN_PROGRESS', now, now))
        conn.execute('''INSERT INTO whatsapp_v2_delivery_tickets
            (token_sha256,reservation_key,account_id,group_id,batch_id,caption,png,png_sha256,expires_at)
            VALUES (?,?,?,?,?,?,?,?,?)''', (_digest(ticket), key, account_id, group_id, batch_id, caption.strip(), png, png_sha256, time.time()+120))
        conn.commit()
        return ticket
    finally:
        conn.close()


def claim_ticket(config, *, account_id, group_id, ticket):
    """Consume once; wrong identities cannot consume another account's ticket."""
    if not (_valid(ACCOUNT, account_id, 36) and _valid(GROUP, group_id, 100)
            and _valid(TICKET, ticket, 64) and group_id not in config.allowed_group_ids):
        return None
    if not config.db_path.exists():
        return None
    conn = connect_log_db(config.db_path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        _schema(conn)
        conn.execute('UPDATE whatsapp_v2_delivery_tickets SET png=NULL WHERE expires_at <= ?', (time.time(),))
        row = conn.execute('''SELECT t.* FROM whatsapp_v2_delivery_tickets t
            JOIN whatsapp_live_reservations r ON r.idempotency_key=t.reservation_key
            WHERE t.token_sha256=? AND t.account_id=? AND t.group_id=?
            AND t.claimed=0 AND t.expires_at>? AND r.status='IN_PROGRESS' ''',
            (_digest(ticket), account_id, group_id, time.time())).fetchone()
        if not row or not isinstance(row['png'], bytes) or hashlib.sha256(row['png']).hexdigest() != row['png_sha256']:
            conn.commit()
            return None
        conn.execute('UPDATE whatsapp_v2_delivery_tickets SET claimed=1,png=NULL WHERE token_sha256=?', (_digest(ticket),))
        conn.commit()
        return dict(id=account_id, groupId=group_id, ticket=ticket,
                    reservationKey=row['reservation_key'], caption=row['caption'],
                    png=row['png'], approved=True, sourceConfirmed=True)
    finally:
        conn.close()
