import unittest

from proofpress import carrier as carrier
from proofpress import plate as plate
from proofpress import trial as trial


class TestCarrier(unittest.TestCase):
    def setUp(self):
        self.order = carrier.Order.prepare({'order': 'label', 'run': 'shift', 'layout': 'margin-left'})
        self.front = self.order.opening
        self.turned = carrier.transfer(self.front, 0)
        self.marks = [self.front.doc(), self.turned.doc()]

    def test_front_to_turned_has_same_center_and_reversed_margin(self):
        self.assertEqual(self.order.expected(), (1, 3))
        self.assertEqual(self.order.expectation(self.front), [1, 3])
        self.assertEqual(self.order.expectation(self.turned), [3, 5])
        self.assertEqual(self.turned.physical(plate.REGISTER), plate.REGISTER)
        sample = plate.Image.from_positions([3, 5])
        self.assertEqual(self.turned.map(sample).positions(), (1, 3))

    def test_stale_turn_does_not_advance_state(self):
        with self.assertRaisesRegex(trial.Busy, 'different face'):
            carrier.transfer(self.front, 1)
        self.assertEqual(self.front.doc(), {'position': 'front', 'revision': 0})

    def test_second_turn_is_rejected(self):
        with self.assertRaisesRegex(trial.Busy, 'already turned'):
            carrier.transfer(self.turned, 1)
        self.assertEqual(self.turned.doc(), {'position': 'turned', 'revision': 1})

    def test_history_does_not_reassign_a_prior_attempt(self):
        earlier = {'attempt': 'first', 'status': 'held', 'face': self.front.doc()}
        later = {'attempt': 'second', 'status': 'accepted', 'face': self.turned.doc()}
        card = carrier.card_with_index(self.order, self.marks, 'second', [earlier, later])
        self.assertEqual(card['face_history'][0]['attempts'], ['first'])
        self.assertEqual(card['face_history'][1]['attempts'], ['second'])
        self.assertEqual(card['expected_physical_holes'], [3, 5])
        self.assertEqual(card['status'], 'accepted')

    def test_missing_face_and_impossible_transfers_fail(self):
        for marks in ([], [self.marks[1]], [*self.marks, self.marks[0]]):
            with self.subTest(marks=marks), self.assertRaises(trial.Bad):
                carrier.chain(self.order, marks)
        with self.assertRaisesRegex(trial.Bad, 'missing from this order'):
            carrier.find_face(self.order, self.marks[:1], self.turned.doc())

    def test_turn_request_requires_real_integer_revision(self):
        with self.assertRaises(trial.Bad):
            carrier.turn_request({'order': 'label', 'revision': False})
        self.assertEqual(carrier.turn_request({'order': 'label', 'revision': 0}), ('label', 0))

    def test_terminal_attempt_must_link_to_last_acceptance(self):
        attempt = {'attempt': 'first', 'status': 'accepted', 'face': self.front.doc()}
        with self.assertRaisesRegex(trial.Bad, 'missing from dispatch index'):
            carrier.card_with_index(self.order, self.marks, None, [attempt])
        with self.assertRaisesRegex(trial.Bad, 'continued after acceptance'):
            carrier.card_with_index(self.order, self.marks, 'first', [attempt, {**attempt, 'attempt': 'second', 'status': 'held'}])

    def test_run_board_does_not_count_waiting_work_as_released(self):
        other = carrier.Order.prepare({'order': 'other', 'run': 'shift', 'layout': 'margin-left'})
        tally = [{'order': 'label', 'attempts': 1, 'accepted': False}, {'order': 'other', 'attempts': 2, 'accepted': True}]
        result = carrier.run_board('shift', [self.order, other], tally)
        self.assertEqual(result['margin-left'], {'released': ['other'], 'waiting': ['label'], 'prepared': []})
        with self.assertRaisesRegex(trial.Bad, 'omitted'):
            carrier.run_board('shift', [self.order, other], tally[:1])
