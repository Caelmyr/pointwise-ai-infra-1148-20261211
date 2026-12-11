"""Bounded HTTP intake for the workshop sidecar."""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from sqlite3 import OperationalError
from urllib.parse import urlsplit

from proofpress import trial as trial


MAX_DOC = 262_144


def decode(encoded):
    def object_map(fields):
        result = {}
        for key, value in fields:
            if key in result:
                raise trial.Bad(f'duplicate JSON field {key}')
            result[key] = value
        return result

    def reject_constant(value):
        raise trial.Bad(f'illegal JSON constant {value}')

    try:
        if len(encoded) > MAX_DOC:
            raise trial.Bad('document too large')
        return json.loads(encoded, object_pairs_hook=object_map, parse_constant=reject_constant)
    except trial.Bad:
        raise
    except (ValueError, UnicodeError, RecursionError) as err:
        raise trial.Bad('invalid JSON document') from err


def rejection(error):
    if isinstance(error, trial.Absent):
        return HTTPStatus.NOT_FOUND, 'absent'
    if isinstance(error, trial.Busy):
        return HTTPStatus.CONFLICT, 'busy'
    if isinstance(error, OperationalError):
        return HTTPStatus.SERVICE_UNAVAILABLE, 'room-unavailable'
    return HTTPStatus.BAD_REQUEST, 'bad-request'


class Bench(BaseHTTPRequestHandler):
    def reply(self, status, document):
        body = trial.encoded(document).encode('ascii')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/healthz':
            self.reply(200, {'service': 'proofpress', 'status': 'ready'})
        elif path == '/routes':
            self.reply(200, {'actions': sorted(self.server.desk.actions)})
        else:
            self.reply(404, {'error': 'absent', 'detail': 'unknown bench route'})

    def do_POST(self):
        try:
            path = urlsplit(self.path).path
            if path.count('/') != 1:
                raise trial.Absent('unknown bench route')
            doc = self.document()
            result = self.server.desk.request(path[1:], doc)
        except (trial.Bad, trial.Busy, trial.Absent, OperationalError) as err:
            status, reason = rejection(err)
            self.reply(status, {'error': reason, 'detail': str(err)})
        else:
            self.reply(200, result)

    def document(self):
        if self.headers.get_content_type() != 'application/json':
            raise trial.Bad('submit an application/json document')
        if self.headers.get('Transfer-Encoding'):
            raise trial.Bad('transfer encoding is not supported')
        lengths = self.headers.get_all('Content-Length') or []
        if len(lengths) != 1:
            raise trial.Bad('one content length is required')
        raw_length = lengths[0]
        if not raw_length.isascii() or not raw_length.isdecimal() or len(raw_length) > 8:
            raise trial.Bad('invalid content length')
        length = int(raw_length)
        if length > MAX_DOC:
            raise trial.Bad('document too large')
        content = self.rfile.read(length)
        if len(content) != length:
            raise trial.Bad('truncated request body')
        return decode(content)

    def log_message(self, format, *args):
        pass


def listen(desk, host, port):
    server = ThreadingHTTPServer((host, port), Bench)
    server.desk = desk
    return server
