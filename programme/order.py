import json
from dataclasses import dataclass

from service import canonical, identifier, invalid


@dataclass(frozen=True, slots=True)
class Show:
    show_id: str
    positions: tuple[str, ...]
    sealed: bool = False

    def opening_payload(self):
        return {'show_id': self.show_id, 'positions': list(self.positions)}


def ensure_show_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS shows (
            show_id TEXT NOT NULL PRIMARY KEY,
            positions_json TEXT NOT NULL,
            sealed INTEGER NOT NULL DEFAULT 0 CHECK (sealed IN (0, 1))
        )
    ''')


def order_positions(positions):
    if not isinstance(positions, list):
        raise invalid('invalid_positions')
    ordered = tuple(identifier(position, 'position') for position in positions)
    if len(ordered) != len(set(ordered)):
        raise invalid('duplicate_position')
    return ordered


def fetch_show(db, show_id):
    row = db.execute('SELECT positions_json, sealed FROM shows WHERE show_id = ?',
                     (show_id,)).fetchone()
    if row is None:
        return None
    return Show(show_id, tuple(json.loads(row['positions_json'])), bool(row['sealed']))


def insert_show(db, show):
    db.execute('INSERT INTO shows (show_id, positions_json) VALUES (?, ?)',
               (show.show_id, canonical(show.positions)))


def seal_show(db, show_id):
    db.execute('UPDATE shows SET sealed = 1 WHERE show_id = ?', (show_id,))
