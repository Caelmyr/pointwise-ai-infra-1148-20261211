"""Caliper readback of the currently mounted head and its stamped word."""
from proofpress import trial as trial

from .commission import TOOLING, Mount
from .image import Image, REGISTER, WIDTH


def validate_mount(doc):
    trial.shape(doc, {'run', 'head', 'origin', 'evidence'}, 'mount receipt')
    run = trial.tag(doc['run'], 'run')
    head = trial.one(doc['head'], TOOLING, 'head')
    origin = trial.one(doc['origin'], ('trial', 'manual'), 'origin')
    evidence = doc['evidence']
    if origin == 'trial':
        evidence = trial.tag(evidence, 'evidence')
    elif evidence is not None:
        raise trial.Bad('manual mount has no trial evidence')
    return Mount(run, head, origin, evidence)


def strikes(mount):
    samples = []
    for position, turned in (('front', False), ('turned', True)):
        image = mount.strike(turned)
        samples.append({'position': position, **image.view()})
    return {'mount': mount.doc(), 'width': WIDTH, 'registration': REGISTER, 'samples': samples}


def stock_readback(image):
    holes = image.positions()
    heads = [head for head, cells in TOOLING.items() if cells == holes]
    return {'width': WIDTH, 'registration': REGISTER,
            'register_present': image.has_register(), 'front_heads': heads,
            'turned_heads': [head for head, cells in TOOLING.items() if cells == image.mirrored().positions()],
            **image.view()}


def describe_word(doc):
    trial.shape(doc, {'word'}, 'punch readback')
    return stock_readback(Image.from_hex(doc['word']))


def out_bytes(response):
    field = response.get('word')
    if field is None:
        raise trial.Bad('operation did not return a physical word')
    image = Image.from_hex(field)
    if response.get('image_digest') != image.view()['image_digest']:
        raise trial.Bad('physical word does not match its image digest')
    return image.wire()


def compare_words(expected, scanned):
    nominal = set(expected.positions())
    observed = set(scanned.positions())
    return {'missing': sorted(nominal - observed), 'added': sorted(observed - nominal),
            'reproduced': expected == scanned, 'register_present': scanned.has_register()}


def press_evidence(mount, face, scanned):
    nominal = mount.strike(face['position'] == 'turned')
    return {'run': mount.run, 'head': mount.head, 'face': face,
            'expected': nominal.view(), 'measured': scanned.view(), **compare_words(nominal, scanned)}


def valid_image_fields(document):
    image = Image.from_hex(document['word'])
    view = image.view()
    if view['image_digest'] != document.get('image_digest'):
        raise trial.Bad('word digest mismatch')
    if 'physical_holes' in document and view['physical_holes'] != document['physical_holes']:
        raise trial.Bad('punch positions do not match the encoded word')
    return image


def read_samples(card):
    mount = validate_mount(card['mount'])
    if card['width'] != WIDTH or card['registration'] != REGISTER:
        raise trial.Bad('caliper card is for another press')
    samples = card['samples']
    if [sample['position'] for sample in samples] != ['front', 'turned']:
        raise trial.Bad('caliper card lacks one of the test faces')
    for sample in samples:
        image = valid_image_fields(sample)
        turned = sample['position'] == 'turned'
        if image != mount.strike(turned):
            raise trial.Bad('caliper card contains an unexpected strike')
    return mount
