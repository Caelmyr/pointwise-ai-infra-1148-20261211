from fractions import Fraction
import unittest

from proofpress import review as review
from proofpress.review.gate import METHOD, exact_tail, read_decision
from proofpress.scenarios import observations
from proofpress import trial as trial


class TestReview(unittest.TestCase):
    @staticmethod
    def pairs(name, count):
        return trial.order_records(observations(name, count))[1]

    def test_discordant_margins_and_unchanged_cells(self):
        table = review.Table(2, 1, 3, 7)
        self.assertEqual(table.margins(), {'new_passes': 5, 'old_passes': 4, 'pairs': 13})
        self.assertEqual(table.visit()['rate_shift'], '1/13')
        self.assertEqual(table.visit()['discordant'], 3)
        self.assertEqual(review.Table.read(table.doc()), table)

    def test_cell_merge_matches_partitioned_trial(self):
        pairs = self.pairs('trial', 6)
        whole = review.reduction(pairs)
        left = review.reduction(pairs[::2])
        right = review.reduction(pairs[1::2])
        for head in trial.HEADS:
            self.assertEqual(left[head].merge(right[head]), whole[head])

    def test_unsupported_head_has_an_absent_rate(self):
        pairs = tuple(pair for pair in self.pairs('trial', 6) if pair.head == 'left')
        report = review.inspect('trial', pairs)
        empty = report['heads']['right']
        self.assertEqual(empty['counts']['pairs'], 0)
        self.assertEqual(empty['cause'], 'not-enough-pairs')
        self.assertIsNone(empty['estimate'])
        self.assertIsNone(empty['counts']['rate_shift'])
        self.assertIsNone(empty['exact_test']['tail_probability'])
        self.assertFalse(empty['exact_test']['passes_alpha'])
        self.assertFalse(review.accepts(report, 'right'))
        self.assertTrue(review.accepts(report, 'left'))

    def test_under_minimum_support_does_not_mount(self):
        report = review.inspect('trial', self.pairs('trial', 5))
        self.assertEqual(report['eligible'], [])
        self.assertEqual(report['controls']['minimum_pairs'], 6)
        self.assertEqual(review.availability(report), dict.fromkeys(trial.HEADS, 'not-enough-pairs'))

    def test_independent_head_witnesses_match_physical_allocation(self):
        pairs = self.pairs('trial', 7)
        result = review.witness('trial', pairs, 'right')
        self.assertEqual(len(result['evidence']), 7)
        self.assertTrue(all(row['pair'].startswith('right-') for row in result['evidence']))
        self.assertEqual(sum(row['signed_difference'] for row in result['evidence']), 7)
        self.assertEqual(result['reported']['assignment'], {'new_a': 3, 'new_b': 4})

    def test_compare_reports_exact_cell_and_exposure_changes(self):
        old = review.inspect('old', self.pairs('old', 5))
        new = review.inspect('new', self.pairs('new', 6))
        left, right = review.matched_controls(old, new)
        self.assertFalse(left['same_margins'])
        self.assertFalse(left['same_evidence'])
        self.assertEqual(left['assignment_change'], {'new_a': 1, 'new_b': 0})
        self.assertEqual(right['cell_change'], {'new_only': 1, 'old_only': 0, 'both': 0, 'neither': 0})
        self.assertEqual(left['discordant_change'], 1)

    def test_reconcile_passes_from_both_physical_sides(self):
        result = review.reconcile('trial', self.pairs('trial', 6))
        census = result['census']['left']
        self.assertEqual(census['a']['new']['passes'] + census['b']['new']['passes'], 6)
        self.assertEqual(result['heads']['left']['counts']['new_passes'], 6)
        self.assertEqual(result['availability']['right'], 'available')

    def test_invalid_estimate_preserves_error_class(self):
        record = {'qualified': True, 'cause': 'clear', 'method': METHOD, 'estimate': '0/0'}
        with self.assertRaises(trial.Bad):
            read_decision(record)
        decision = read_decision({**record, 'estimate': '1/16'})
        self.assertEqual(decision.value, Fraction(1, 16))
        self.assertEqual(decision.method, METHOD)

    def test_mount_certificate_binds_named_evidence(self):
        report = review.inspect('trial', self.pairs('trial', 6))
        mount = {'origin': 'trial', 'head': 'right', 'evidence': 'trial'}
        recorded = review.certification(mount, report)
        self.assertEqual(recorded['decision'], {key: report['heads']['right'][key] for key in recorded['decision']})
        self.assertEqual(recorded['source_digest'], report['source_digest'])
        with self.assertRaisesRegex(trial.Bad, 'different trial'):
            review.certification({**mount, 'evidence': 'other'}, report)
