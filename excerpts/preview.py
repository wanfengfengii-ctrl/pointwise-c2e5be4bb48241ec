from excerpts.windows import resolve_excerpt
from recordings.permissions import covering_permissions
from recordings.samples import slice_samples


def preview(db, recording_id, window):
    selected = resolve_excerpt(db, recording_id, window)
    return {
        'recording_id': selected.recording.recording_id,
        'window': selected.window.to_payload(),
        'samples': list(slice_samples(selected.recording.samples, selected.window)),
        'permission_ids': covering_permissions(selected.recording.permissions, selected.window),
    }
