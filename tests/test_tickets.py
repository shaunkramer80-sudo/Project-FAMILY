"""Ticket accounting, provenance, correction and local HTTP boundary checks."""
import copy
import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from family.core import Ledger, LedgerIntegrityError
from family.tickets import TicketStore, amount
from family.ticket_board import render
from family.webapp import create_local_server


def source():
    return {"as_of": "2026-10-20T06:18:00-04:00", "source": {"file": "synthetic-receipt.json"},
            "tickets": [{"id": "test-A", "title": "Synthetic two-leg", "stake": "25.00",
                         "potential_return": "84.97", "status": "Open", "legs": [
                             {"name": "Example One", "market": "20+ POINTS", "status": "Live"},
                             {"name": "Example Two", "market": "OVER 2.5 SHOTS", "status": "Open"}]}]}


class TicketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.file = self.root / 'source.json'
        self.store = TicketStore(self.root / 'store')
        self.file.write_text(json.dumps(source()))

    def tearDown(self):
        self.tmp.cleanup()

    def load(self):
        return self.store.import_file(self.file)

    def observe(self, status='WON', **kw):
        args = dict(observed_at='2026-10-20T20:00:00-04:00', source='synthetic settlement')
        args.update(kw)
        return self.store.observe('test-A', status, **args)

    def test_empty_read_has_no_write_side_effect(self):
        self.assertEqual(self.store.snapshot()['totals']['ticket_count'], 0)
        self.assertFalse(self.store.path.exists())

    def test_idempotent_import_and_distinct_source_preserved(self):
        self.assertTrue(self.load()['appended'])
        self.assertFalse(self.load()['appended'])
        data = source(); data['source']['file'] = 'second-observation.json'
        self.file.write_text(json.dumps(data)); self.load()
        self.assertEqual(len(self.store.events()), 2)
        self.assertEqual(self.store.snapshot()['totals']['ticket_count'], 1)

    def test_invalid_batch_atomic_and_contract_conflict(self):
        bad = source(); bad['tickets'].append(copy.deepcopy(bad['tickets'][0]))
        bad['tickets'][1]['id'] = 'bad'; bad['tickets'][1]['stake'] = 'NaN'
        self.file.write_text(json.dumps(bad))
        with self.assertRaises(ValueError): self.load()
        self.assertFalse(self.store.path.exists())
        self.file.write_text(json.dumps(source())); self.load()
        bad = source(); bad['tickets'][0]['legs'][0]['market'] = '30+ POINTS'
        self.file.write_text(json.dumps(bad))
        with self.assertRaises(ValueError): self.load()
        self.assertEqual(len(self.store.events()), 1)

    def test_money_validation(self):
        for v in [True, '-1', '0.001', 'NaN', 'Infinity', '1e100000', None]:
            with self.subTest(v=v), self.assertRaises(ValueError): amount(v)
        self.assertEqual(amount('0'), '0.00')
        self.assertEqual(amount('84.97'), '84.97')

    def test_unzoned_clock_rejected(self):
        data = source(); data['as_of'] = '2026-10-20T06:18:00'
        self.file.write_text(json.dumps(data))
        with self.assertRaises(ValueError): self.load()

    def test_leg_win_never_books_cash_or_settles_ticket(self):
        self.load(); self.observe(leg=1); self.observe(leg=2)
        state = self.store.snapshot()
        self.assertEqual(state['tickets'][0]['status'], 'OPEN')
        self.assertEqual(state['totals']['confirmed_cash_returned'], '0.00')
        self.assertEqual(state['totals']['original_all_win_gross'], '84.97')

    def test_cash_out_requires_actual_amount_not_offer(self):
        self.load()
        with self.assertRaises(ValueError): self.observe('CASHED_OUT')
        with self.assertRaises(ValueError): self.observe('OPEN', cash_returned='30.00')
        self.observe('CASHED_OUT', cash_returned='30.12')
        s = self.store.snapshot()
        self.assertEqual(s['totals']['confirmed_cash_returned'], '30.12')
        self.assertEqual(s['totals']['settled_net'], '5.12')
        self.assertFalse(self.observe('CASHED_OUT', cash_returned='30.12')['appended'])
        self.assertEqual(len(self.store.events()), 2)

    def test_corrections_preserve_original_and_require_reference_reason(self):
        self.load(); result = self.observe('LOST', cash_returned='0')
        with self.assertRaises(ValueError): self.observe('WON', cash_returned='84.97')
        with self.assertRaises(ValueError): self.observe('WON', cash_returned='84.97', correction_of=result['sequence'])
        self.observe('WON', cash_returned='84.97', correction_of=result['sequence'], reason='settlement corrected')
        self.assertEqual([u['status'] for u in self.store.snapshot()['tickets'][0]['updates']], ['LOST','WON'])
        self.assertEqual(self.store.snapshot()['totals']['settled_net'], '59.97')

    def test_older_clock_unknown_id_leg_and_nonzero_loss_rejected(self):
        self.load()
        with self.assertRaises(ValueError): self.observe(leg=1, observed_at='2026-10-19T06:18:00-04:00')
        with self.assertRaises(ValueError): self.observe(leg=3)
        with self.assertRaises(ValueError): self.observe('LOST', cash_returned='1')
        with self.assertRaises(ValueError): self.store.observe('missing','LIVE',observed_at=source()['as_of'],source='x')
        with self.assertRaises(ValueError): self.observe('CASHED_OUT', leg=1)

    def test_concurrent_duplicate_import_serializes(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.load(), range(4)))
        self.assertEqual(sum(r['appended'] for r in results), 1)
        self.assertEqual(len(self.store.events()), 1)

    def test_hash_chain_and_database_append_only(self):
        self.load()
        with sqlite3.connect(self.store.path) as db:
            with self.assertRaises(sqlite3.IntegrityError): db.execute('DELETE FROM events')
            db.execute('DROP TRIGGER no_update')
            db.execute("UPDATE events SET digest='tampered'")
        with self.assertRaises(LedgerIntegrityError): self.store.snapshot()

    def test_html_escapes_all_user_source_fields(self):
        data = source();data['tickets'][0]['title'] = '<img src=x onerror=alert(1)>'
        data['tickets'][0]['legs'][0]['name'] = '<script>alert(1)</script>'
        self.file.write_text(json.dumps(data));self.load()
        html = render(self.store.snapshot())
        self.assertNotIn('<img src=x', html)
        self.assertNotIn('<script>alert(1)', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('SAVED OBSERVATIONS',html)
        self.assertIn('data-filter="moonshot"',html)

    def test_http_read_only_host_boundary_and_corrupt_store(self):
        self.load()
        server = create_local_server(Ledger(self.root / 'ledger'), ticket_store=self.store.path.parent)
        thread = threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def request(method, path, headers=None):
            c=http.client.HTTPConnection('127.0.0.1',server.server_port)
            try:
                c.request(method,path,headers=headers or {})
                r=c.getresponse();return r.status,r.read(),dict(r.headers)
            finally:c.close()
        try:
            code,body,headers=request('GET','/api/tickets')
            self.assertEqual(code,200);self.assertEqual(json.loads(body)['totals']['ticket_count'],1)
            self.assertEqual(headers['Cache-Control'],'no-store')
            self.assertEqual(request('GET','/tickets')[0],200)
            self.assertEqual(request('POST','/api/tickets')[0],501)
            self.assertEqual(request('GET','/api/tickets',{'Host':'attacker.invalid'})[0],403)
            with sqlite3.connect(self.store.path) as db:
                db.execute('DROP TRIGGER no_update');db.execute("UPDATE events SET digest='tampered'")
            self.assertEqual(request('GET','/api/tickets')[0],503)
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__ == '__main__': unittest.main()
