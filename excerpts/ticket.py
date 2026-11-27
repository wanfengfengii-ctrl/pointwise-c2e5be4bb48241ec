from dataclasses import dataclass

from recordings.samples import SampleWindow, normalize_samples, validate_sample_window
from service import BusinessError, conflict, content_id, identifier, invalid, require_fields


@dataclass(frozen=True, slots=True)
class Ticket:
    ticket_id: str
    show_id: str
    position: str
    recording_id: str
    window: SampleWindow
    permission_id: str
    samples: tuple[int, ...]

    def to_payload(self):
        return {'ticket_id': self.ticket_id, **_body(
            self.show_id, self.position, self.recording_id, self.window,
            self.permission_id, self.samples,
        )}


def _body(show_id, position, recording_id, window, permission_id, samples):
    return {
        'show_id': show_id,
        'position': position,
        'recording_id': recording_id,
        'window': window.to_payload(),
        'permission_id': permission_id,
        'samples': list(samples),
    }


def make_ticket(show_id, position, recording_id, window, permission_id, samples):
    if window.length != len(samples):
        raise invalid('ticket_sample_count_mismatch')
    body = _body(show_id, position, recording_id, window, permission_id, samples)
    return Ticket(content_id('ticket', body), show_id, position, recording_id,
                  window, permission_id, tuple(samples))


def decode_ticket(payload):
    try:
        require_fields(payload, 'ticket_id', 'show_id', 'position', 'recording_id',
                       'window', 'permission_id', 'samples')
        ticket = make_ticket(
            identifier(payload['show_id'], 'show_id'),
            identifier(payload['position'], 'position'),
            identifier(payload['recording_id'], 'recording_id'),
            validate_sample_window(payload['window']),
            identifier(payload['permission_id'], 'permission_id'),
            normalize_samples(payload['samples']),
        )
    except BusinessError:
        raise conflict('ticket_content_mismatch') from None
    if ticket.ticket_id != payload['ticket_id']:
        raise conflict('ticket_content_mismatch')
    return ticket
