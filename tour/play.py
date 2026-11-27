from service import conflict, identifier, missing, write_transaction
from tour.receipt_payload import build_local_receipt
from tour.receipts import find_receipt_by_request, find_receipt_by_ticket, record_first_play
from tour.session import get_installed_ticket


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
        if find_receipt_by_ticket(db, show_id, ticket_id) is not None:
            raise conflict('ticket_already_played')
        receipt = build_local_receipt(installed.ticket, request_id)
        record_first_play(db, receipt)
        return receipt.to_payload()
