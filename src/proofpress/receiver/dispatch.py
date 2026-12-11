"""Hand the etched binary to the gallery from the recorded acceptance."""
from proofpress import carrier as carrier
from proofpress import plate as plate
from proofpress import trial as trial

from .receipt import open_receipt


def same_order(order, receipt):
    for key, value in (('order', order.name), ('run', order.run), ('layout', order.layout)):
        if receipt[key] != value:
            raise trial.Bad(f'cannot dispatch: receipt {key} differs from the order')
    return receipt


def dispatch(order, accepted, stored):
    if accepted is None:
        return {'order': order.name, 'layout': order.layout, 'status': 'pending'}
    if stored is None:
        raise trial.Bad('accepted scan is missing')
    receipt = same_order(order, open_receipt(stored))
    if receipt['attempt'] != accepted or receipt['status'] != 'accepted':
        raise trial.Bad('dispatch record does not point to an accepted scan')
    return {'order': order.name, 'run': order.run, 'layout': order.layout, 'status': 'dispatched',
            'attempt': accepted, 'word': receipt['word'], 'image_digest': receipt['image_digest'],
            'receipt_digest': receipt['receipt_digest'], 'face': receipt['face']}


def inspect_dispatch(order, dispatch_doc, input_word):
    """Read the actual bytes handed to a collection point."""
    if dispatch_doc['status'] != 'dispatched':
        raise trial.Busy('no accepted word to collect')
    same_order(order, dispatch_doc)
    image = plate.Image.from_hex(input_word)
    same_image = image.view()['image_digest'] == dispatch_doc['image_digest']
    face = carrier.Face.read(dispatch_doc['face'])
    return {'order': order.name, 'attempt': dispatch_doc['attempt'], 'same_image': same_image,
            'receipt_digest': dispatch_doc['receipt_digest'], 'face': face.doc()}


def collection_request(doc):
    trial.shape(doc, {'order', 'word'}, 'gallery collection check')
    return trial.tag(doc['order'], 'order'), doc['word']


def identify(order, receipt, faces):
    checked = same_order(order, open_receipt(receipt))
    carrier.find_face(order, faces, checked['face'])
    return checked


def issue_copy(order, faces, terminal, receipt):
    if terminal is None:
        return {'order': order.name, 'status': 'pending'}
    handoff = dispatch(order, terminal, receipt)
    verified = identify(order, receipt, faces)
    basis = carrier.station_copy(order, faces)
    return {'order': order.name, 'status': 'dispatched', 'work_order': basis,
            'handoff': handoff, 'inspection': verified}


def prove_copy(order, report, raw):
    if report['status'] != 'dispatched':
        raise trial.Busy('copy has no dispatch')
    handoff, inspection = report['handoff'], report['inspection']
    serialized = plate.Image.from_bytes(raw).wire().hex()
    verdict = inspect_dispatch(order, handoff, serialized)
    verified = same_order(order, open_receipt(inspection))
    if verdict['receipt_digest'] != verified['receipt_digest'] or serialized != verified['word']:
        raise trial.Bad('inspection and handoff describe different punch words')
    if verdict['face'] != verified['face'] or verdict['attempt'] != verified['attempt']:
        raise trial.Bad('inspection and handoff refer to different attempts')
    return verdict
