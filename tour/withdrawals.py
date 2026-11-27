import json

from programme.withdrawals import ACK_KIND, DISPATCH_KIND
from recordings.samples import normalize_samples, validate_sample_window
from service import canonical, conflict, content_id, identifier, invalid, write_transaction


def ensure_applied_withdrawal_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS applied_withdrawals (
            withdrawal_id TEXT NOT NULL PRIMARY KEY,
            show_id TEXT NOT NULL,
            dispatch_json TEXT NOT NULL,
            ack_json TEXT NOT NULL,
            UNIQUE (show_id)
        )
    ''')


def _decode_dispatch(dispatch):
    if not isinstance(dispatch, dict):
        raise invalid('invalid_dispatch')
    required = {'kind', 'withdrawal_id', 'request_id', 'show_id', 'recording_id',
                'window', 'replacement'}
    if set(dispatch.keys()) != required:
        raise invalid('invalid_dispatch')
    if dispatch['kind'] != DISPATCH_KIND:
        raise invalid('invalid_dispatch_kind')
    withdrawal_id = identifier(dispatch['withdrawal_id'], 'withdrawal_id')
    show_id = identifier(dispatch['show_id'], 'show_id')
    identifier(dispatch['request_id'], 'request_id')
    identifier(dispatch['recording_id'], 'recording_id')
    source_window = validate_sample_window(dispatch['window'])
    replacement = dispatch['replacement']
    if replacement is not None:
        if not isinstance(replacement, dict):
            raise invalid('invalid_dispatch_replacement')
        rep_keys = {'recording_id', 'window', 'permission_id', 'samples'}
        if set(replacement.keys()) != rep_keys:
            raise invalid('invalid_dispatch_replacement')
        identifier(replacement['recording_id'], 'recording_id')
        identifier(replacement['permission_id'], 'permission_id')
        replacement_window = validate_sample_window(replacement['window'])
        if replacement_window.length != source_window.length:
            raise invalid('invalid_dispatch_window_length')
        replacement_samples = normalize_samples(replacement['samples'])
        if replacement_window.length != len(replacement_samples):
            raise invalid('invalid_dispatch_samples')
    return withdrawal_id, show_id


def apply_withdrawal(db, dispatch):
    withdrawal_id, show_id = _decode_dispatch(dispatch)
    dispatch_key = canonical(dispatch)

    with write_transaction(db):
        existing = db.execute('''
            SELECT dispatch_json, ack_json FROM applied_withdrawals
            WHERE withdrawal_id = ?
        ''', (withdrawal_id,)).fetchone()
        if existing is not None:
            if existing['dispatch_json'] != dispatch_key:
                raise conflict('withdrawal_dispatch_conflict')
            return {'ack': json.loads(existing['ack_json'])}

        same_show = db.execute('''
            SELECT withdrawal_id FROM applied_withdrawals WHERE show_id = ?
        ''', (show_id,)).fetchone()
        if same_show is not None:
            raise conflict('show_withdrawal_already_applied')

        prior_rows = db.execute('''
            SELECT receipt_id, ticket_id, request_id
            FROM local_receipts WHERE show_id = ? ORDER BY rowid
        ''', (show_id,)).fetchall()
        pre_plays = [{
            'receipt_id': row['receipt_id'],
            'ticket_id': row['ticket_id'],
            'request_id': row['request_id'],
        } for row in prior_rows]
        ack = {
            'kind': ACK_KIND,
            'withdrawal_id': withdrawal_id,
            'dispatch_hash': content_id('dispatch', dispatch),
            'pre_plays': pre_plays,
        }
        db.execute('''
            INSERT INTO applied_withdrawals
                (withdrawal_id, show_id, dispatch_json, ack_json)
            VALUES (?, ?, ?, ?)
        ''', (withdrawal_id, show_id, dispatch_key, canonical(ack)))
        return {'ack': ack}


def get_applied_withdrawal(db, show_id):
    row = db.execute('''
        SELECT dispatch_json, ack_json FROM applied_withdrawals WHERE show_id = ?
    ''', (show_id,)).fetchone()
    if row is None:
        return None
    return {
        'dispatch': json.loads(row['dispatch_json']),
        'ack': json.loads(row['ack_json']),
    }
