import json
from dataclasses import dataclass

from service import canonical, conflict
from tour.receipt_payload import LocalReceipt, decode_local_receipt


@dataclass(frozen=True, slots=True)
class CheckedReceipt:
    receipt: LocalReceipt


def ensure_checked_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS checked_receipts (
            receipt_id TEXT NOT NULL PRIMARY KEY,
            ticket_id TEXT NOT NULL UNIQUE REFERENCES issued_tickets(ticket_id),
            show_id TEXT NOT NULL REFERENCES shows(show_id),
            position TEXT NOT NULL,
            request_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            UNIQUE (show_id, position),
            UNIQUE (show_id, request_id)
        )
    ''')


def _decode_checked(row):
    return CheckedReceipt(decode_local_receipt(json.loads(row['payload'])))


def find_checked_receipt(db, receipt_id):
    row = db.execute('SELECT payload FROM checked_receipts WHERE receipt_id = ?',
                     (receipt_id,)).fetchone()
    if row is None:
        return None
    return _decode_checked(row)


def find_checked_ticket(db, ticket_id):
    row = db.execute('SELECT payload FROM checked_receipts WHERE ticket_id = ?',
                     (ticket_id,)).fetchone()
    if row is None:
        return None
    return _decode_checked(row)


def get_checked_by_show(db, show_id):
    rows = db.execute('SELECT position, payload FROM checked_receipts WHERE show_id = ?',
                      (show_id,))
    return {row['position']: _decode_checked(row) for row in rows}


def store_checked_receipt(db, checked):
    receipt = checked.receipt
    result = db.execute('''
        INSERT INTO checked_receipts (receipt_id, ticket_id, show_id, position, request_id,
                                      payload) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (show_id, request_id) DO NOTHING
    ''', (receipt.receipt_id, receipt.ticket_id, receipt.show_id, receipt.position,
          receipt.request_id, canonical(receipt.to_payload())))
    if result.rowcount == 0:
        raise conflict('checked_request_conflict')
