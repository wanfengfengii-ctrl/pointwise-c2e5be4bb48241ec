from excerpts.retrieve import find_issue, get_ticket_at_position, store_issue
from excerpts.ticket import make_ticket
from excerpts.windows import resolve_excerpt
from programme.order import fetch_show
from programme.withdrawals import fetch_withdrawal_policy
from recordings.permissions import covers_window
from recordings.samples import slice_samples
from service import canonical, conflict, identifier, missing
from service import write_transaction
from source_change.policy import intervals_overlap


def issue_ticket(db, request_id, show_id, position, recording_id, window, permission_id):
    request_id = identifier(request_id, 'request_id')
    with write_transaction(db):
        existing = find_issue(db, request_id)
        if existing is not None:
            requested = (show_id, position, recording_id, window, permission_id)
            prior = (existing.show_id, existing.position, existing.recording_id,
                     existing.window.to_payload(), existing.permission_id)
            if canonical(requested) != canonical(prior):
                raise conflict('issue_request_conflict')
            return existing.to_payload()

        show_id = identifier(show_id, 'show_id')
        position = identifier(position, 'position')
        permission_id = identifier(permission_id, 'permission_id')
        show = fetch_show(db, show_id)
        if show is None:
            raise missing('show_not_found')
        if position not in show.positions:
            raise conflict('position_outside_show')
        if get_ticket_at_position(db, show_id, position) is not None:
            raise conflict('position_already_issued')
        if show.sealed:
            raise conflict('show_already_sealed')
        selected = resolve_excerpt(db, recording_id, window)
        withdrawal = fetch_withdrawal_policy(db, show_id)
        if (withdrawal is not None
                and selected.recording.recording_id == withdrawal['recording_id']
                and intervals_overlap(selected.window, withdrawal['window'])):
            raise conflict('issue_blocked_by_withdrawal')
        grant = next((item for item in selected.recording.permissions
                      if item.permission_id == permission_id), None)
        if grant is None or not covers_window(grant, selected.window):
            raise conflict('permission_does_not_cover_window')
        samples = slice_samples(selected.recording.samples, selected.window)
        ticket = make_ticket(show_id, position, selected.recording.recording_id,
                             selected.window, permission_id, samples)
        store_issue(db, request_id, ticket)
        return ticket.to_payload()
