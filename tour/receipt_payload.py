from dataclasses import dataclass

from recordings.samples import SampleWindow, normalize_samples, validate_sample_window
from service import content_id, identifier, invalid, require_fields


@dataclass(frozen=True, slots=True)
class LocalReceipt:
    receipt_id: str
    show_id: str
    position: str
    ticket_id: str
    request_id: str
    recording_id: str
    window: SampleWindow
    permission_id: str
    samples: tuple[int, ...]

    def _body(self):
        return _body(self.show_id, self.position, self.ticket_id, self.request_id,
                     self.recording_id, self.window, self.permission_id, self.samples)

    def to_payload(self):
        return {'receipt_id': self.receipt_id, **self._body()}

    def matches_identity(self):
        return self.receipt_id == content_id('receipt', self._body())


def _body(show_id, position, ticket_id, request_id, recording_id, window, permission_id, samples):
    return {
        'show_id': show_id,
        'position': position,
        'ticket_id': ticket_id,
        'request_id': request_id,
        'recording_id': recording_id,
        'window': window.to_payload(),
        'permission_id': permission_id,
        'samples': list(samples),
    }


def build_receipt_from_source(show_id, position, ticket_id, request_id,
                              recording_id, window, permission_id, samples):
    body = _body(show_id, position, ticket_id, request_id,
                 recording_id, window, permission_id, samples)
    return LocalReceipt(content_id('receipt', body), show_id, position,
                        ticket_id, request_id, recording_id, window,
                        permission_id, tuple(samples))


def build_local_receipt(ticket, request_id):
    return build_receipt_from_source(
        ticket.show_id, ticket.position, ticket.ticket_id, request_id,
        ticket.recording_id, ticket.window, ticket.permission_id, ticket.samples,
    )


def decode_local_receipt(payload):
    require_fields(payload, 'receipt_id', 'show_id', 'position', 'ticket_id', 'request_id',
                   'recording_id', 'window', 'permission_id', 'samples')
    window = validate_sample_window(payload['window'])
    samples = normalize_samples(payload['samples'])
    if window.length != len(samples):
        raise invalid('receipt_sample_count_mismatch')
    return LocalReceipt(
        identifier(payload['receipt_id'], 'receipt_id'),
        identifier(payload['show_id'], 'show_id'),
        identifier(payload['position'], 'position'),
        identifier(payload['ticket_id'], 'ticket_id'),
        identifier(payload['request_id'], 'request_id'),
        identifier(payload['recording_id'], 'recording_id'),
        window,
        identifier(payload['permission_id'], 'permission_id'),
        samples,
    )
