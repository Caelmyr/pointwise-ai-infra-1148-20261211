"""Production operations shared by the command line and HTTP bench."""
from proofpress import carrier as carrier
from proofpress import ledger as ledger
from proofpress import plate as plate
from proofpress import receiver as receiver
from proofpress import review as review
from proofpress import trial as trial


WRITE = frozenset({'intake', 'approve', 'mount', 'prepare', 'turn', 'accept'})


class Desk:
    def __init__(self, database):
        self.room = ledger.Room(database)
        self.actions = {name: getattr(self, name.replace('-', '_')) for name in (
            'intake', 'review', 'compare', 'strip', 'approve', 'mount', 'prepare',
            'turn', 'docket', 'strike', 'accept', 'receipt', 'tooling', 'witness', 'specimens',
            'press-check', 'mount-card', 'run-card', 'dispatch', 'collection', 'audit', 'census')}

    def request(self, action, data):
        route = self.actions.get(action)
        if route is None:
            raise trial.Absent('unknown bench action')
        with self.room.session(write=action in WRITE) as db:
            return route(ledger.Register(db), data)

    def intake(self, records, doc):
        name, pairs = trial.order_records(doc)
        archive = records.enroll(name, pairs)
        return {'trial': name, 'pairs': len(pairs), 'source_digest': archive['source_digest']}

    def review(self, records, doc):
        name = name_for(doc, 'trial')
        return review.inspect(name, records.load_trial(name))

    def compare(self, records, doc):
        trial.shape(doc, {'trial', 'control'}, 'trial comparison')
        left = self.review(records, {'trial': doc['trial']})
        right = self.review(records, {'trial': doc['control']})
        return {'trial': left['trial'], 'control': right['trial'], 'changes': review.matched_controls(left, right)}

    def strip(self, records, doc):
        trial.shape(doc, {'trial', 'strip'}, 'strip lookup')
        name = trial.tag(doc['trial'], 'trial')
        return trial.subject(name, records.load_trial(name), trial.tag(doc['strip'], 'strip'))

    def approve(self, records, doc):
        trial.shape(doc, {'run', 'trial'}, 'commissioning request')
        run = trial.tag(doc['run'], 'run')
        evidence = self.review(records, {'trial': doc['trial']})
        mount = plate.Mount.approve(run, evidence)
        if mount is not None:
            records.mount(mount)
        return plate.clearance(run, evidence, mount)

    def mount(self, records, doc):
        return records.mount(plate.Mount.manual(doc)).doc()

    def prepare(self, records, doc):
        order = records.prepare(carrier.Order.prepare(doc))
        return self.docket(records, {'order': order.name})

    def turn(self, records, doc):
        name, revision = carrier.turn_request(doc)
        records.order(name)
        if records.terminal(name) is not None:
            raise trial.Busy('the accepted blank can no longer be turned')
        current = records.face(name)
        changed = records.append_face(name, carrier.transfer(current, revision))
        return {'order': name, 'face': changed.doc()}

    def docket(self, records, doc):
        name = name_for(doc, 'order')
        order = records.order(name)
        attempts = receiver.history(order, records.attempts(name))
        return carrier.card_with_index(order, records.faces(name), records.terminal(name), attempts)

    def strike(self, records, doc):
        name = name_for(doc, 'order')
        order = records.order(name)
        face = records.face(name)
        mount = records.mounting(order.run)
        return {'order': name, 'run': mount.run, 'head': mount.head, 'face': face.doc(), **mount.strike(face.turned).view()}

    def accept(self, records, doc):
        scan = receiver.Scan.submit(doc)
        order = records.order(scan.order)
        receipt = records.receipt(scan.order, scan.attempt)
        if receipt is not None:
            return receiver.replay(receipt, scan)
        if records.terminal(scan.order) is not None:
            raise trial.Busy('order already has an accepted face and image')
        return records.record(receiver.seal(order, scan, records.face(scan.order)))

    def receipt(self, records, doc):
        name, attempt = receiver.receipt_request(doc)
        return receiver.open_receipt(records.inspection_row(name, attempt))

    def tooling(self, records, doc):
        trial.shape(doc, set(), 'tooling catalogue')
        return {'heads': plate.tooling()}


    def witness(self, records, doc):
        trial.shape(doc, {'trial', 'head'}, 'head evidence request')
        name = trial.tag(doc['trial'], 'trial')
        return review.witness(name, records.load_trial(name), doc['head'])

    def specimens(self, records, doc):
        name, keys = trial.specimen_request(doc)
        return trial.specimen(name, records.load_trial(name), keys)

    def press_check(self, records, doc):
        return plate.describe_word(doc)

    def mount_card(self, records, doc):
        return plate.strikes(records.mounting(name_for(doc, 'run')))

    def run_card(self, records, doc):
        run = name_for(doc, 'run')
        mount = records.mounting(run)
        orders = records.tally(run)
        return {'run': run, 'mount': mount.doc(), 'orders': orders,
                'accepted': sum(row['accepted'] for row in orders),
                'layouts': carrier.run_board(run, records.orders(run), orders)}

    def dispatch(self, records, doc):
        name = name_for(doc, 'order')
        order = records.order(name)
        attempt = records.terminal(name)
        stored = records.receipt(name, attempt) if attempt else None
        return receiver.dispatch(order, attempt, stored)

    def collection(self, records, doc):
        name, word = receiver.collection_request(doc)
        handoff = self.dispatch(records, {'order': name})
        return receiver.inspect_dispatch(records.order(name), handoff, word)


    def census(self, records, doc):
        name = name_for(doc, 'trial')
        return review.reconcile(name, records.load_trial(name))

    def audit(self, records, doc):
        order, mount, pairs, faces, accepted, receipt = records.provenance(name_for(doc, 'order'))
        report = review.inspect(mount.evidence, pairs) if pairs is not None else None
        clearance = review.certification(mount.doc(), report)
        copy = receiver.issue_copy(order, faces, accepted, receipt)
        if receipt is not None:
            checked = receiver.prove_copy(order, copy, plate.out_bytes(receipt))
            physical = plate.press_evidence(mount, checked['face'], plate.valid_image_fields(receipt))
        else:
            checked = physical = None
        return {'source': clearance, 'copy': copy, 'collection': checked, 'tooling_check': physical}


def name_for(doc, key):
    trial.shape(doc, {key}, key)
    return trial.tag(doc[key], key)
