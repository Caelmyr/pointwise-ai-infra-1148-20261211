"""Produce a chronological carrier card without recalculating old inspections."""
from proofpress import trial as trial

from .face import Face
from .work import docket


def chain(order, marks):
    faces = tuple(Face.read(mark) for mark in marks)
    if not faces or faces[0] != order.opening:
        raise trial.Bad('face history lacks the opening face')
    for earlier, later in zip(faces, faces[1:]):
        if earlier.turned or later != earlier.opposite():
            raise trial.Bad('face history contains an impossible turn')
    return faces


def card(order, marks, terminal, attempts):
    verified = chain(order, marks)
    by_revision = {face.revision: face for face in verified}
    per_face = {revision: [] for revision in by_revision}
    for attempt in attempts:
        issue = Face.read(attempt['face'])
        if by_revision.get(issue.revision) != issue:
            raise trial.Bad('inspection is attached to an unknown face')
        per_face[issue.revision].append(attempt['attempt'])
    return {**docket(order, verified[-1], terminal, attempts),
            'face_history': [{'face': face.doc(), 'expected_physical_holes': order.expectation(face),
                              'attempts': per_face[face.revision]} for face in verified]}


def validate_history(order, terminal, attempts):
    if terminal is None:
        if any(attempt['status'] == 'accepted' for attempt in attempts):
            raise trial.Bad('accepted attempt missing from dispatch index')
        return
    accepted = [attempt for attempt in attempts if attempt['status'] == 'accepted']
    if len(accepted) != 1 or accepted[0]['attempt'] != terminal:
        raise trial.Bad('dispatch index does not identify the accepted attempt')
    if attempts[-1]['attempt'] != terminal:
        raise trial.Bad(f'order {order.name} continued after acceptance')


def card_with_index(order, marks, terminal, attempts):
    validate_history(order, terminal, attempts)
    return card(order, marks, terminal, attempts)


def find_face(order, marks, recorded):
    selected = Face.read(recorded)
    if selected not in chain(order, marks):
        raise trial.Bad('receipt uses a face missing from this order')
    return selected


def run_board(run, orders, totals):
    indexed = {order.name: order for order in orders}
    counts = {row['order']: row for row in totals}
    if set(indexed) != set(counts):
        raise trial.Bad('run counter omitted prepared orders')
    layouts = {}
    for name, order in indexed.items():
        if order.run != run:
            raise trial.Bad('work from another run in the board')
        row = counts[name]
        stage = 'released' if row['accepted'] else 'waiting' if row['attempts'] else 'prepared'
        cells = layouts.setdefault(order.layout, {'released': [], 'waiting': [], 'prepared': []})
        cells[stage].append(name)
    return {layout: {key: sorted(value) for key, value in cells.items()} for layout, cells in layouts.items()}


def station_copy(order, marks):
    verified = chain(order, marks)
    return {'order': order.doc(), 'reference_layout': list(order.expected()),
            'opening_face': verified[0].doc(), 'recorded_face': verified[-1].doc(),
            'face_changed': len(verified) == 2}
