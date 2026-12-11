from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import Request, urlopen

from proofpress import desk as bench
from proofpress.scenarios import observations
from proofpress import trial as trial


class TestDesk(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(TemporaryDirectory())
        self.file = Path(path) / 'room.sqlite3'
        self.desk = bench.Desk(self.file)

    def ask(self, action, **data):
        return self.desk.request(action, data)

    def fixture(self):
        self.ask('mount', run='shift', head='left')
        return self.ask('prepare', order='label', run='shift', layout='margin-left')

    def test_actual_http_entry_and_route_discovery(self):
        server = self.enterContext(bench.listen(self.desk, '127.0.0.1', 0))
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01})
        thread.start()
        self.addCleanup(thread.join, 1)
        self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}'
        with urlopen(url + '/routes', timeout=2) as response:
            self.assertIn('approve', json.load(response)['actions'])
        with urlopen(url + '/healthz', timeout=2) as response:
            self.assertEqual(json.load(response)['status'], 'ready')
        request = Request(url + '/mount', b'{"run":"http-run","head":"right"}', {'Content-Type': 'application/json'})
        with urlopen(request, timeout=2) as response:
            self.assertEqual((response.status, json.load(response)['head']), (200, 'right'))
        self.assertEqual(self.ask('mount-card', run='http-run')['mount']['head'], 'right')

    def test_http_decoder_rejects_duplicate_fields_non_finite_and_limit(self):
        for payload in (b'{"x":1,"x":2}', b'{"x":NaN}', b'a' * (bench.MAX_DOC + 1), b'\xff'):
            with self.subTest(payload=payload[:60]), self.assertRaises(trial.Bad):
                bench.decode(payload)
        self.assertEqual(bench.decode(b'{"x":[1,true]}'), {'x': [1, True]})

    def test_commission_needs_trial_and_can_reopen_from_another_entry(self):
        with self.assertRaises(trial.Absent):
            self.ask('approve', run='shift', trial='trial')
        self.desk.request('intake', observations('trial', 6))
        result = self.ask('approve', run='shift', trial='trial')
        restarted = bench.Desk(self.file)
        dossier = restarted.request('mount-card', {'run': 'shift'})
        self.assertEqual(result['mount'], dossier['mount'])
        self.assertEqual(result['eligible'], ['left', 'right'])

    def test_terminal_order_cannot_turn_or_accept_a_new_attempt(self):
        self.fixture()
        result = self.ask('accept', order='label', attempt='first', word='50535431070a')
        with self.assertRaisesRegex(trial.Busy, 'no longer be turned'):
            self.ask('turn', order='label', revision=0)
        with self.assertRaisesRegex(trial.Busy, 'already has an accepted'):
            self.ask('accept', order='label', attempt='new', word='50535431070a')
        self.assertEqual(self.ask('accept', order='label', attempt='first', word='50535431070a'), result)

    def test_turn_is_persisted_before_striking_same_order(self):
        prepared = self.fixture()
        self.assertEqual(prepared['face']['position'], 'front')
        self.ask('turn', order='label', revision=0)
        response = bench.Desk(self.file).request('strike', {'order': 'label'})
        self.assertEqual(response['word'], '505354310728')
        self.assertEqual(response['face']['revision'], 1)
        self.assertEqual(self.ask('dispatch', order='label')['status'], 'pending')

    def test_parallel_duplicate_attempt_produces_one_dispatch(self):
        self.fixture()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.ask, 'accept', order='label', attempt='first', word='50535431070a') for _ in range(2)]
            one, two = [job.result(2) for job in jobs]
        self.assertEqual(one, two)
        self.assertEqual(self.ask('run-card', run='shift')['orders'][0]['attempts'], 1)
        self.assertEqual(self.ask('dispatch', order='label')['receipt_digest'], one['receipt_digest'])

    def test_dossier_attributes_physical_and_statistical_provenance(self):
        self.desk.request('intake', observations('trial', 6))
        self.ask('approve', run='shift', trial='trial')
        self.ask('prepare', order='label', run='shift', layout='margin-left')
        self.ask('accept', order='label', attempt='first', word='50535431070a')
        source = self.ask('audit', order='label')
        census = self.ask('census', trial='trial')
        self.assertEqual(source['source']['source_digest'], census['source_digest'])
        self.assertTrue(source['collection']['same_image'])
        self.assertTrue(source['tooling_check']['reproduced'])
        self.assertEqual(source['copy']['inspection']['physical_holes'], [1, 3])

    def test_lookup_and_http_error_mapping(self):
        for call, error, code in ((('docket', {'order': 'label'}), trial.Absent, 404),
                                  (('tooling', {'unknown': 1}), trial.Bad, 400),
                                  (('no-route', {}), trial.Absent, 404)):
            with self.subTest(call=call), self.assertRaises(error) as caught:
                self.desk.request(*call)
            self.assertEqual(bench.rejection(caught.exception)[0], code)

    def test_illegal_huge_integer_is_reported_as_bad_input(self):
        payload = b'{"x":' + b'1' * 5000 + b'}'
        with self.assertRaisesRegex(trial.Bad, 'invalid JSON'):
            bench.decode(payload)
        self.assertEqual(bench.decode(b'{"x":4500}'), {'x': 4500})
