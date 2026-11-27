from programme.order import fetch_show
from reconcile.coverage import calculate_coverage
from reconcile.retrieve import (CheckedReceipt, find_checked_receipt, find_checked_ticket,
                                store_checked_receipt)
from reconcile.validate import validate_receipt
from service import conflict, identifier, write_transaction
from tour.receipt_payload import decode_local_receipt


def receive_receipt(db, show_id, receipt):
    show_id = identifier(show_id, 'show_id')
    reported = decode_local_receipt(receipt)
    with write_transaction(db):
        replayed = find_checked_receipt(db, reported.receipt_id)
        if (show_id == reported.show_id and replayed is not None
                and replayed.receipt == reported):
            coverage = calculate_coverage(db, fetch_show(db, show_id))
            return {
                'receipt': replayed.receipt.to_payload(),
                'missing_positions': list(coverage.missing_positions),
            }

        validate_receipt(db, show_id, reported)
        checked = find_checked_receipt(db, reported.receipt_id)
        if checked is not None:
            if checked.receipt != reported:
                raise conflict('checked_receipt_conflict')
        else:
            if find_checked_ticket(db, reported.ticket_id) is not None:
                raise conflict('ticket_already_checked')
            checked = CheckedReceipt(reported)
            store_checked_receipt(db, checked)
        coverage = calculate_coverage(db, fetch_show(db, show_id))
        return {
            'receipt': checked.receipt.to_payload(),
            'missing_positions': list(coverage.missing_positions),
        }
