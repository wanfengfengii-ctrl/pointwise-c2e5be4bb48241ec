import json

from programme.order import fetch_show
from recordings.catalog import fetch_recording
from recordings.permissions import covers_window
from recordings.samples import slice_samples, validate_sample_window
from service import (canonical, conflict, content_id, identifier, invalid, missing,
                     require_fields, write_transaction)


DISPATCH_KIND = 'qiaoxi.withdrawal-dispatch.v1'
ACK_KIND = 'qiaoxi.withdrawal-ack.v1'


def ensure_withdrawal_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS withdrawal_requests (
            request_id TEXT NOT NULL PRIMARY KEY,
            withdrawal_id TEXT NOT NULL UNIQUE,
            show_id TEXT NOT NULL REFERENCES shows(show_id),
            recording_id TEXT NOT NULL,
            start INTEGER NOT NULL CHECK (start >= 0),
            end INTEGER NOT NULL CHECK (end > start),
            replacement_json TEXT,
            request_json TEXT NOT NULL,
            dispatch_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'confirmed')),
            ack_json TEXT,
            UNIQUE (show_id)
        )
    ''')


def withdrawal_response(row):
    return {
        'withdrawal_id': row['withdrawal_id'],
        'status': row['status'],
        'dispatch': json.loads(row['dispatch_json']),
    }


def find_withdrawal_by_request(db, request_id):
    return db.execute('''
        SELECT * FROM withdrawal_requests WHERE request_id = ?
    ''', (request_id,)).fetchone()


def get_withdrawal_by_id(db, withdrawal_id):
    return db.execute('''
        SELECT * FROM withdrawal_requests WHERE withdrawal_id = ?
    ''', (withdrawal_id,)).fetchone()


def get_withdrawal_row_for_show(db, show_id):
    return db.execute('''
        SELECT * FROM withdrawal_requests WHERE show_id = ?
    ''', (show_id,)).fetchone()


def fetch_withdrawal_policy(db, show_id):
    row = get_withdrawal_row_for_show(db, show_id)
    if row is None:
        return None
    replacement = json.loads(row['replacement_json']) if row['replacement_json'] else None
    ack = json.loads(row['ack_json']) if row['ack_json'] else None
    return {
        'request_id': row['request_id'],
        'withdrawal_id': row['withdrawal_id'],
        'show_id': row['show_id'],
        'recording_id': row['recording_id'],
        'window': validate_sample_window([row['start'], row['end']]),
        'replacement': replacement,
        'status': row['status'],
        'ack': ack,
    }


def _validate_replacement_structure(value):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise invalid('invalid_replacement')
    require_fields(value, 'recording_id', 'window', 'permission_id')
    recording_id = identifier(value['recording_id'], 'recording_id')
    permission_id = identifier(value['permission_id'], 'permission_id')
    window = validate_sample_window(value['window'])
    return recording_id, permission_id, window


def _validate_replacement(db, value, source_window, source_recording):
    if value is None:
        return None
    recording_id, permission_id, replacement_window = _validate_replacement_structure(value)
    recording = fetch_recording(db, recording_id)
    if recording is None:
        raise missing('recording_not_found')
    replacement_window = validate_sample_window(
        replacement_window.to_payload(), len(recording.samples),
    )
    if recording_id == source_recording.recording_id:
        raise conflict('same_source_revision_not_replaceable')
    if replacement_window.length != source_window.length:
        raise conflict('replacement_window_length_mismatch')
    permission = next((item for item in recording.permissions
                       if item.permission_id == permission_id), None)
    if permission is None or not covers_window(permission, replacement_window):
        raise conflict('permission_does_not_cover_window')
    source_samples = slice_samples(source_recording.samples, source_window)
    replacement_samples = slice_samples(recording.samples, replacement_window)
    if source_samples != replacement_samples:
        raise conflict('replacement_samples_mismatch')
    return {
        'recording_id': recording_id,
        'window': replacement_window.to_payload(),
        'permission_id': permission_id,
        'samples': list(replacement_samples),
    }


def request_withdrawal(db, show_id, request_id, recording_id, window, replacement):
    request_id = identifier(request_id, 'request_id')
    raw_request = {
        'show_id': show_id,
        'request_id': request_id,
        'recording_id': recording_id,
        'window': window,
        'replacement': replacement,
    }
    request_key = canonical(raw_request)

    with write_transaction(db):
        existing = find_withdrawal_by_request(db, request_id)
        if existing is not None:
            if existing['request_json'] != request_key:
                raise conflict('withdrawal_request_conflict')
            return withdrawal_response(existing)

        show_id = identifier(show_id, 'show_id')
        recording_id = identifier(recording_id, 'recording_id')
        validate_sample_window(window)
        _validate_replacement_structure(replacement)

        show = fetch_show(db, show_id)
        if show is None:
            raise missing('show_not_found')

        source_recording = fetch_recording(db, recording_id)
        if source_recording is None:
            raise missing('recording_not_found')
        source_window = validate_sample_window(window, len(source_recording.samples))
        validated_replacement = _validate_replacement(
            db, replacement, source_window, source_recording,
        )

        if get_withdrawal_row_for_show(db, show_id) is not None:
            raise conflict('show_withdrawal_already_requested')

        normalized_request = {
            'show_id': show_id,
            'request_id': request_id,
            'recording_id': recording_id,
            'window': source_window.to_payload(),
            'replacement': None if validated_replacement is None else {
                key: validated_replacement[key]
                for key in ('recording_id', 'window', 'permission_id')
            },
        }
        withdrawal_id = content_id('withdrawal', normalized_request)
        dispatch = {
            'kind': DISPATCH_KIND,
            'withdrawal_id': withdrawal_id,
            'request_id': request_id,
            'show_id': show_id,
            'recording_id': recording_id,
            'window': source_window.to_payload(),
            'replacement': validated_replacement,
        }
        db.execute('''
            INSERT INTO withdrawal_requests (
                request_id, withdrawal_id, show_id, recording_id, start, end,
                replacement_json, request_json, dispatch_json, status, ack_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL)
        ''', (
            request_id, withdrawal_id, show_id, recording_id,
            source_window.start, source_window.end,
            canonical(normalized_request['replacement'])
                if validated_replacement is not None else None,
            canonical(normalized_request), canonical(dispatch),
        ))
        return {'withdrawal_id': withdrawal_id, 'status': 'pending', 'dispatch': dispatch}


def _valid_ack_shape(ack, row, dispatch):
    if not isinstance(ack, dict):
        return False
    if set(ack.keys()) != {'kind', 'withdrawal_id', 'dispatch_hash', 'pre_plays'}:
        return False
    if ack['kind'] != ACK_KIND:
        return False
    if ack['withdrawal_id'] != row['withdrawal_id']:
        return False
    if ack['dispatch_hash'] != content_id('dispatch', dispatch):
        return False
    pre_plays = ack['pre_plays']
    if not isinstance(pre_plays, list):
        return False
    return all(
        isinstance(item, dict)
        and set(item.keys()) == {'receipt_id', 'ticket_id', 'request_id'}
        and all(isinstance(item[key], str) and item[key]
                for key in ('receipt_id', 'ticket_id', 'request_id'))
        for item in pre_plays
    )


def confirm_withdrawal(db, show_id, withdrawal_id, ack):
    show_id = identifier(show_id, 'show_id')
    withdrawal_id = identifier(withdrawal_id, 'withdrawal_id')
    if not isinstance(ack, dict):
        raise invalid('invalid_ack')

    with write_transaction(db):
        row = get_withdrawal_by_id(db, withdrawal_id)
        if row is None:
            raise missing('withdrawal_not_found')
        if row['show_id'] != show_id:
            raise conflict('withdrawal_confirmation_mismatch')

        if row['status'] == 'confirmed':
            if row['ack_json'] != canonical(ack):
                raise conflict('withdrawal_confirmation_conflict')
            return {'withdrawal_id': withdrawal_id, 'status': 'confirmed'}

        dispatch = json.loads(row['dispatch_json'])
        if not _valid_ack_shape(ack, row, dispatch):
            raise conflict('withdrawal_ack_mismatch')

        db.execute('''
            UPDATE withdrawal_requests
            SET status = 'confirmed', ack_json = ?
            WHERE withdrawal_id = ?
        ''', (canonical(ack), withdrawal_id))
        return {'withdrawal_id': withdrawal_id, 'status': 'confirmed'}
