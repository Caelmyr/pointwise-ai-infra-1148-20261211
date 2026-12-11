"""The workshop mounts one fixed head per run; the struck image is physical."""
from dataclasses import dataclass
from fractions import Fraction

from proofpress import trial as trial

from .image import Image, REGISTER


TOOLING = {'left': (1, REGISTER), 'right': (REGISTER, 5)}
STRATEGY = 'smallest-exact-tail-then-left'


def tail_probability(head_row):
    value = head_row['estimate']
    if value is None:
        return None
    return Fraction(value)


def choose(report):
    """Pick one qualified head under a fixed, explainable rule.

    Strategy: among heads qualified by the one-sided paired exact test, take
    the smallest exact tail probability; ties (the two heads share archived
    evidence in the paired batches) are broken by the fixed left-before-right
    workshop order so the same report always mounts the same head.
    """
    ranked = sorted(
        (head for head in report['eligible'] if tail_probability(report['heads'][head]) is not None),
        key=lambda head: (tail_probability(report['heads'][head]), trial.HEADS.index(head)))
    return ranked[0] if ranked else None


def strategy_report(report, chosen):
    candidates = []
    for head in trial.HEADS:
        row = report['heads'][head]
        candidates.append({'head': head, 'qualified': row['qualified'], 'cause': row['cause'],
                           'tail_probability': row['estimate'], 'selectable': head in report['eligible']})
    return {'name': STRATEGY,
            'rule': 'among qualified heads choose the smallest exact tail probability; '
                    'ties resolve left before right',
            'chosen': chosen, 'candidates': candidates}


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
    strategy = strategy_report(report, mount.head if mount is not None else None)
    if mount is None:
        return {'run': run, 'trial': report['trial'], 'status': 'held', 'eligible': report['eligible'],
                'strategy': strategy,
                'deferred_layouts': sorted(f'margin-{head}' for head in trial.HEADS
                                           if head not in report['eligible']),
                'source_digest': report['source_digest']}
    deferred = [head for head in trial.HEADS if head != mount.head]
    return {'status': 'mounted', 'mount': mount.doc(), 'eligible': report['eligible'],
            'strategy': strategy,
            'deferred_layouts': [f'margin-{head}' for head in deferred],
            'note': 'one run fixes one head; orders whose layout needs another head '
                    'remain pending until a later qualified run or a manual /mount',
            'source_digest': report['source_digest']}


def tooling():
    return [{'head': head, 'front_word': Image.from_positions(layout).wire().hex(), 'register': REGISTER}
            for head, layout in TOOLING.items()]
