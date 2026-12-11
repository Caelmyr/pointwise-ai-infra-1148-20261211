"""Inspection rules used by the current shop floor."""
from dataclasses import dataclass

from proofpress import plate as plate
from proofpress import trial as trial


@dataclass(frozen=True)
class Scan:
    order: str
    attempt: str
    image: plate.Image

    @classmethod
    def submit(cls, doc):
        trial.shape(doc, {'order', 'attempt', 'word'}, 'input')
        return cls(trial.tag(doc['order'], 'order'), trial.tag(doc['attempt'], 'attempt'),
                   plate.Image.from_hex(doc['word']))


def observed_face(order, latest):
    """The inspection bench reads the physical face currently on the order."""
    return latest


def fits(expected, observed):
    """The physical word must reproduce every expected hole position, not
    merely the same number of holes."""
    return sorted(expected) == sorted(observed)


def inspect(order, scan, latest):
    if scan.order != order.name:
        raise trial.Bad('punch belongs to a different order')
    face = observed_face(order, latest)
    logical = face.map(scan.image).positions()
    if not scan.image.has_register():
        return face, logical, 'register-absent'
    if not fits(order.expected(), logical):
        return face, logical, 'layout-mismatch'
    return face, logical, 'clear'
