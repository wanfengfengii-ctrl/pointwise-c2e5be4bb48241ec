from excerpts.retrieve import get_ticket
from service import conflict, missing


def validate_receipt(db, show_id, receipt):
    ticket = get_ticket(db, receipt.ticket_id)
    if ticket is None:
        raise missing('issued_ticket_not_found')
    if show_id != ticket.show_id or receipt.show_id != ticket.show_id:
        raise conflict('receipt_show_mismatch')
    if receipt.position != ticket.position:
        raise conflict('receipt_position_mismatch')
    if (receipt.recording_id, receipt.window, receipt.permission_id) != (
        ticket.recording_id, ticket.window, ticket.permission_id,
    ):
        raise conflict('receipt_source_mismatch')
    if receipt.samples != ticket.samples:
        raise conflict('receipt_samples_mismatch')
    if not receipt.matches_identity():
        raise conflict('receipt_identity_mismatch')
