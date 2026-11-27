import json
from dataclasses import dataclass

from excerpts.ticket import Ticket, decode_ticket
from service import canonical


@dataclass(frozen=True, slots=True)
class InstalledTicket:
    ticket: Ticket

    def to_payload(self):
        return {'show_id': self.ticket.show_id, 'ticket_id': self.ticket.ticket_id}


def ensure_session_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS local_shows (
            show_id TEXT NOT NULL PRIMARY KEY
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS installations (
            show_id TEXT NOT NULL REFERENCES local_shows(show_id),
            ticket_id TEXT NOT NULL,
            position TEXT NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (show_id, ticket_id),
            UNIQUE (show_id, position)
        )
    ''')


def _read_installation(cursor):
    row = cursor.fetchone()
    if row is None:
        return None
    return InstalledTicket(decode_ticket(json.loads(row['payload'])))


def get_installed_ticket(db, show_id, ticket_id):
    return _read_installation(db.execute('''
        SELECT payload FROM installations WHERE show_id = ? AND ticket_id = ?
    ''', (show_id, ticket_id)))


def get_position_installation(db, show_id, position):
    return _read_installation(db.execute('''
        SELECT payload FROM installations WHERE show_id = ? AND position = ?
    ''', (show_id, position)))


def store_installation(db, installed):
    ticket = installed.ticket
    db.execute('INSERT INTO local_shows (show_id) VALUES (?) ON CONFLICT DO NOTHING',
               (ticket.show_id,))
    db.execute('''
        INSERT INTO installations (show_id, ticket_id, position, payload) VALUES (?, ?, ?, ?)
    ''', (ticket.show_id, ticket.ticket_id, ticket.position, canonical(ticket.to_payload())))
