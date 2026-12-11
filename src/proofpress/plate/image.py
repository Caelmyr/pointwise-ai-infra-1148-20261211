"""Physical seven-cell punch word shared with the inspection bench."""
from dataclasses import dataclass
from hashlib import sha256
from struct import Struct

from proofpress import trial as trial


WIDTH = 7
REGISTER = 3
SIGNATURE = b'PST1'
WORD = Struct('>4sBB')


@dataclass(frozen=True)
class Image:
    mask: int

    @classmethod
    def from_bytes(cls, raw):
        if len(raw) != WORD.size:
            raise trial.Bad('a punch word contains exactly six bytes')
        magic, width, mask = WORD.unpack(raw)
        if magic != SIGNATURE or width != WIDTH or mask >= (1 << WIDTH):
            raise trial.Bad('invalid punch word header, width or padding')
        return cls(mask)

    @classmethod
    def from_hex(cls, child):
        if not isinstance(child, str) or len(child) != WORD.size * 2:
            raise trial.Bad('word must be twelve hexadecimal digits')
        try:
            raw = bytes.fromhex(child)
        except ValueError as err:
            raise trial.Bad('word must be twelve hexadecimal digits') from err
        return cls.from_bytes(raw)

    @classmethod
    def from_positions(cls, cells):
        mask = 0
        for cell in cells:
            if type(cell) is not int or not 0 <= cell < WIDTH:
                raise trial.Bad('hole outside the punch word')
            mask |= 1 << cell
        return cls(mask)

    def positions(self):
        return tuple(cell for cell in range(WIDTH) if self.mask & (1 << cell))

    def wire(self):
        return WORD.pack(SIGNATURE, WIDTH, self.mask)

    def mirrored(self):
        return self.from_positions(WIDTH - 1 - cell for cell in self.positions())

    def has_register(self):
        return bool(self.mask & (1 << REGISTER))

    def view(self):
        return {'word': self.wire().hex(), 'physical_holes': list(self.positions()),
                'image_digest': sha256(self.wire()).hexdigest()}


def read_stream(source):
    """Read one complete scan file and reject extra bytes at the bench."""
    return Image.from_bytes(source.read(WORD.size + 1))
