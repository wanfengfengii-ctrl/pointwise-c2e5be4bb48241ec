import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


class BusinessError(Exception):
    def __init__(self, status, code, details):
        super().__init__(code)
        self.status = status
        self.payload = {'error': code, **details}


def invalid(code, **details):
    return BusinessError(422, code, details)


def missing(code, **details):
    return BusinessError(404, code, details)


def conflict(code, **details):
    return BusinessError(409, code, details)


def require_fields(value, *names):
    if not isinstance(value, dict) or value.keys() != set(names):
        raise invalid('invalid_fields', fields=list(names))
    return value


def identifier(value, field):
    if not isinstance(value, str) or not value:
        raise invalid('invalid_identifier', field=field)
    if any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise invalid('invalid_identifier', field=field)
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def content_id(prefix, value):
    digest = hashlib.sha256(canonical(value).encode('ascii')).hexdigest()
    return f'{prefix}-{digest}'


def open_database(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    try:
        db.execute('PRAGMA foreign_keys = ON')
        db.row_factory = sqlite3.Row
    except sqlite3.Error:
        db.close()
        raise
    return db


@contextmanager
def write_transaction(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _json_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError('duplicate JSON field')
        result[name] = value
    return result


def _invalid_constant(value):
    raise ValueError(f'invalid JSON number: {value}')


class JsonServer(ThreadingHTTPServer):
    def __init__(self, address, handler, db_path):
        self.db_path = db_path
        super().__init__(address, handler)


class JsonHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        self._dispatch()

    def do_GET(self):
        self._dispatch()

    def _dispatch(self):
        try:
            target = urlsplit(self.path)
            if self.command == 'POST':
                if target.query:
                    raise invalid('unexpected_query')
                body = self._read_json()
                with closing(self.open_store(self.server.db_path)) as db:
                    result = self.dispatch_post(db, target.path, body)
            else:
                query = self._read_query(target.query)
                with closing(self.open_store(self.server.db_path)) as db:
                    result = self.dispatch_get(db, target.path, query)
        except BusinessError as error:
            self._reply(error.status, error.payload)
        except sqlite3.Error:
            self._reply(500, {'error': 'storage_failure'})
        else:
            self._reply(200, result)

    def _read_json(self):
        try:
            size = int(self.headers.get('Content-Length', ''))
            if size <= 0:
                raise ValueError('request body is empty')
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError('incomplete request body')
            return json.loads(raw.decode('utf-8'), object_pairs_hook=_json_object,
                              parse_constant=_invalid_constant)
        except (ValueError, RecursionError):
            raise invalid('invalid_json') from None

    def _read_query(self, encoded):
        try:
            values = parse_qs(encoded, keep_blank_values=True, strict_parsing=True,
                              encoding='utf-8', errors='strict')
        except ValueError:
            raise invalid('invalid_query') from None
        if any(len(items) != 1 for items in values.values()):
            raise invalid('duplicate_query_parameter')
        return {name: items[0] for name, items in values.items()}

    def _reply(self, status, payload):
        body = canonical(payload).encode('ascii')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def log_message(self, format, *args):
        if self.server.log_requests:
            super().log_message(format, *args)
