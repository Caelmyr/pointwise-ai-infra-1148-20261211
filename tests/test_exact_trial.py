"""One-sided paired sign test: exact tail, pairing preservation and admission."""
from fractions import Fraction
import json
from math import comb
from pathlib import Path
import unittest

from proofpress import review as review
from proofpress.review.gate import ALPHA, METHOD, MIN_PAIRS, exact_tail
from proofpress import trial as trial


ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / 'examples'


def load_example(name):
    with (EXAMPLES / name).open(encoding='utf-8') as stream:
        return json.load(stream)


def enrolled(name):
    doc = load_example(f'paired-{name}.json')
    return trial.order_records(doc)


class TestExactTail(unittest.TestCase):
    def test_tail_counts_fair_redraws_without_enumerating_them(self):
        # 4 discordant pairs, all favoring the new paper: only one of 16
        # equally likely redraws reaches the observed net gain.
        self.assertEqual(exact_tail(4, 0), Fraction(1, 16))
        # 5 new-favored vs 1 old-favored: P(X >= 5) for X ~ Binomial(6, 1/2).
        self.assertEqual(exact_tail(5, 1), Fraction(7, 64))
        # All-tied head has one trivial draw and a tail of one.
        self.assertEqual(exact_tail(0, 0), Fraction(1, 1))

    def test_full_width_head_uses_binomial_coefficients_not_brute_force(self):
        # A 64-pair head must not enumerate 2**64 redraw outcomes; the exact
        # rational tail is still produced immediately.
        probability = exact_tail(64, 0)
        self.assertEqual(probability, Fraction(1, 1 << 64))
        self.assertEqual(exact_tail(60, 4),
                         Fraction(sum(comb(64, k) for k in range(60, 65)), 1 << 64))

    def test_admission_line_is_the_one_sixteenth_alpha(self):
        self.assertEqual(ALPHA, Fraction(1, 16))
        self.assertEqual(MIN_PAIRS, 6)
        self.assertTrue(exact_tail(4, 0) <= ALPHA)
        self.assertFalse(exact_tail(5, 1) <= ALPHA)


class TestPairedBatches(unittest.TestCase):
    def test_clear_batch_qualifies_both_heads_at_exactly_the_alpha_line(self):
        name, pairs = enrolled('clear')
        report = review.inspect(name, pairs)
        self.assertEqual(report['controls']['method'], METHOD)
        self.assertEqual(report['eligible'], ['left', 'right'])
        for head in trial.HEADS:
            row = report['heads'][head]
            self.assertTrue(row['qualified'])
            self.assertEqual(row['cause'], 'clear')
            self.assertEqual(row['method'], METHOD)
            self.assertEqual(Fraction(row['estimate']), Fraction(1, 16))
            exact = row['exact_test']
            self.assertEqual(exact['pairs'], 6)
            self.assertEqual(exact['discordant_pairs'], 4)
            self.assertEqual((exact['new_favored'], exact['old_favored']), (4, 0))
            self.assertEqual(exact['observed_net_gain'], 4)
            self.assertEqual((exact['favorable_draws'], exact['possible_draws']), (1, 16))
            self.assertTrue(exact['passes_alpha'])

    def test_control_batch_is_held_even_though_pooled_margins_match(self):
        _, clear_pairs = enrolled('clear')
        name, control_pairs = enrolled('control')
        clear = review.inspect('clear', clear_pairs)
        control = review.inspect(name, control_pairs)
        for head in trial.HEADS:
            # Same pooled pass counts on both batches, yet different decisions.
            for key in ('new_passes', 'old_passes', 'pairs'):
                self.assertEqual(clear['heads'][head]['counts'][key],
                                 control['heads'][head]['counts'][key])
            row = control['heads'][head]
            self.assertFalse(row['qualified'])
            self.assertEqual(row['cause'], 'tail-above-alpha')
            self.assertEqual(Fraction(row['estimate']), Fraction(7, 64))
            exact = row['exact_test']
            self.assertEqual((exact['new_favored'], exact['old_favored']), (5, 1))
            self.assertEqual((exact['favorable_draws'], exact['possible_draws']), (7, 64))
            self.assertFalse(exact['passes_alpha'])
        self.assertEqual(control['eligible'], [])

    def test_review_publishes_readable_pair_attribution(self):
        name, pairs = enrolled('clear')
        report = review.inspect(name, pairs)
        left = report['heads']['left']['attribution']
        self.assertEqual([row['pair'] for row in left], [f'left-{i}' for i in range(6)])
        by_pair = {row['pair']: row for row in left}
        first = by_pair['left-0']
        self.assertEqual(first['new_side'], 'b')
        self.assertEqual(first['new_strip'], 'left-0-b')
        self.assertEqual(first['old_strip'], 'left-0-a')
        self.assertEqual((first['new_pass'], first['old_pass']), (True, False))
        self.assertEqual(first['bucket'], 'new_only')
        self.assertEqual(first['signed_difference'], 1)
        tied = by_pair['left-4']
        self.assertEqual(tied['bucket'], 'both')
        self.assertEqual(tied['signed_difference'], 0)
        # The attribution rows reconcile exactly with the four-cell reduction.
        counts = {bucket: sum(row['bucket'] == bucket for row in left)
                  for bucket in ('new_only', 'old_only', 'both', 'neither')}
        reduced = review.reduction(pairs)['left']
        self.assertEqual(counts, reduced.doc())

    def test_witness_chain_matches_the_published_decision(self):
        name, pairs = enrolled('control')
        witness = review.witness(name, pairs, 'right')
        self.assertEqual(len(witness['evidence']), 6)
        self.assertEqual(witness['reported']['estimate'], '7/64')
        self.assertEqual(sum(row['signed_difference'] for row in witness['evidence']), 4)
        self.assertEqual(sum(1 for row in witness['evidence'] if row['signed_difference'] == -1), 1)

    def test_compare_distinguishes_same_margins_from_paired_evidence(self):
        _, clear_pairs = enrolled('clear')
        _, control_pairs = enrolled('control')
        changes = review.matched_controls(review.inspect('clear', clear_pairs),
                                          review.inspect('control', control_pairs))
        for change in changes:
            self.assertTrue(change['same_margins'])
            self.assertTrue(change['left_qualified'])
            self.assertFalse(change['right_qualified'])
            self.assertEqual(change['discordant_change'], 2)

    def test_under_sized_head_reports_not_enough_pairs_without_a_tail(self):
        _, pairs = enrolled('clear')
        short = tuple(pair for pair in pairs if pair.head == 'left')[:5]
        row = review.inspect('short', short)['heads']['left']
        self.assertFalse(row['qualified'])
        self.assertEqual(row['cause'], 'not-enough-pairs')
        self.assertIsNone(row['estimate'])


if __name__ == '__main__':
    unittest.main()
