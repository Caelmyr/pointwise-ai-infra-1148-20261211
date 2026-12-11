"""Business records and atomic mutations within a room transaction."""
import json

from proofpress import carrier as carrier
from proofpress import plate as plate
from proofpress import trial as trial


class Register:
    def __init__(self, db):
        self.db = db

    def _doc(self, sql, args):
        row = self.db.execute(sql, args).fetchone()
        return json.loads(row[0]) if row else None

    def _require(self, sql, name, label):
        doc = self._doc(sql, (name,))
        if doc is None:
            raise trial.Absent(f'{label} {name} is unknown')
        return doc

    def enroll(self, name, pairs):
        doc = trial.archive(name, pairs)
        key = (name,)
        previous = self._doc('SELECT document FROM trial WHERE name = ?', key)
        if previous is None:
            self.db.execute('INSERT INTO trial VALUES (?, ?)', (*key, trial.encoded(doc)))
        elif previous != doc:
            raise trial.Busy('trial already sealed with different paired receipts')
        return doc

    def load_trial(self, name):
        doc = self._require('SELECT document FROM trial WHERE name = ?', name, 'trial')
        _, pairs = trial.order_records({'trial': name, 'pairs': doc['pairs']})
        if trial.archive(name, pairs) != doc:
            raise trial.Bad('stored trial evidence does not match archived strips')
        return pairs

    def mount(self, mount):
        doc = mount.doc()
        previous = self._doc('SELECT document FROM mounting WHERE run = ?', (mount.run,))
        if previous is None:
            self.db.execute('INSERT INTO mounting VALUES (?, ?, ?)', (mount.run, mount.evidence, trial.encoded(doc)))
        elif previous != doc:
            raise trial.Busy('the run already has a fixed head')
        return mount

    def mounting(self, run):
        return plate.validate_mount(self._require('SELECT document FROM mounting WHERE run = ?', run, 'mount'))

    def prepare(self, order):
        self.mounting(order.run)
        doc = order.doc()
        previous = self._doc('SELECT document FROM work WHERE name = ?', (order.name,))
        if previous is None:
            self.db.execute('INSERT INTO work VALUES (?, ?, ?)', (order.name, order.run, trial.encoded(doc)))
            self.append_face(order.name, order.opening)
        elif previous != doc:
            raise trial.Busy('order already prepared with other specifications')
        return order

    def order(self, name):
        return carrier.Order.load(self._require('SELECT document FROM work WHERE name = ?', name, 'order'))

    def append_face(self, name, face):
        self.db.execute('INSERT INTO face VALUES (?, ?, ?)', (name, face.revision, trial.encoded(face.doc())))
        return face

    def face(self, name):
        doc = self._require('SELECT document FROM face WHERE work = ? ORDER BY revision DESC LIMIT 1', name, 'face of')
        return carrier.Face.read(doc)

    def attempts(self, name):
        rows = self.db.execute('SELECT document FROM scan WHERE work = ? ORDER BY ordinal', (name,))
        return [json.loads(doc) for doc, in rows]

    def terminal(self, name):
        row = self.db.execute('SELECT attempt FROM scan WHERE work = ? AND accepted = 1', (name,)).fetchone()
        return row[0] if row else None

    def receipt(self, name, attempt):
        return self._doc('SELECT document FROM scan WHERE work = ? AND attempt = ?', (name, attempt))

    def record(self, doc):
        self.db.execute('INSERT INTO scan(work, attempt, revision, accepted, document) VALUES (?, ?, ?, ?, ?)',
                        (doc['order'], doc['attempt'], doc['face']['revision'], doc['status'] == 'accepted', trial.encoded(doc)))
        return doc

    def faces(self, name):
        rows = self.db.execute('SELECT document FROM face WHERE work = ? ORDER BY revision', (name,))
        return [json.loads(doc) for doc, in rows]

    def orders(self, run):
        self.mounting(run)
        rows = self.db.execute('SELECT document FROM work WHERE run = ? ORDER BY name', (run,))
        return [carrier.Order.load(json.loads(doc)) for doc, in rows]

    def tally(self, run):
        self.mounting(run)
        query = '''SELECT w.name, COUNT(s.ordinal), COALESCE(MAX(s.accepted), 0)
                   FROM work w LEFT JOIN scan s ON w.name = s.work
                   WHERE w.run = ? GROUP BY w.name ORDER BY w.name'''
        return [{'order': name, 'attempts': count, 'accepted': bool(accepted)}
                for name, count, accepted in self.db.execute(query, (run,))]

    def inspection_row(self, name, attempt):
        query = '''SELECT scan.revision, face.document, scan.accepted, scan.document
                   FROM scan JOIN face ON scan.work = face.work AND scan.revision = face.revision
                   WHERE scan.work = ? AND scan.attempt = ?'''
        row = self.db.execute(query, (name, attempt)).fetchone()
        if row is None:
            raise trial.Absent('unknown inspection attempt for this order')
        revision, face, accepted, body = row
        document = json.loads(body)
        face_doc = json.loads(face)
        if document['order'] != name or document['attempt'] != attempt:
            raise trial.Bad('inspection storage key differs from its document')
        if face_doc != document['face'] or revision != face_doc['revision']:
            raise trial.Bad('inspection storage and face history disagree')
        if bool(accepted) != (document['status'] == 'accepted'):
            raise trial.Bad('inspection storage and acceptance status disagree')
        return document

    def provenance(self, name):
        order = self.order(name)
        mount = self.mounting(order.run)
        pairs = self.load_trial(mount.evidence) if mount.evidence is not None else None
        face_chain = self.faces(name)
        terminal = self.terminal(name)
        accepted = self.inspection_row(name, terminal) if terminal else None
        return order, mount, pairs, face_chain, terminal, accepted
