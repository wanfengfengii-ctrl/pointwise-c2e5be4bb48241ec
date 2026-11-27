from contextlib import closing

from excerpts.retrieve import ensure_ticket_schema
from programme.archive import ensure_archive_schema
from programme.order import ensure_show_schema
from programme.withdrawals import ensure_withdrawal_schema
from reconcile.retrieve import ensure_checked_schema
from recordings.catalog import ensure_recording_schema
from service import open_database, write_transaction


def open_library_store(path):
    return open_database(path)


def initialize_library(path):
    with closing(open_library_store(path)) as db, write_transaction(db):
        ensure_show_schema(db)
        ensure_recording_schema(db)
        ensure_ticket_schema(db)
        ensure_checked_schema(db)
        ensure_withdrawal_schema(db)
        ensure_archive_schema(db)
