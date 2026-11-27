import json
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ShowArchive:
    show_id: str
    close_id: str
    entries_json: str

    def to_payload(self):
        return {'show_id': self.show_id, 'close_id': self.close_id,
                'entries': json.loads(self.entries_json)}


def ensure_archive_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS show_archives (
            show_id TEXT NOT NULL PRIMARY KEY REFERENCES shows(show_id),
            close_id TEXT NOT NULL UNIQUE,
            entries_json TEXT NOT NULL
        )
    ''')


def write_archive(db, archive):
    db.execute('''
        INSERT INTO show_archives (show_id, close_id, entries_json) VALUES (?, ?, ?)
    ''', (archive.show_id, archive.close_id, archive.entries_json))


def _read_archive(cursor):
    row = cursor.fetchone()
    if row is None:
        return None
    return ShowArchive(row['show_id'], row['close_id'], row['entries_json'])


def get_archive_by_show(db, show_id):
    return _read_archive(db.execute('''
        SELECT show_id, close_id, entries_json FROM show_archives WHERE show_id = ?
    ''', (show_id,)))


def get_archive_by_close(db, close_id):
    return _read_archive(db.execute('''
        SELECT show_id, close_id, entries_json FROM show_archives WHERE close_id = ?
    ''', (close_id,)))
