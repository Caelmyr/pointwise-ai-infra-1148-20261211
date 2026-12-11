import unittest

from proofpress import carrier as carrier
from proofpress import receiver as receiver
from proofpress import trial as trial


class TestReceiver(unittest.TestCase):
    def setUp(self):
        self.order = carrier.Order.prepare({'order': 'work', 'run': 'shift', 'layout': 'margin-left'})
        self.scan = receiver.Scan.submit({'order': 'work', 'attempt': 'first', 'word': '50535431070a'})
        self.front = carrier.Face()
        self.receipt = receiver.seal(self.order, self.scan, self.front)

    def test_valid_front_receipt_keeps_the_original_word(self):
        read = receiver.open_receipt(self.receipt)
        self.assertEqual(read, self.receipt)
        self.assertEqual(read['status'], 'accepted')
        self.assertEqual(read['face'], self.front.doc())
        self.assertEqual(read['word'], self.scan.image.wire().hex())
        self.assertEqual(read['logical_holes'], [1, 3])

    def test_missing_registration_is_held_even_with_two_holes(self):
        scan = receiver.Scan.submit({'order': 'work', 'attempt': 'scan', 'word': '505354310706'})
        read = receiver.seal(self.order, scan, self.front)
        self.assertEqual(read['status'], 'held')
        self.assertEqual(read['cause'], 'register-absent')
        self.assertEqual(read['physical_holes'], [1, 2])

    def test_right_count_wrong_positions_is_held(self):
        # 50535431070c carries the register hole and two holes overall, but the
        # margin hole sits at physical 2 instead of 1 for margin-left.
        scan = receiver.Scan.submit({'order': 'work', 'attempt': 'scan', 'word': '50535431070c'})
        read = receiver.seal(self.order, scan, self.front)
        self.assertEqual(read['status'], 'held')
        self.assertEqual(read['cause'], 'layout-mismatch')
        self.assertEqual(read['physical_holes'], [2, 3])
        self.assertEqual(read['logical_holes'], [2, 3])

    def test_inspection_uses_the_recorded_face_not_the_opening_face(self):
        turned = carrier.transfer(self.front, 0)
        # A turned margin-left blank expects physical holes 3 and 5; the scan
        # is mapped back to the front-layout logical holes 1 and 3.
        scan = receiver.Scan.submit({'order': 'work', 'attempt': 'back', 'word': '505354310728'})
        read = receiver.seal(self.order, scan, turned)
        self.assertEqual(read['status'], 'accepted')
        self.assertEqual(read['cause'], 'clear')
        self.assertEqual(read['face'], turned.doc())
        self.assertEqual(read['physical_holes'], [3, 5])
        self.assertEqual(read['logical_holes'], [1, 3])
        # The same physical word on a front face is a layout mismatch.
        front_read = receiver.seal(self.order, scan, self.front)
        self.assertEqual(front_read['cause'], 'layout-mismatch')

    def test_mismatched_order_cannot_be_inspected(self):
        scan = receiver.Scan.submit({'order': 'other', 'attempt': 'first', 'word': self.receipt['word']})
        with self.assertRaisesRegex(trial.Bad, 'different order'):
            receiver.seal(self.order, scan, self.front)

    def test_exact_replay_checks_the_same_physical_word(self):
        self.assertEqual(receiver.replay(self.receipt, self.scan), self.receipt)
        changed = receiver.Scan.submit({'order': 'work', 'attempt': 'first', 'word': '505354310728'})
        with self.assertRaisesRegex(trial.Busy, 'another word'):
            receiver.replay(self.receipt, changed)

    def test_tampered_receipt_independently_rejected_on_readback(self):
        changed = {**self.receipt, 'logical_holes': [3, 5]}
        with self.assertRaisesRegex(trial.Bad, 'digest mismatch'):
            receiver.open_receipt(changed)
        del changed['receipt_digest']
        changed['receipt_digest'] = trial.fingerprint(changed)
        with self.assertRaisesRegex(trial.Bad, 'recorded face disagree'):
            receiver.open_receipt(changed)

    def test_pending_dispatch_has_no_payload(self):
        handoff = receiver.dispatch(self.order, None, None)
        self.assertEqual(handoff, {'order': 'work', 'layout': 'margin-left', 'status': 'pending'})
        with self.assertRaisesRegex(trial.Busy, 'no accepted word'):
            receiver.inspect_dispatch(self.order, handoff, self.receipt['word'])

    def test_collection_compares_binary_and_face_record(self):
        copy = receiver.issue_copy(self.order, [self.front.doc()], 'first', self.receipt)
        check = receiver.prove_copy(self.order, copy, self.scan.image.wire())
        self.assertTrue(check['same_image'])
        self.assertEqual(check['face'], self.front.doc())
        self.assertEqual(check['receipt_digest'], self.receipt['receipt_digest'])
        with self.assertRaisesRegex(trial.Bad, 'different punch words'):
            receiver.prove_copy(self.order, copy, bytes.fromhex('505354310728'))

    def test_readback_from_wrong_run_cannot_be_reused(self):
        order = carrier.Order.prepare({'order': 'work', 'run': 'other-run', 'layout': 'margin-left'})
        with self.assertRaisesRegex(trial.Bad, 'receipt run differs'):
            receiver.dispatch(order, 'first', self.receipt)

    def test_readback_checks_real_file(self):
        verdict = receiver.check_readback(self.receipt, self.scan.image.wire())
        self.assertEqual(verdict['receipt_digest'], self.receipt['receipt_digest'])
        with self.assertRaisesRegex(trial.Bad, 'did not come from'):
            receiver.check_readback(self.receipt, bytes.fromhex('505354310708'))

    def test_collection_rejects_old_word_with_self_consistent_but_wrong_receipt(self):
        audit = receiver.inspect_file(self.receipt, self.scan.image.wire())
        self.assertEqual(audit['face'], self.front.doc())
        self.assertEqual(audit['status'], 'accepted')
        self.assertEqual(audit['image_digest'], self.receipt['image_digest'])
        false = {**self.receipt, 'cause': 'register-absent', 'status': 'held'}
        del false['receipt_digest']
        false['receipt_digest'] = trial.fingerprint(false)
        with self.assertRaisesRegex(trial.Bad, 'register verdict contradicts'):
            receiver.inspect_file(false, self.scan.image.wire())

    def test_incomplete_turn_receipt_cannot_be_treated_as_opening_record(self):
        missing = dict(self.receipt)
        del missing['face']
        with self.assertRaisesRegex(trial.Bad, 'requires'):
            receiver.open_receipt(missing)
        closed = {**self.receipt, 'face': {'position': 'turned', 'revision': 0}}
        del closed['receipt_digest']
        closed['receipt_digest'] = trial.fingerprint(closed)
        with self.assertRaisesRegex(trial.Bad, 'face and revision disagree'):
            receiver.open_receipt(closed)
