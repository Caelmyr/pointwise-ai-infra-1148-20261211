"""Local workshop terminal. Each invocation can reopen the same room file."""
import argparse
from pathlib import Path
import sys
from sqlite3 import OperationalError

from proofpress import desk as desk
from proofpress import plate as plate
from proofpress import receiver as receiver
from proofpress import trial as trial

from . import scenarios


def file_arg(sub):
    sub.add_argument('source', help='JSON file or - for standard input')


def parser():
    root = argparse.ArgumentParser(prog='proofpress', description='展签压纹工作台')
    root.add_argument('--db', type=Path, default=Path('room.sqlite3'), help='workshop SQLite room')
    modes = root.add_subparsers(dest='mode', required=True)
    request = modes.add_parser('request', help='send a bench operation')
    request.add_argument('action')
    file_arg(request)
    request.add_argument('--out', type=Path, help='save a physical punch word')
    scan = modes.add_parser('scan', help='check a punch file for the given order')
    scan.add_argument('order')
    scan.add_argument('attempt')
    scan.add_argument('source', type=Path)
    verify = modes.add_parser('verify-file', help='check a collected file against a stored attempt')
    verify.add_argument('order')
    verify.add_argument('attempt')
    verify.add_argument('source', type=Path)
    serve = modes.add_parser('serve', help='start the HTTP bench')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=23371)
    modes.add_parser('demo', help='commission, strike and hand over a sample label')
    bench = modes.add_parser('bench', help='measure max-width trial and handoff')
    bench.add_argument('--runs', type=int, default=4)
    fuzz = modes.add_parser('fuzz', help='exercise trial ordering and physical word round-trips')
    fuzz.add_argument('--seed', type=int, default=303)
    fuzz.add_argument('--cases', type=int, default=24)
    return root


def load_json(source):
    if source == '-':
        return desk.decode(sys.stdin.buffer.read(desk.MAX_DOC + 1))
    with Path(source).open('rb') as stream:
        return desk.decode(stream.read(desk.MAX_DOC + 1))


def serve(terminal, host, port):
    with desk.listen(terminal, host, port) as server:
        listen_host, listen_port = server.server_address
        print(trial.encoded({'host': listen_host, 'port': listen_port, 'status': 'listening'}), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


def run(args):
    mode = args.mode
    if mode == 'demo':
        return scenarios.demo()
    if mode == 'bench':
        return scenarios.bench(trial.number(args.runs, 1, 50, 'runs'))
    if mode == 'fuzz':
        return scenarios.fuzz(args.seed, trial.number(args.cases, 1, 200, 'cases'))
    terminal = desk.Desk(args.db)
    if mode == 'serve':
        serve(terminal, args.host, trial.number(args.port, 0, 65535, 'port'))
        return None
    if mode == 'scan':
        with args.source.open('rb') as physical:
            word = plate.read_stream(physical).wire().hex()
        return terminal.request('accept', {'order': args.order, 'attempt': args.attempt, 'word': word})
    if mode == 'verify-file':
        record = terminal.request('receipt', {'order': args.order, 'attempt': args.attempt})
        with args.source.open('rb') as physical:
            image = plate.read_stream(physical)
        return receiver.inspect_file(record, image.wire())
    data = load_json(args.source)
    result = terminal.request(args.action, data)
    if args.out:
        args.out.write_bytes(plate.out_bytes(result))
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        response = run(args)
    except (trial.Bad, trial.Busy, trial.Absent, OperationalError, OSError) as err:
        _, reason = desk.rejection(err)
        print(trial.encoded({'error': reason, 'detail': str(err)}), file=sys.stderr)
        return 2
    if response is not None:
        print(trial.encoded(response))
    return 0
