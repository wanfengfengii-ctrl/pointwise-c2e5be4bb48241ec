from service import conflict, identifier, missing, write_transaction
from source_change.policy import intervals_overlap, map_contained_window, window_contains
from recordings.samples import SampleWindow
from tour.receipt_payload import build_local_receipt, build_receipt_from_source
from tour.receipts import find_receipt_by_request, find_receipt_by_ticket, record_first_play
from tour.session import get_installed_ticket
from tour.withdrawals import get_applied_withdrawal


def _replacement_receipt(ticket, request_id, applied):
    dispatch = applied['dispatch']
    source_window = SampleWindow(*dispatch['window'])
    if ticket.recording_id != dispatch['recording_id']:
        return None
    if not intervals_overlap(ticket.window, source_window):
        return None

    replacement = dispatch.get('replacement')
    if replacement is None or not window_contains(source_window, ticket.window):
        raise conflict('withdrawn_ticket_unplayable')

    replacement_window = SampleWindow(*replacement['window'])
    actual_window = map_contained_window(source_window, replacement_window, ticket.window)
    local_start = actual_window.start - replacement_window.start
    actual_samples = tuple(replacement['samples'][
        local_start:local_start + ticket.window.length
    ])
    if actual_samples != ticket.samples:
        raise conflict('replacement_sound_mismatch')
    return build_receipt_from_source(
        ticket.show_id, ticket.position, ticket.ticket_id, request_id,
        replacement['recording_id'], actual_window, replacement['permission_id'],
        actual_samples,
    )


def play_ticket(db, show_id, ticket_id, request_id):
    show_id = identifier(show_id, 'show_id')
    request_id = identifier(request_id, 'request_id')
    with write_transaction(db):
        prior = find_receipt_by_request(db, show_id, request_id)
        if prior is not None:
            if prior.ticket_id != ticket_id:
                raise conflict('play_request_conflict')
            return prior.to_payload()

        ticket_id = identifier(ticket_id, 'ticket_id')
        installed = get_installed_ticket(db, show_id, ticket_id)
        if installed is None:
            raise missing('installed_ticket_not_found')
        ticket = installed.ticket
        if find_receipt_by_ticket(db, show_id, ticket_id) is not None:
            raise conflict('ticket_already_played')

        applied = get_applied_withdrawal(db, show_id)
        receipt = None if applied is None else _replacement_receipt(ticket, request_id, applied)
        if receipt is None:
            receipt = build_local_receipt(ticket, request_id)
        record_first_play(db, receipt)
        return receipt.to_payload()
