import json

from service import canonical, identifier, missing
from tour.receipt_payload import decode_local_receipt


def ensure_playback_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS play_log (
            show_id TEXT NOT NULL,
            ticket_id TEXT NOT NULL,
            recording_id TEXT NOT NULL,
            start INTEGER NOT NULL CHECK (start >= 0),
            end INTEGER NOT NULL CHECK (end > start),
            permission_id TEXT NOT NULL,
            sample_count INTEGER NOT NULL CHECK (sample_count = end - start),
            PRIMARY KEY (show_id, ticket_id),
            FOREIGN KEY (show_id, ticket_id) REFERENCES installations(show_id, ticket_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS local_receipts (
            show_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            ticket_id TEXT NOT NULL,
            receipt_id TEXT NOT NULL UNIQUE,
            payload TEXT NOT NULL,
            PRIMARY KEY (show_id, request_id),
            UNIQUE (show_id, ticket_id),
            FOREIGN KEY (show_id, ticket_id) REFERENCES play_log(show_id, ticket_id)
        )
    ''')


def _read_receipt(cursor):
    row = cursor.fetchone()
    if row is None:
        return None
    return decode_local_receipt(json.loads(row['payload']))


def find_receipt_by_request(db, show_id, request_id):
    return _read_receipt(db.execute('''
        SELECT payload FROM local_receipts WHERE show_id = ? AND request_id = ?
    ''', (show_id, request_id)))


def find_receipt_by_ticket(db, show_id, ticket_id):
    return _read_receipt(db.execute('''
        SELECT payload FROM local_receipts WHERE show_id = ? AND ticket_id = ?
    ''', (show_id, ticket_id)))


def record_first_play(db, receipt):
    db.execute('''
        INSERT INTO play_log (show_id, ticket_id, recording_id, start, end, permission_id,
                              sample_count) VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (receipt.show_id, receipt.ticket_id, receipt.recording_id, receipt.window.start,
          receipt.window.end, receipt.permission_id, len(receipt.samples)))
    db.execute('''
        INSERT INTO local_receipts (show_id, request_id, ticket_id, receipt_id, payload)
        VALUES (?, ?, ?, ?, ?)
    ''', (receipt.show_id, receipt.request_id, receipt.ticket_id, receipt.receipt_id,
          canonical(receipt.to_payload())))


def get_playback_receipt(db, show_id, request_id):
    show_id = identifier(show_id, 'show_id')
    request_id = identifier(request_id, 'request_id')
    receipt = find_receipt_by_request(db, show_id, request_id)
    if receipt is None:
        raise missing('playback_receipt_not_found')
    return receipt.to_payload()
