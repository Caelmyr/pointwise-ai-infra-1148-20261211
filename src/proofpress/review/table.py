"""The paired success table and the counters seen at the bench."""
from dataclasses import dataclass
from fractions import Fraction

from proofpress import trial as trial


@dataclass(frozen=True)
class Table:
    new_only: int = 0
    old_only: int = 0
    both: int = 0
    neither: int = 0

    @classmethod
    def read(cls, doc):
        keys = ('new_only', 'old_only', 'both', 'neither')
        fields = trial.shape(doc, keys, 'paired table')
        parts = [trial.number(fields[key], 0, trial.MAX_PAIRS, key) for key in keys]
        if sum(parts) > trial.MAX_PAIRS:
            raise trial.Bad('invalid count of independent pairs')
        return cls(*parts)

    @property
    def support(self):
        return self.new_only + self.old_only + self.both + self.neither

    @property
    def discordant(self):
        return self.new_only + self.old_only

    @property
    def signed(self):
        return self.new_only - self.old_only

    def merge(self, right):
        return Table(self.new_only + right.new_only, self.old_only + right.old_only,
                     self.both + right.both, self.neither + right.neither)

    def doc(self):
        return {'new_only': self.new_only, 'old_only': self.old_only, 'both': self.both, 'neither': self.neither}

    def margins(self):
        return {'new_passes': self.new_only + self.both, 'old_passes': self.old_only + self.both, 'pairs': self.support}

    def visit(self):
        shift = Fraction(self.signed, self.support) if self.support else None
        return {**self.doc(), **self.margins(), 'discordant': self.discordant,
                'rate_shift': str(shift) if shift is not None else None}


def reduction(pairs):
    counters = [[0] * 4 for _ in trial.HEADS]
    for pair in pairs:
        new, old = pair.results()
        bucket = 2 if new and old else 0 if new else 1 if old else 3
        counters[trial.HEADS.index(pair.head)][bucket] += 1
    return {head: Table(*row) for head, row in zip(trial.HEADS, counters, strict=True)}
