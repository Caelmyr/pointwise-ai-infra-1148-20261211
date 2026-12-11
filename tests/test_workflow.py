"""End-to-end workshop flow: exact admission, one fixed head, turn-over handoff."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from proofpress import desk as bench
from proofpress import trial as trial


ROOT = Path(__file__).resolve().parent.parent


def example_pairs(name):
    with (ROOT / 'examples' / f'paired-{name}.json').open(encoding='utf-8') as stream:
        return json.load(stream)


class TestCommissioningWorkflow(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(TemporaryDirectory())
        self.file = Path(path) / 'room.sqlite3'
        self.desk = bench.Desk(self.file)

    def ask(self, action, **data):
        return self.desk.request(action, data)

    def enroll(self, name):
        return self.ask('intake', **example_pairs(name))

    def test_one_normal_handoff_still_runs_end_to_end(self):
        self.enroll('clear')
        approval = self.ask('approve', run='show', trial='clear')
        self.assertEqual(approval['status'], 'mounted')
        self.ask('prepare', order='plain-label', run='show', layout='margin-left')
        strike = self.ask('strike', order='plain-label')
        accepted = self.ask('accept', order='plain-label', attempt='first', word=strike['word'])
        self.assertEqual(accepted['status'], 'accepted')
        handoff = self.ask('dispatch', order='plain-label')
        self.assertEqual(handoff['status'], 'dispatched')
        self.assertEqual(handoff['word'], strike['word'])
        gallery = self.ask('collection', order='plain-label', word=handoff['word'])
        self.assertTrue(gallery['same_image'])

    def test_control_trial_cannot_auto_mount_but_manual_mount_remains_open(self):
        self.enroll('control')
        held = self.ask('approve', run='blocked', trial='control')
        self.assertEqual(held['status'], 'held')
        self.assertEqual(held['eligible'], [])
        self.assertEqual(held['deferred_layouts'], ['margin-left', 'margin-right'])
        self.assertIsNone(held['strategy']['chosen'])
        with self.assertRaises(trial.Absent):
            self.ask('mount-card', run='blocked')
        # Fixture repair keeps its separate manual mounting route.
        manual = self.ask('mount', run='repair', head='right')
        self.assertEqual(manual['origin'], 'manual')
        self.assertIsNone(manual['evidence'])
        self.assertEqual(self.ask('mount-card', run='repair')['mount']['head'], 'right')

    def test_clear_trial_mounts_under_the_explainable_strategy(self):
        self.enroll('clear')
        approval = self.ask('approve', run='show', trial='clear')
        self.assertEqual(approval['mount']['head'], 'left')
        strategy = approval['strategy']
        self.assertEqual(strategy['name'], 'smallest-exact-tail-then-left')
        self.assertEqual(strategy['chosen'], 'left')
        self.assertEqual([candidate['head'] for candidate in strategy['candidates']],
                         ['left', 'right'])
        self.assertTrue(all(candidate['selectable'] for candidate in strategy['candidates']))
        self.assertEqual(approval['deferred_layouts'], ['margin-right'])

    def test_two_layout_orders_pay_the_cost_of_one_fixed_head(self):
        self.enroll('clear')
        self.ask('approve', run='show', trial='clear')
        self.ask('prepare', order='left-label', run='show', layout='margin-left')
        self.ask('prepare', order='right-label', run='show', layout='margin-right')

        left_strike = self.ask('strike', order='left-label')
        left_accept = self.ask('accept', order='left-label', attempt='first', word=left_strike['word'])
        self.assertEqual(left_accept['cause'], 'clear')
        left_handoff = self.ask('dispatch', order='left-label')
        self.assertEqual(left_handoff['status'], 'dispatched')
        self.assertEqual(left_handoff['word'], '50535431070a')

        # The fixed left head cannot serve the right-layout order; the head is
        # never swapped and the order keeps its layout.
        right_strike = self.ask('strike', order='right-label')
        self.assertEqual(right_strike['head'], 'left')
        right_accept = self.ask('accept', order='right-label', attempt='first', word=right_strike['word'])
        self.assertEqual(right_accept['status'], 'held')
        self.assertEqual(right_accept['cause'], 'layout-mismatch')
        self.assertEqual(self.ask('dispatch', order='right-label')['status'], 'pending')

        board = self.ask('run-card', run='show')
        self.assertEqual(board['layouts']['margin-left']['released'], ['left-label'])
        self.assertEqual(board['layouts']['margin-right']['waiting'], ['right-label'])

    def test_mispositioned_word_is_held_then_corrected_under_a_new_attempt(self):
        self.enroll('clear')
        self.ask('approve', run='show', trial='clear')
        self.ask('prepare', order='left-check', run='show', layout='margin-left')
        bad = self.ask('accept', order='left-check', attempt='bad-pos', word='50535431070c')
        self.assertEqual(bad['status'], 'held')
        self.assertEqual(bad['cause'], 'layout-mismatch')
        self.assertEqual(self.ask('dispatch', order='left-check')['status'], 'pending')
        # Byte-identical resend reads back the original receipt.
        replay = self.ask('accept', order='left-check', attempt='bad-pos', word='50535431070c')
        self.assertEqual(replay['receipt_digest'], bad['receipt_digest'])
        good = self.ask('accept', order='left-check', attempt='good-scan', word='50535431070a')
        self.assertEqual(good['status'], 'accepted')
        handoff = self.ask('dispatch', order='left-check')
        self.assertEqual(handoff['attempt'], 'good-scan')
        self.assertEqual(handoff['word'], '50535431070a')
        old = self.ask('receipt', order='left-check', attempt='bad-pos')
        self.assertEqual(old['word'], '50535431070c')
        self.assertEqual(old['status'], 'held')


class TestTurnOverAcrossProcess(unittest.TestCase):
    def test_turned_physical_word_hands_off_from_a_separate_process(self):
        with TemporaryDirectory() as path:
            db = Path(path) / 'room.sqlite3'
            bench.Desk(db).request('intake', example_pairs('clear'))
            first = bench.Desk(db)
            first.request('approve', {'run': 'show', 'trial': 'clear'})
            first.request('prepare', {'order': 'left-turn', 'run': 'show', 'layout': 'margin-left'})
            failed = first.request('accept', {'order': 'left-turn', 'attempt': 'front-bad',
                                              'word': '50535431070c'})
            self.assertEqual(failed['cause'], 'layout-mismatch')
            self.assertIsNone(first.request('dispatch', {'order': 'left-turn'}).get('attempt'))
            first.request('turn', {'order': 'left-turn', 'revision': 0})

            env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
            def cli(action, doc):
                result = subprocess.run(
                    [sys.executable, '-m', 'proofpress', '--db', str(db), 'request', action, '-'],
                    input=json.dumps(doc), capture_output=True, text=True, env=env, check=True)
                return json.loads(result.stdout)

            strike = cli('strike', {'order': 'left-turn'})
            self.assertEqual(strike['face'], {'position': 'turned', 'revision': 1})
            self.assertEqual(strike['word'], '505354310728')
            accepted = cli('accept', {'order': 'left-turn', 'attempt': 'back-ok',
                                      'word': strike['word']})
            self.assertEqual(accepted['status'], 'accepted')
            self.assertEqual(accepted['physical_holes'], [3, 5])
            self.assertEqual(accepted['logical_holes'], [1, 3])
            handoff = cli('dispatch', {'order': 'left-turn'})
            self.assertEqual(handoff['status'], 'dispatched')
            self.assertEqual(handoff['word'], '505354310728')
            self.assertEqual(handoff['face'], {'position': 'turned', 'revision': 1})
            # Prior failed front readback is retained verbatim.
            prior = cli('receipt', {'order': 'left-turn', 'attempt': 'front-bad'})
            self.assertEqual(prior['word'], '50535431070c')
            self.assertEqual(prior['face'], {'position': 'front', 'revision': 0})
            docket = cli('docket', {'order': 'left-turn'})
            self.assertEqual([entry['attempts'] for entry in docket['face_history']],
                             [['front-bad'], ['back-ok']])


if __name__ == '__main__':
    unittest.main()
