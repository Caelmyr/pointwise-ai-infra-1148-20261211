from io import BytesIO
import unittest

from proofpress import plate as plate
from proofpress import trial as trial


class TestPlate(unittest.TestCase):
    def setUp(self):
        self.mount = plate.Mount.manual({'run': 'run-a', 'head': 'left'})

    def test_front_and_turned_words_share_register(self):
        front, turned = self.mount.strike(False), self.mount.strike(True)
        self.assertEqual(front.wire(), bytes.fromhex('50535431070a'))
        self.assertEqual(turned.wire(), bytes.fromhex('505354310728'))
        self.assertEqual(front.mirrored().mirrored(), front)
        self.assertTrue(front.has_register() and turned.has_register())
        self.assertEqual(front.positions(), (1, 3))
        self.assertEqual(turned.positions(), (3, 5))

    def test_unused_high_bit_rejected(self):
        for word in ('50535431078a', '50535431068a', '50535432070a'):
            with self.subTest(word=word), self.assertRaisesRegex(trial.Bad, 'header, width or padding'):
                plate.Image.from_hex(word)

    def test_short_and_trailing_words_rejected(self):
        physical = self.mount.strike(False).wire()
        self.assertEqual(plate.read_stream(BytesIO(physical)), self.mount.strike(False))
        for blob in (physical[:-1], physical + b'\x00', b''):
            with self.subTest(blob=blob), self.assertRaises(trial.Bad):
                plate.read_stream(BytesIO(blob))

    def test_tooling_reports_both_templates(self):
        entries = {item['head']: plate.Image.from_hex(item['front_word']) for item in plate.tooling()}
        self.assertEqual(set(entries), {'left', 'right'})
        self.assertEqual(entries['left'].mirrored(), entries['right'])
        self.assertEqual(entries['right'].positions(), (3, 5))

    def test_readback_requires_stated_origin(self):
        mount = self.mount.doc()
        self.assertEqual(plate.validate_mount(mount), self.mount)
        with self.assertRaisesRegex(trial.Bad, 'no trial evidence'):
            plate.validate_mount({**mount, 'evidence': 'trial'})
        with self.assertRaisesRegex(trial.Bad, 'evidence'):
            plate.validate_mount({**mount, 'origin': 'trial'})

    def test_caliper_card_signals_wrong_face_copy(self):
        card = plate.strikes(self.mount)
        self.assertEqual(plate.read_samples(card), self.mount)
        card['samples'][1] = {**self.mount.strike(False).view(), 'position': 'turned'}
        with self.assertRaisesRegex(trial.Bad, 'unexpected strike'):
            plate.read_samples(card)

    def test_digested_word_extraction_compares_real_payload(self):
        image = self.mount.strike(False)
        self.assertEqual(plate.out_bytes(image.view()), image.wire())
        corrupted = {**image.view(), 'word': self.mount.strike(True).wire().hex()}
        with self.assertRaisesRegex(trial.Bad, 'digest'):
            plate.out_bytes(corrupted)

    def test_caliper_differences_retain_added_and_missing_holes(self):
        measured = plate.Image.from_positions([2, 3])
        audit = plate.press_evidence(self.mount, {'position': 'front', 'revision': 0}, measured)
        self.assertEqual(audit['missing'], [1])
        self.assertEqual(audit['added'], [2])
        self.assertFalse(audit['reproduced'])
        self.assertTrue(audit['register_present'])

    def test_out_of_range_marks_and_booleans_do_not_encode(self):
        for position in (-1, 7, True):
            with self.subTest(position=position), self.assertRaises(trial.Bad):
                plate.Image.from_positions([3, position])
