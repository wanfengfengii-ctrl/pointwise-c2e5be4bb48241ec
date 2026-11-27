from contextlib import closing

from service import open_database, write_transaction
from tour.receipts import ensure_playback_schema
from tour.session import ensure_session_schema
from tour.withdrawals import ensure_applied_withdrawal_schema


def open_tour_store(path):
    return open_database(path)


def initialize_tour(path):
    with closing(open_tour_store(path)) as db, write_transaction(db):
        ensure_session_schema(db)
        ensure_playback_schema(db)
        ensure_applied_withdrawal_schema(db)
