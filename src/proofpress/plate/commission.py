"""The workshop mounts one fixed head per run; the struck image is physical."""
from dataclasses import dataclass

from proofpress import trial as trial

from .image import Image, REGISTER


TOOLING = {'left': (1, REGISTER), 'right': (REGISTER, 5)}


def choose(report):
    return next(iter(report['eligible']), None)


@dataclass(frozen=True)
class Mount:
    run: str
    head: str
    origin: str
    evidence: str | None

    @classmethod
    def manual(cls, doc):
        trial.shape(doc, {'run', 'head'}, 'input')
        return cls(trial.tag(doc['run'], 'run'), trial.one(doc['head'], trial.HEADS, 'head'), 'manual', None)

    @classmethod
    def approve(cls, run, report):
        chosen = choose(report)
        if chosen is None:
            return None
        if chosen not in report['eligible']:
            raise trial.Bad('mount strategy selected an ineligible head')
        return cls(run, chosen, 'trial', report['trial'])

    def strike(self, turned):
        blank = Image.from_positions(TOOLING[self.head])
        return blank.mirrored() if turned else blank

    def doc(self):
        return {'run': self.run, 'head': self.head, 'origin': self.origin, 'evidence': self.evidence}


def clearance(run, report, mount):
    if mount is None:
        return {'run': run, 'trial': report['trial'], 'status': 'held', 'eligible': report['eligible'],
                'source_digest': report['source_digest']}
    return {'status': 'mounted', 'mount': mount.doc(), 'eligible': report['eligible'],
            'source_digest': report['source_digest']}


def tooling():
    return [{'head': head, 'front_word': Image.from_positions(layout).wire().hex(), 'register': REGISTER}
            for head, layout in TOOLING.items()]
