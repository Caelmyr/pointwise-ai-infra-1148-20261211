"""Physical blank orientation, with a separate revision from the order opening."""
from dataclasses import dataclass

from proofpress import plate as plate
from proofpress import trial as trial


@dataclass(frozen=True)
class Face:
    position: str = 'front'
    revision: int = 0

    @classmethod
    def read(cls, doc):
        trial.shape(doc, {'position', 'revision'}, 'input')
        position = trial.one(doc['position'], ('front', 'turned'), 'position')
        revision = trial.number(doc['revision'], 0, 1, 'revision')
        if (position == 'turned') != (revision == 1):
            raise trial.Bad('face and revision disagree')
        return cls(position, revision)

    @property
    def turned(self):
        return self.position == 'turned'

    def opposite(self):
        if self.turned:
            raise trial.Busy('blank already turned')
        return Face('turned', 1)

    def map(self, image):
        return image.mirrored() if self.turned else image

    def physical(self, logical):
        if not 0 <= logical < plate.WIDTH:
            raise trial.Bad('coordinate outside the layout')
        return plate.WIDTH - 1 - logical if self.turned else logical

    def doc(self):
        return {'position': self.position, 'revision': self.revision}


def transfer(current, expected):
    if expected != current.revision:
        raise trial.Busy('turn expected a different face revision')
    return current.opposite()
