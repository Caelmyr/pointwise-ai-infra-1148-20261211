from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from proofpress import carrier as carrier
from proofpress import ledger as ledger
from proofpress import plate as plate
from proofpress import receiver as receiver
from proofpress.scenarios import observations
from proofpress import trial as trial


class TestLedger(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.file = Path(directory) / 'room.sqlite3'
        self.room = ledger.Room(self.file)
        self.order = carrier.Order.prepare({'order': 'work', 'run': 'shift', 'layout': 'margin-left'})
        self.mount = plate.Mount.manual({'run': 'shift', 'head': 'left'})

    def create_order(self):
        with self.room.session(True) as db:
            records = ledger.Register(db)
            records.mount(self.mount)
            records.prepare(self.order)

    def make_report(self, attempt, word='50535431070a'):
        scan = receiver.Scan.submit({'order': 'work', 'attempt': attempt, 'word': word})
        return receiver.seal(self.order, scan, self.order.opening)

    def test_lookup_and_setup_rollback_together(self):
        with self.assertRaises(trial.Absent), self.room.session(True) as db:
            records = ledger.Register(db)
            records.mount(self.mount)
            records.prepare(carrier.Order.prepare({'order': 'bad-order', 'run': 'missing', 'layout': 'margin-left'}))
        with self.room.session() as db, self.assertRaises(trial.Absent):
            ledger.Register(db).mounting('shift')

    def test_duplicate_mount_cannot_recut_same_run(self):
        self.create_order()
        with self.room.session(True) as db:
            records = ledger.Register(db)
            self.assertEqual(records.mount(self.mount), self.mount)
            with self.assertRaisesRegex(trial.Busy, 'fixed head'):
                records.mount(plate.Mount.manual({'run': 'shift', 'head': 'right'}))
        with self.room.session() as db:
            records = ledger.Register(db)
            self.assertEqual(records.mounting('shift'), self.mount)
            self.assertEqual(records.orders('shift'), [self.order])

    def test_cold_face_and_receipt_keep_distinct_revisions(self):
        self.create_order()
        held = self.make_report('early', '505354310704')
        with self.room.session(True) as db:
            records = ledger.Register(db)
            records.record(held)
            records.append_face('work', carrier.transfer(self.order.opening, 0))
        with ledger.Room(self.file).session() as db:
            records = ledger.Register(db)
            self.assertEqual(records.face('work').revision, 1)
            self.assertEqual(records.inspection_row('work', 'early'), held)
            self.assertIsNone(records.terminal('work'))

    def test_database_defends_two_acceptances_for_one_order(self):
        self.create_order()
        with self.room.session(True) as db:
            ledger.Register(db).record(self.make_report('one'))
        with self.assertRaises(sqlite3.IntegrityError), self.room.session(True) as db:
            ledger.Register(db).record(self.make_report('two'))
        with self.room.session() as db:
            records = ledger.Register(db)
            self.assertEqual(records.terminal('work'), 'one')
            self.assertEqual(records.tally('shift'), [{'order': 'work', 'attempts': 1, 'accepted': True}])

    def test_trial_name_collision_keeps_original_source(self):
        fixture = observations('trial', 6)
        name, old = trial.order_records(fixture)
        fixture['pairs'][0]['new_side'] = 'a'
        _, change = trial.order_records(fixture)
        with self.room.session(True) as db:
            records = ledger.Register(db)
            stored = records.enroll(name, old)
            self.assertEqual(records.enroll(name, tuple(reversed(old))), stored)
            with self.assertRaisesRegex(trial.Busy, 'sealed with different'):
                records.enroll(name, change)
        with self.room.session() as db:
            self.assertEqual(ledger.Register(db).load_trial(name), old)

    def test_row_lookup_catches_tampered_acceptance_index(self):
        self.create_order()
        with self.room.session(True) as db:
            records = ledger.Register(db)
            records.record(self.make_report('one'))
            db.execute('UPDATE scan SET accepted = 0')
            with self.assertRaisesRegex(trial.Bad, 'status disagree'):
                records.inspection_row('work', 'one')

    def test_provenance_reads_work_and_archived_trial(self):
        name, pairs = trial.order_records(observations('trial', 6))
        automatic = plate.Mount('shift', 'left', 'trial', name)
        with self.room.session(True) as db:
            records = ledger.Register(db)
            records.enroll(name, pairs)
            records.mount(automatic)
            records.prepare(self.order)
            accepted = records.record(self.make_report('one'))
            actual = records.provenance('work')
        expected = (self.order, automatic, pairs, [self.order.opening.doc()], 'one', accepted)
        self.assertEqual(actual, expected)

    def test_reprepare_keeps_archived_face(self):
        self.create_order()
        with self.room.session(True) as db:
            records = ledger.Register(db)
            turned = records.append_face('work', carrier.transfer(self.order.opening, 0))
            self.assertEqual(records.prepare(self.order), self.order)
            self.assertEqual(records.face('work'), turned)
            self.assertEqual(records.faces('work'), [self.order.opening.doc(), turned.doc()])
