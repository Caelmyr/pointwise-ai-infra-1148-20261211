"""Isolated smoke and diagnostics for the live room operations."""
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter

from proofpress import desk as desk
from proofpress import plate as plate
from proofpress import trial as trial


def observations(name, support):
    rows = []
    for head in trial.HEADS:
        for index in range(support):
            key = f'{head}-{index}'
            side = 'a' if index % 2 else 'b'
            rows.append({'pair': key, 'head': head, 'sheet_a': f'{key}-a', 'sheet_b': f'{key}-b',
                         'new_side': side, 'passes_a': side == 'a', 'passes_b': side == 'b'})
    return {'trial': name, 'pairs': rows}


def work_cycle(terminal, name, support):
    upstream = terminal.request('intake', observations(name, support))
    run = f'run-{name}'
    approval = terminal.request('approve', {'run': run, 'trial': name})
    mount = approval['mount']
    order = f'proof-{name}'
    terminal.request('prepare', {'order': order, 'run': run, 'layout': f'margin-{mount["head"]}'})
    strike = terminal.request('strike', {'order': order})
    accepted = terminal.request('accept', {'order': order, 'attempt': 'first', 'word': strike['word']})
    handoff = terminal.request('dispatch', {'order': order})
    gallery = terminal.request('collection', {'order': order, 'word': handoff['word']})
    if accepted['status'] != 'accepted' or not gallery['same_image']:
        raise RuntimeError('Workshop demonstration failed at the gallery handoff')
    return {'evidence': upstream, 'approval': approval, 'inspection': accepted, 'handoff': handoff, 'gallery': gallery}


def demo():
    with TemporaryDirectory(prefix='proofpress-demo-') as path:
        return work_cycle(desk.Desk(Path(path) / 'room.sqlite3'), 'demo', 6)


def bench(runs):
    with TemporaryDirectory(prefix='proofpress-bench-') as path:
        terminal = desk.Desk(Path(path) / 'room.sqlite3')
        start = perf_counter()
        digests = []
        for index in range(runs):
            result = work_cycle(terminal, f'bench-{index}', trial.MAX_PAIRS)
            digests.append(result['handoff']['receipt_digest'])
        seconds = perf_counter() - start
    return {'trials': runs, 'pairs': 2 * trial.MAX_PAIRS * runs, 'handoffs': len(digests),
            'seconds': round(seconds, 6), 'receipts_digest': trial.fingerprint(digests)}


def fuzz(seed, cases):
    random = Random(seed)
    with TemporaryDirectory(prefix='proofpress-fuzz-') as path:
        terminal = desk.Desk(Path(path) / 'room.sqlite3')
        for index in range(cases):
            intake = observations(f'fuzz-{index}', random.randrange(1, 12))
            original = terminal.request('intake', intake)
            random.shuffle(intake['pairs'])
            if terminal.request('intake', intake) != original:
                raise RuntimeError('shuffled readings produced a different trial')
            marks = random.sample(range(plate.WIDTH), random.randrange(0, plate.WIDTH + 1))
            word = plate.Image.from_positions(marks)
            if plate.Image.from_bytes(word.wire()).mirrored().mirrored() != word:
                raise RuntimeError('physical word did not survive a double mirror')
    return {'seed': seed, 'trials_replayed': cases, 'punch_round_trips': cases}
