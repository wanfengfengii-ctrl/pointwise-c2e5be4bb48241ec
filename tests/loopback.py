import json
import sqlite3
import unittest
from contextlib import closing
from http.client import HTTPConnection, RemoteDisconnected
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlencode

from programme.http import serve_library
from tour.http import serve_tour


class RunningServer:
    def __init__(self, server):
        self.server = server
        self.thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02},
                             daemon=True)

    @property
    def address(self):
        return self.server.server_address

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exception):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            raise AssertionError('loopback HTTP server did not stop')


def _exchange(address, method, path, body=None):
    with closing(HTTPConnection(*address, timeout=5)) as client:
        headers = {'Content-Type': 'application/json'} if body is not None else {}
        client.request(method, path, body, headers)
        with closing(client.getresponse()) as response:
            return response.status, json.loads(response.read())


def _encode(payload):
    return json.dumps(payload).encode('utf-8')


class Loopback:
    def __init__(self, directory):
        self.library_path = Path(directory) / 'library.sqlite'
        self.tour_path = Path(directory) / 'tour.sqlite'
        self.servers = {}

    def __enter__(self):
        self.start('library')
        try:
            self.start('tour')
        except BaseException:
            self.stop('library')
            raise
        return self

    def __exit__(self, *_exception):
        try:
            self.stop('tour')
        finally:
            self.stop('library')

    def start(self, side):
        if side in self.servers:
            raise ValueError(f'{side} is already running')
        factory, db_path = {
            'library': (serve_library, self.library_path),
            'tour': (serve_tour, self.tour_path),
        }[side]
        server = RunningServer(factory(db_path, port=0, log_requests=False))
        self.servers[side] = server.__enter__()

    def stop(self, side):
        server = self.servers.pop(side, None)
        if server is not None:
            server.__exit__(None, None, None)

    def restart(self, side):
        self.stop(side)
        self.start(side)

    def request(self, side, path, payload=None, **query):
        if payload is not None:
            return _exchange(self.servers[side].address, 'POST', path, _encode(payload))
        if query:
            path = f'{path}?{urlencode(query)}'
        return _exchange(self.servers[side].address, 'GET', path)

    def discard_reply(self, side, path, payload):
        upstream = self.servers[side].address
        removed = Queue(maxsize=1)

        class DropReply(BaseHTTPRequestHandler):
            def do_POST(self):
                self.close_connection = True
                data = self.rfile.read(int(self.headers['Content-Length']))
                try:
                    removed.put(_exchange(upstream, 'POST', self.path, data))
                except Exception as error:
                    removed.put(error)

            def log_message(self, *_args):
                return

        proxy = ThreadingHTTPServer(('127.0.0.1', 0), DropReply)
        with RunningServer(proxy) as relay:
            try:
                _exchange(relay.address, 'POST', path, _encode(payload))
            except RemoteDisconnected:
                result = removed.get(timeout=5)
                if isinstance(result, Exception):
                    raise result
                return result
        raise AssertionError('a dropped response reached the caller')


def counts(path, *tables):
    allowed = {'shows', 'recordings', 'permissions', 'issued_tickets', 'checked_receipts',
               'show_archives', 'local_shows', 'installations', 'play_log', 'local_receipts',
               'withdrawal_requests', 'applied_withdrawals'}
    if not set(tables) <= allowed:
        raise ValueError('unknown business table')
    with closing(sqlite3.connect(path)) as db:
        return {table: db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in tables}


def permission(permission_id, start, end):
    return {'permission_id': permission_id, 'window': [start, end]}


class HTTPCase(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.desks = self.enterContext(Loopback(self.directory))

    def _request(self, side, path, payload, status, query):
        actual, result = self.desks.request(side, path, payload, **query)
        self.assertEqual(actual, status, result)
        return result

    def library(self, path, payload=None, status=200, **query):
        return self._request('library', path, payload, status, query)

    def tour(self, path, payload=None, status=200, **query):
        return self._request('tour', path, payload, status, query)

    def open_show(self, *positions, show='S'):
        return self.library('/open', {'show_id': show, 'positions': list(positions)})

    def register(self, recording='A', samples=None, grants=None):
        if samples is None:
            samples = [9, 4, 0, 4, 8]
        if grants is None:
            grants = [permission('a', 0, len(samples))]
        return self.library('/record', {'recording_id': recording, 'samples': samples,
                                        'permissions': grants})

    def issue_args(self, position='P', *, show='S', request=None, recording='A',
                   window=(1, 4), grant='a'):
        return {'request_id': request or f'issue-{show}-{position}', 'show_id': show,
                'position': position, 'recording_id': recording, 'window': list(window),
                'permission_id': grant}

    def issue(self, position='P', **options):
        return self.library('/issue', self.issue_args(position, **options))

    def install(self, ticket):
        return self.tour('/install', {'show_id': ticket['show_id'], 'ticket': ticket})

    def play_args(self, ticket, request=None):
        return {'show_id': ticket['show_id'], 'ticket_id': ticket['ticket_id'],
                'request_id': request or f"play-{ticket['position']}"}

    def play(self, ticket, request=None):
        return self.tour('/play', self.play_args(ticket, request))

    def receive(self, receipt, show='S', status=200):
        return self.library('/receive', {'show_id': show, 'receipt': receipt}, status=status)

    def complete_position(self, position, **options):
        ticket = self.issue(position, **options)
        self.install(ticket)
        return self.play(ticket)
