"""Receipts refer to one scan and the face used for its inspection."""
from proofpress import carrier as carrier
from proofpress import plate as plate
from proofpress import trial as trial

from .gate import inspect


REASONS = ('register-absent', 'layout-mismatch', 'clear')
RECEIPT_FIELDS = {'order', 'run', 'layout', 'attempt', 'face', 'logical_holes', 'cause', 'status',
                  'word', 'physical_holes', 'image_digest', 'receipt_digest'}


def seal(order, scan, current):
    face, logical, cause = inspect(order, scan, current)
    payload = {'order': order.name, 'run': order.run, 'layout': order.layout, 'attempt': scan.attempt,
               'face': face.doc(), 'logical_holes': list(logical), 'cause': cause,
               'status': 'accepted' if cause == 'clear' else 'held', **scan.image.view()}
    return {**payload, 'receipt_digest': trial.fingerprint(payload)}


def open_receipt(stored):
    trial.shape(stored, RECEIPT_FIELDS, 'receipt')
    validate_identity(stored)
    payload = dict(stored)
    digest = payload.pop('receipt_digest', None)
    if digest != trial.fingerprint(payload):
        raise trial.Bad('receipt digest mismatch')
    face = carrier.Face.read(payload['face'])
    image = plate.valid_image_fields(payload)
    if list(face.map(image).positions()) != payload['logical_holes']:
        raise trial.Bad('receipt word and recorded face disagree')
    cause = trial.one(payload['cause'], REASONS, 'cause')
    status = 'accepted' if cause == 'clear' else 'held'
    if (cause == 'register-absent') == image.has_register():
        raise trial.Bad('receipt register verdict contradicts its word')
    if status != payload['status']:
        raise trial.Bad('receipt status and cause disagree')
    return stored


def replay(previous, scan):
    verified = open_receipt(previous)
    if verified['word'] != scan.image.wire().hex():
        raise trial.Busy('attempt ID already belongs to another word')
    return verified


def summary(stored):
    checked = open_receipt(stored)
    return {key: checked[key] for key in ('attempt', 'status', 'cause', 'face', 'receipt_digest')}


def receipt_request(doc):
    trial.shape(doc, {'order', 'attempt'}, 'input')
    return trial.tag(doc['order'], 'order'), trial.tag(doc['attempt'], 'attempt')


def check_readback(doc, raw):
    """Check a collected file against its immutable inspection receipt."""
    stored = open_receipt(doc)
    candidate = plate.Image.from_bytes(raw)
    if candidate.wire().hex() != stored['word']:
        raise trial.Bad('scan file did not come from this receipt')
    return summary(stored)


def history(order, rows):
    attempts = [summary(row) for row in rows]
    if any(row['order'] != order.name for row in rows):
        raise trial.Bad('different order mixed into the inspection history')
    return attempts


def validate_identity(stored):
    order = carrier.Order.prepare({key: stored[key] for key in ('order', 'run', 'layout')})
    trial.tag(stored['attempt'], 'attempt')
    return order


def inspect_file(stored, raw):
    checked = open_receipt(stored)
    result = check_readback(checked, raw)
    order = validate_identity(checked)
    return {'order': order.name, 'layout': order.layout, 'word': checked['word'],
            'image_digest': checked['image_digest'], **result}
