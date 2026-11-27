from excerpts.ticket import decode_ticket
from service import conflict, identifier, write_transaction
from tour.session import (InstalledTicket, get_installed_ticket, get_position_installation,
                          store_installation)


def install_ticket(db, show_id, ticket):
    show_id = identifier(show_id, 'show_id')
    candidate = decode_ticket(ticket)
    with write_transaction(db):
        if candidate.show_id != show_id:
            raise conflict('ticket_show_mismatch')
        existing = get_installed_ticket(db, show_id, candidate.ticket_id)
        if existing is not None:
            if existing.ticket != candidate:
                raise conflict('ticket_content_mismatch')
            return existing.to_payload()
        if get_position_installation(db, show_id, candidate.position) is not None:
            raise conflict('position_already_installed')
        installed = InstalledTicket(candidate)
        store_installation(db, installed)
        return installed.to_payload()
