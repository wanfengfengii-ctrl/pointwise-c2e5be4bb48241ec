from programme.order import Show, fetch_show, insert_show, order_positions
from service import conflict, identifier, write_transaction


def open_show(db, show_id, positions):
    show_id = identifier(show_id, 'show_id')
    positions = order_positions(positions)
    with write_transaction(db):
        existing = fetch_show(db, show_id)
        if existing is not None:
            if positions != existing.positions:
                raise conflict('show_programme_conflict')
            return existing.opening_payload()
        show = Show(show_id, positions)
        insert_show(db, show)
        return show.opening_payload()
