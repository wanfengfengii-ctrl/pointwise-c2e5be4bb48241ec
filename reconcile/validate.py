from excerpts.retrieve import get_ticket
from programme.withdrawals import fetch_withdrawal_policy
from recordings.samples import SampleWindow
from service import conflict, missing
from source_change.policy import (intervals_overlap, map_contained_window,
                                  window_contains)


def validate_receipt(db, show_id, receipt):
    ticket = get_ticket(db, receipt.ticket_id)
    if ticket is None:
        raise missing('issued_ticket_not_found')
    if show_id != ticket.show_id or receipt.show_id != ticket.show_id:
        raise conflict('receipt_show_mismatch')
    if receipt.position != ticket.position:
        raise conflict('receipt_position_mismatch')

    withdrawal = fetch_withdrawal_policy(db, show_id)
    affected = (
        withdrawal is not None
        and ticket.recording_id == withdrawal['recording_id']
        and intervals_overlap(ticket.window, withdrawal['window'])
    )
    requires_prior_play_evidence = False
    replacement_source = False

    if not affected:
        if (receipt.recording_id, receipt.window, receipt.permission_id) != (
            ticket.recording_id, ticket.window, ticket.permission_id,
        ):
            raise conflict('receipt_source_mismatch')
    else:
        if withdrawal['status'] != 'confirmed' or withdrawal['ack'] is None:
            raise conflict('withdrawal_confirmation_pending')

        original_source = (
            ticket.recording_id, ticket.window, ticket.permission_id,
        )
        reported_source = (
            receipt.recording_id, receipt.window, receipt.permission_id,
        )
        if reported_source == original_source:
            requires_prior_play_evidence = True
        else:
            replacement_source = True
            replacement = withdrawal['replacement']
            expected_source = None
            if replacement is not None and window_contains(
                    withdrawal['window'], ticket.window):
                replacement_window = SampleWindow(*replacement['window'])
                actual_window = map_contained_window(
                    withdrawal['window'], replacement_window, ticket.window,
                )
                expected_source = (
                    replacement['recording_id'], actual_window,
                    replacement['permission_id'],
                )
            if reported_source != expected_source:
                raise conflict('receipt_source_mismatch')

    if receipt.samples != ticket.samples:
        raise conflict('receipt_samples_mismatch')
    if not receipt.matches_identity():
        raise conflict('receipt_identity_mismatch')

    ack = withdrawal['ack'] if affected else None
    pre_plays = ack.get('pre_plays', []) if ack is not None else []
    prior_receipt_ids = {item['receipt_id'] for item in pre_plays}
    prior_ticket_ids = {item['ticket_id'] for item in pre_plays}

    if requires_prior_play_evidence:
        if receipt.receipt_id not in prior_receipt_ids:
            raise conflict('withdrawal_prior_play_required')
    elif replacement_source and receipt.ticket_id in prior_ticket_ids:
        raise conflict('withdrawal_prior_play_conflict')
