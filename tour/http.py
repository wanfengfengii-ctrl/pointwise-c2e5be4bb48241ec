import argparse

from service import JsonHandler, JsonServer, missing, require_fields
from tour.install import install_ticket
from tour.play import play_ticket
from tour.receipts import get_playback_receipt
from tour.store import initialize_tour, open_tour_store
from tour.withdrawals import apply_withdrawal


_POST = {
    '/install': (install_ticket, ('show_id', 'ticket')),
    '/play': (play_ticket, ('show_id', 'ticket_id', 'request_id')),
    '/apply-withdrawal': (apply_withdrawal, ('dispatch',)),
}


class TourHandler(JsonHandler):
    open_store = staticmethod(open_tour_store)

    def dispatch_post(self, db, path, body):
        route = _POST.get(path)
        if route is None:
            raise missing('route_not_found')
        action, fields = route
        return action(db, **require_fields(body, *fields))

    def dispatch_get(self, db, path, query):
        if path != '/play':
            raise missing('route_not_found')
        return get_playback_receipt(db, **require_fields(query, 'show_id', 'request_id'))


def serve_tour(db_path, port=8766, *, log_requests=True):
    initialize_tour(db_path)
    server = JsonServer(('127.0.0.1', port), TourHandler, db_path)
    server.log_requests = log_requests
    return server


def main():
    parser = argparse.ArgumentParser(description='Run the touring listening desk')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--init-only', action='store_true')
    args = parser.parse_args()
    if args.init_only:
        initialize_tour(args.db)
        return
    with serve_tour(args.db, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
