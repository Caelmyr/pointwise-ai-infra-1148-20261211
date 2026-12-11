"""Physical assignment records verified before making a comparison."""
from dataclasses import dataclass
import hashlib
import json
import re


NAME = re.compile(r'[a-z][a-z0-9-]{0,39}\Z')
HEADS = ('left', 'right')
SIDES = ('a', 'b')
MAX_PAIRS = 64


class Bad(ValueError):
    """Invalid workshop entry."""


class Busy(ValueError):
    """The action conflicts with a recorded item."""


class Absent(LookupError):
    """There is no such item in the current room."""


def tag(value, label):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise Bad(f'{label} requires a lowercase workshop name')
    return value


def one(value, options, label):
    if not isinstance(value, str) or value not in options:
        raise Bad(f'{label} must be one of {", ".join(options)}')
    return value


def number(value, start, finish, label):
    if type(value) is not int or not start <= value <= finish:
        raise Bad(f'{label} must be an integer in [{start}, {finish}]')
    return value


def boolean(value, label):
    if type(value) is not bool:
        raise Bad(f'{label} must be true or false')
    return value


def shape(doc, keys, label):
    if not isinstance(doc, dict) or set(doc) != set(keys):
        raise Bad(f'{label} requires {", ".join(sorted(keys))}')
    return doc


def encoded(doc):
    return json.dumps(doc, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(',', ':'))


def fingerprint(doc):
    return hashlib.sha256(encoded(doc).encode('ascii')).hexdigest()


@dataclass(frozen=True)
class Pair:
    key: str
    head: str
    sheet_a: str
    sheet_b: str
    new_side: str
    passes_a: bool
    passes_b: bool

    @classmethod
    def parse(cls, doc):
        item = shape(doc, ('pair', 'head', 'sheet_a', 'sheet_b', 'new_side', 'passes_a', 'passes_b'), 'paired receipt')
        a, b = tag(item['sheet_a'], 'sheet A'), tag(item['sheet_b'], 'sheet B')
        if a == b:
            raise Bad('the same physical strip cannot be both sides of a pair')
        return cls(tag(item['pair'], 'pair'), one(item['head'], HEADS, 'head'), a, b,
                   one(item['new_side'], SIDES, 'new side'), boolean(item['passes_a'], 'side A result'),
                   boolean(item['passes_b'], 'side B result'))

    def doc(self):
        return {'pair': self.key, 'head': self.head, 'sheet_a': self.sheet_a, 'sheet_b': self.sheet_b,
                'new_side': self.new_side, 'passes_a': self.passes_a, 'passes_b': self.passes_b}

    def results(self):
        if self.new_side == 'a':
            return self.passes_a, self.passes_b
        return self.passes_b, self.passes_a

    def locate(self, sheet):
        if sheet == self.sheet_a:
            side, passed = 'a', self.passes_a
        elif sheet == self.sheet_b:
            side, passed = 'b', self.passes_b
        else:
            raise Absent('strip does not belong to this randomized pair')
        return {'pair': self.key, 'side': side, 'paper': 'new' if self.new_side == side else 'old', 'passed': passed}
