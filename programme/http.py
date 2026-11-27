import argparse

from excerpts.issue import issue_ticket
from excerpts.preview import preview
from excerpts.retrieve import find_issue
from programme.archive import get_archive_by_close, get_archive_by_show
from programme.closing import close_show
from programme.opening import open_show
from programme.store import initialize_library, open_library_store
from programme.withdrawals import confirm_withdrawal, request_withdrawal
from reconcile.intake import receive_receipt
from recordings.intake import record
from service import JsonHandler, JsonServer, identifier, invalid, missing, require_fields


_POST = {
    '/open': (open_show, ('show_id', 'positions')),
    '/record': (record, ('recording_id', 'samples', 'permissions')),
    '/preview': (preview, ('recording_id', 'window')),
    '/issue': (issue_ticket, ('request_id', 'show_id', 'position', 'recording_id',
                             'window', 'permission_id')),
    '/withdraw': (request_withdrawal, ('show_id', 'request_id', 'recording_id',
                                      'window', 'replacement')),
    '/confirm-withdrawal': (confirm_withdrawal, ('show_id', 'withdrawal_id', 'ack')),
    '/receive': (receive_receipt, ('show_id', 'receipt')),
    '/close': (close_show, ('show_id', 'close_id')),
}


def _read_archive(db, query):
    if query.keys() == {'show_id'}:
        archive = get_archive_by_show(db, identifier(query['show_id'], 'show_id'))
    elif query.keys() == {'close_id'}:
        archive = get_archive_by_close(db, identifier(query['close_id'], 'close_id'))
    else:
        raise invalid('invalid_archive_lookup')
    if archive is None:
        raise missing('archive_not_found')
    return archive.to_payload()


class LibraryHandler(JsonHandler):
    open_store = staticmethod(open_library_store)

    def dispatch_post(self, db, path, body):
        route = _POST.get(path)
        if route is None:
            raise missing('route_not_found')
        action, fields = route
        return action(db, **require_fields(body, *fields))

    def dispatch_get(self, db, path, query):
        if path == '/archive':
            return _read_archive(db, query)
        if path == '/issue':
            require_fields(query, 'request_id')
            ticket = find_issue(db, identifier(query['request_id'], 'request_id'))
            if ticket is None:
                raise missing('issue_not_found')
            return ticket.to_payload()
        raise missing('route_not_found')


def serve_library(db_path, port=8765, *, log_requests=True):
    initialize_library(db_path)
    server = JsonServer(('127.0.0.1', port), LibraryHandler, db_path)
    server.log_requests = log_requests
    return server


def main():
    parser = argparse.ArgumentParser(description='Run the reading theatre library desk')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--init-only', action='store_true')
    args = parser.parse_args()
    if args.init_only:
        initialize_library(args.db)
        return
    with serve_library(args.db, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
