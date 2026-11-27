import json

from excerpts.ticket import decode_ticket
from service import canonical


def ensure_ticket_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS issued_tickets (
            request_id TEXT NOT NULL PRIMARY KEY,
            ticket_id TEXT NOT NULL UNIQUE,
            show_id TEXT NOT NULL REFERENCES shows(show_id),
            position TEXT NOT NULL,
            payload TEXT NOT NULL,
            UNIQUE (show_id, position)
        )
    ''')


def _read_ticket(cursor):
    row = cursor.fetchone()
    if row is None:
        return None
    return decode_ticket(json.loads(row['payload']))


def find_issue(db, request_id):
    return _read_ticket(db.execute('SELECT payload FROM issued_tickets WHERE request_id = ?',
                                  (request_id,)))


def get_ticket(db, ticket_id):
    return _read_ticket(db.execute('SELECT payload FROM issued_tickets WHERE ticket_id = ?',
                                  (ticket_id,)))


def get_ticket_at_position(db, show_id, position):
    return _read_ticket(db.execute('''
        SELECT payload FROM issued_tickets WHERE show_id = ? AND position = ?
    ''', (show_id, position)))


def store_issue(db, request_id, ticket):
    db.execute('''
        INSERT INTO issued_tickets (request_id, ticket_id, show_id, position, payload)
        VALUES (?, ?, ?, ?, ?)
    ''', (request_id, ticket.ticket_id, ticket.show_id, ticket.position,
          canonical(ticket.to_payload())))
