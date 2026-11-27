from recordings.catalog import Recording, fetch_recording, insert_recording
from recordings.permissions import normalize_permissions
from recordings.samples import normalize_samples
from service import conflict, identifier, write_transaction


def record(db, recording_id, samples, permissions):
    recording_id = identifier(recording_id, 'recording_id')
    normalized_samples = normalize_samples(samples)
    normalized_grants = normalize_permissions(permissions, len(normalized_samples))
    proposed = Recording(recording_id, normalized_samples, normalized_grants)
    with write_transaction(db):
        existing = fetch_recording(db, recording_id)
        if existing is not None:
            if proposed != existing:
                raise conflict('recording_revision_conflict')
            return existing.to_payload()
        insert_recording(db, proposed)
        return proposed.to_payload()
