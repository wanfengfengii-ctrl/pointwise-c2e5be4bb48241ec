from dataclasses import dataclass

from recordings.catalog import Recording, fetch_recording
from recordings.samples import SampleWindow, validate_sample_window
from service import identifier, missing


@dataclass(frozen=True, slots=True)
class SelectedWindow:
    recording: Recording
    window: SampleWindow


def resolve_excerpt(db, recording_id, window):
    recording_id = identifier(recording_id, 'recording_id')
    recording = fetch_recording(db, recording_id)
    if recording is None:
        raise missing('recording_not_found')
    selected = validate_sample_window(window, len(recording.samples))
    return SelectedWindow(recording, selected)
