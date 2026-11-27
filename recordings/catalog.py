import json
from dataclasses import dataclass

from recordings.permissions import Permission
from recordings.samples import SampleWindow
from service import canonical


@dataclass(frozen=True, slots=True)
class Recording:
    recording_id: str
    samples: tuple[int, ...]
    permissions: tuple[Permission, ...]

    def to_payload(self):
        return {
            'recording_id': self.recording_id,
            'samples': list(self.samples),
            'permissions': [grant.to_payload() for grant in self.permissions],
        }


def ensure_recording_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS recordings (
            recording_id TEXT NOT NULL PRIMARY KEY,
            samples_json TEXT NOT NULL
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS permissions (
            recording_id TEXT NOT NULL REFERENCES recordings(recording_id),
            permission_id TEXT NOT NULL,
            start INTEGER NOT NULL CHECK (start >= 0),
            end INTEGER NOT NULL CHECK (end > start),
            PRIMARY KEY (recording_id, permission_id)
        )
    ''')


def fetch_recording(db, recording_id):
    row = db.execute('SELECT samples_json FROM recordings WHERE recording_id = ?',
                     (recording_id,)).fetchone()
    if row is None:
        return None
    grants = db.execute('''
        SELECT permission_id, start, end FROM permissions
        WHERE recording_id = ? ORDER BY permission_id
    ''', (recording_id,))
    permissions = tuple(Permission(grant['permission_id'], SampleWindow(grant['start'], grant['end']))
                        for grant in grants)
    return Recording(recording_id, tuple(json.loads(row['samples_json'])), permissions)


def insert_recording(db, recording):
    db.execute('INSERT INTO recordings (recording_id, samples_json) VALUES (?, ?)',
               (recording.recording_id, canonical(recording.samples)))
    db.executemany('''
        INSERT INTO permissions (recording_id, permission_id, start, end) VALUES (?, ?, ?, ?)
    ''', ((recording.recording_id, permission.permission_id,
           permission.window.start, permission.window.end)
          for permission in recording.permissions))
