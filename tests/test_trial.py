import unittest

from proofpress.scenarios import observations
from proofpress import trial as trial


class TestTrial(unittest.TestCase):
    def setUp(self):
        self.data = observations('panel', 3)

    def test_swapping_material_side_preserves_paired_result(self):
        first, second = map(trial.Pair.parse, self.data['pairs'][:2])
        self.assertNotEqual(first.new_side, second.new_side)
        self.assertEqual(first.results(), (True, False))
        self.assertEqual(second.results(), first.results())
        self.assertEqual(first.locate(first.sheet_a)['paper'], 'old')

    def test_reorder_and_exact_replay_preserve_the_archive(self):
        name, pairs = trial.order_records(self.data)
        rows = self.data['pairs']
        replay = {'trial': name, 'pairs': [rows[-1], *reversed(rows)]}
        _, retransmitted = trial.order_records(replay)
        self.assertEqual(len(pairs), len(rows))
        self.assertEqual(trial.archive(name, retransmitted), trial.archive(name, pairs))

    def test_conflicting_pair_replay_is_rejected(self):
        initial = self.data['pairs'][0]
        self.data['pairs'].append({**initial, 'passes_a': not initial['passes_a']})
        with self.assertRaisesRegex(trial.Busy, 'differs'):
            trial.order_records(self.data)

    def test_physical_strip_cannot_cross_heads(self):
        self.data['pairs'][-1]['sheet_b'] = self.data['pairs'][0]['sheet_a']
        name, pairs = trial.order_records(self.data)
        with self.assertRaisesRegex(trial.Busy, 'independent pair'):
            trial.archive(name, pairs)

    def test_duplicate_strip_within_pair_is_rejected(self):
        row = self.data['pairs'][0]
        row['sheet_b'] = row['sheet_a']
        with self.assertRaisesRegex(trial.Bad, 'same physical strip'):
            trial.Pair.parse(row)

    def test_oversupported_single_head_is_rejected(self):
        data = observations('panel', trial.MAX_PAIRS)
        original = data['pairs'][0]
        data['pairs'][-1] = {**original, 'pair': 'extra', 'sheet_a': 'x-a', 'sheet_b': 'x-b'}
        name, pairs = trial.order_records(data)
        with self.assertRaisesRegex(trial.Busy, 'too many'):
            trial.archive(name, pairs)

    def test_exposure_counts_both_physical_sides(self):
        name, pairs = trial.order_records(self.data)
        census = trial.exposure(name, pairs)
        self.assertEqual(census['support'], {'left': 3, 'right': 3})
        left = census['counts']['left']
        self.assertEqual(left['a']['new'], {'strips': 1, 'passes': 1})
        self.assertEqual(left['b']['old'], {'strips': 1, 'passes': 0})
        self.assertEqual(trial.transferred(pairs, census), census)
        left['a']['old']['strips'] = 0
        with self.assertRaisesRegex(trial.Bad, 'omits'):
            trial.transferred(pairs, census)

    def test_specimens_preserve_request_order_and_assignment(self):
        name, pairs = trial.order_records(self.data)
        request = {'trial': name, 'pairs': ['left-1', 'left-0']}
        _, keys = trial.specimen_request(request)
        result = trial.specimen(name, pairs, keys)['specimens']
        self.assertEqual([record['pair'] for record in result], request['pairs'])
        self.assertEqual([record['observations'][0]['paper'] for record in result], ['new', 'old'])
        with self.assertRaises(trial.Absent):
            trial.specimen(name, pairs, ['unknown'])

    def test_typed_boolean_neither_integer_nor_string(self):
        for value in (0, 1, 'yes', None):
            with self.subTest(value=value), self.assertRaises(trial.Bad):
                trial.Pair.parse({**self.data['pairs'][0], 'passes_a': value})
