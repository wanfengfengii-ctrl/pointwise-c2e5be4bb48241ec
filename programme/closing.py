from programme.archive import ShowArchive, get_archive_by_close, write_archive
from programme.order import fetch_show, seal_show
from reconcile.coverage import calculate_coverage
from service import canonical, conflict, identifier, missing, write_transaction


def _archive_entry(receipt):
    return {
        'position': receipt.position,
        'ticket_id': receipt.ticket_id,
        'recording_id': receipt.recording_id,
        'window': receipt.window.to_payload(),
        'permission_id': receipt.permission_id,
        'receipt': receipt.to_payload(),
    }


def close_show(db, show_id, close_id):
    show_id = identifier(show_id, 'show_id')
    close_id = identifier(close_id, 'close_id')
    with write_transaction(db):
        existing = get_archive_by_close(db, close_id)
        if existing is not None:
            if existing.show_id != show_id:
                raise conflict('close_request_conflict')
            return existing.to_payload()
        show = fetch_show(db, show_id)
        if show is None:
            raise missing('show_not_found')
        if show.sealed:
            raise conflict('show_already_sealed')
        coverage = calculate_coverage(db, show)
        if coverage.missing_positions:
            raise conflict('show_incomplete', missing_positions=list(coverage.missing_positions))
        entries = [_archive_entry(item.receipt) for item in coverage.checked_in_order]
        archive = ShowArchive(show_id, close_id, canonical(entries))
        write_archive(db, archive)
        seal_show(db, show_id)
        return archive.to_payload()
