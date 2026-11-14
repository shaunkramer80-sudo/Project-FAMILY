"""Synthetic regression cases for the frozen-run lifecycle and parlay math."""
import copy
import json
import sqlite3
import tempfile
import threading
import http.client
import unittest
from pathlib import Path

from family.core import Ledger, LedgerIntegrityError
from family.forecast_store import ForecastStore, parse_result, refresh_run, result_url
from family.parlay_search import compare_tickets
from family.decision_board import render_board
from family.webapp import create_local_server


def inputs(two=False):
    games=[]
    for day in range(1,31):
        for j,(home,away,h,a) in enumerate([('a','b',110,100),('b','c',106,100),('c','a',90,105)]):
            games.append(dict(id=f'{day}-{j}',date=f'2026-10-{day:02}T18:00:00Z',
                              home=home,away=away,home_points=h,away_points=a))
    events=[dict(id='900',date='2026-11-02T20:00:00Z',home='a',away='b',home_name='Team A',away_name='Team B')]
    if two:events.append(dict(id='901',date='2026-11-02T22:00:00Z',home='b',away='c'))
    return {'league':'NBA','games':games,'events':events}


def source(event='900',h=110,a=100,complete=True,state='post'):
    return json.dumps({'header':{'id':event,'competitions':[{
        'date':'2026-11-02T20:00:00Z',
        'status':{'type':{'completed':complete,'state':state}},
        'competitors':[{'homeAway':'home','team':{'id':'a'},'score':str(h)},
                       {'homeAway':'away','team':{'id':'b'},'score':str(a)}]}]}}).encode()


class ForecastLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.now='2026-11-01T12:00:00Z'
        self.store=ForecastStore(Path(self.temp.name),clock=lambda:self.now)
        self.store.freeze('run-one',inputs(),source_reference='synthetic-only')
    def tearDown(self):self.temp.cleanup()

    def test_freeze_is_idempotent_even_after_event(self):
        self.now='2026-11-03T12:00:00Z'
        self.assertFalse(self.store.freeze('run-one',inputs(),source_reference='synthetic-only')['appended'])
        self.assertEqual(len(self.store.events()),1)

    def test_changed_run_cannot_overwrite(self):
        x=inputs();x['games'][0]['home_points']=999
        with self.assertRaises(ValueError):self.store.freeze('run-one',x,source_reference='synthetic-only')
        self.assertEqual(len(self.store.events()),1)

    def test_new_past_forecast_rejected(self):
        self.now='2026-11-03T12:00:00Z'
        with self.assertRaises(ValueError):self.store.freeze('late',inputs(),source_reference='synthetic-only')

    def test_future_cutoff_and_history_rejected(self):
        with self.assertRaises(ValueError):
            self.store.freeze('future',inputs(),source_reference='synthetic',as_of='2026-11-02T00:00Z')
        x=inputs();x['games'][0]['date']='2026-11-02T00:00Z'
        with self.assertRaises(ValueError):self.store.freeze('future-history',x,source_reference='synthetic')

    def test_actual_result_is_scored_only_after_final(self):
        self.now='2026-11-02T23:00:00Z'
        self.store.observe('run-one','900',source(complete=False,state='in'))
        self.assertEqual(self.store.report('run-one')['graded_games'],0)
        self.store.observe('run-one','900',source())
        r=self.store.report('run-one')
        self.assertEqual(r['graded_games'],1)
        self.assertEqual(r['pending_games'],0)
        self.assertEqual(r['wins'],1)
        self.assertIsNotNone(r['brier'])

    def test_false_early_final_rejected(self):
        with self.assertRaises(ValueError):self.store.observe('run-one','900',source())

    def test_wrong_event_or_teams_rejected(self):
        self.now='2026-11-02T23:00:00Z'
        with self.assertRaises(ValueError):self.store.observe('run-one','900',source(event='901'))
        d=json.loads(source());d['header']['competitions'][0]['competitors'][0]['team']['id']='wrong'
        with self.assertRaises(ValueError):self.store.observe('run-one','900',json.dumps(d).encode())

    def test_final_corrections_keep_original(self):
        self.now='2026-11-02T23:00:00Z'
        first=self.store.observe('run-one','900',source())
        self.assertFalse(self.store.observe('run-one','900',source())['appended'])
        with self.assertRaises(ValueError):self.store.observe('run-one','900',source(h=90))
        self.store.observe('run-one','900',source(h=90),correction_of=first['sequence'],reason='Synthetic source correction')
        self.assertEqual(self.store.report('run-one')['wins'],0)
        self.assertEqual(len(self.store.get_run('run-one')['observations']['900']),2)

    def test_source_tamper_is_detected(self):
        self.now='2026-11-02T23:00:00Z';self.store.observe('run-one','900',source())
        next((Path(self.temp.name)/'sources').glob('*.json')).write_text('{}')
        with self.assertRaises(LedgerIntegrityError):self.store.report('run-one')

    def test_database_tamper_is_detected(self):
        with sqlite3.connect(self.store.path) as db:
            db.execute('DROP TRIGGER forecast_no_update')
            db.execute("UPDATE forecast_events SET digest='bad'")
        with self.assertRaises(LedgerIntegrityError):self.store.events()

    def test_collection_error_does_not_invent_a_result(self):
        r=refresh_run(self.store,'run-one',fetch=lambda url:source(event='wrong'))
        self.assertEqual(len(r['errors']),1)
        self.assertEqual(r['report']['graded_games'],0)

    def test_url_is_bounded_to_supported_provider(self):
        with self.assertRaises(ValueError):result_url('NBA','../../secret')
        self.assertIn('/basketball/nba/summary?event=900',result_url('NBA','900'))

    def selections(self):
        return [dict(event_id='900',side='home',american_odds=-150,quoted_at=self.now,
                     reason='Synthetic advantage <script>',risk='Synthetic risk',quote_source='synthetic book')]

    def test_only_selected_events_appear_on_board(self):
        self.store.freeze('two',inputs(two=True),source_reference='synthetic')
        self.store.freeze_board('board','two',self.selections(),source_reference='analyst example')
        b=self.store.board('board')
        self.assertEqual(len(b['rows']),1)
        self.assertEqual(b['rows'][0]['team_name'],'Team A')
        html=render_board(b)
        self.assertNotIn('<script>',html)
        self.assertIn('&lt;script&gt;',html)
        self.assertNotIn('901',html)
        self.assertNotIn('HOLD',html)
        self.assertNotIn('SKIP',html)

    def test_board_cannot_be_rewritten_or_added_after_start(self):
        self.store.freeze_board('board','run-one',self.selections(),source_reference='example')
        changed=self.selections();changed[0]['side']='away'
        with self.assertRaises(ValueError):self.store.freeze_board('board','run-one',changed,source_reference='example')
        self.now='2026-11-02T22:00:00Z'
        with self.assertRaises(ValueError):self.store.freeze_board('late','run-one',self.selections(),source_reference='example')

    def test_board_results_grade_selected_side(self):
        sel=self.selections();sel[0]['side']='away'
        self.store.freeze_board('contrarian','run-one',sel,source_reference='analyst')
        self.now='2026-11-02T23:00:00Z';self.store.observe('run-one','900',source())
        self.assertEqual(self.store.report('run-one')['wins'],1)
        self.assertEqual(self.store.board('contrarian')['wins'],0)

    def test_unknown_side_and_duplicate_event_rejected(self):
        sel=self.selections()
        with self.assertRaises(ValueError):self.store.freeze_board('dup','run-one',sel*2,source_reference='x')
        sel[0]['side']='other'
        with self.assertRaises(ValueError):self.store.freeze_board('bad','run-one',sel,source_reference='x')

    def test_new_http_routes_remain_loopback_read_only(self):
        server=create_local_server(Ledger(Path(self.temp.name)/'ledger'),forecast_store=self.temp.name)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port)
            conn.request('GET','/api/forecasts');response=conn.getresponse()
            self.assertEqual(response.status,200)
            self.assertEqual(len(json.loads(response.read())),1);conn.close()
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port)
            conn.request('GET','/forecasts',headers={'Host':'evil.invalid'})
            response=conn.getresponse();self.assertEqual(response.status,403);response.read();conn.close()
        finally:
            server.shutdown();server.server_close();thread.join()

    def test_parlay_freeze_is_immutable_and_pending_stays_pending(self):
        self.store.freeze('two',inputs(two=True),source_reference='synthetic')
        q=[dict(event_id=str(e),side='home',book='Test',american_odds=-200,
                quoted_at='2026-11-01T11:50Z',source='synthetic') for e in [900,901]]
        self.store.freeze_parlays('double','two',q,independence_scenario=True)
        self.assertFalse(self.store.freeze_parlays('double','two',q,independence_scenario=True)['appended'])
        changed=copy.deepcopy(q);changed[0]['american_odds']=-300
        with self.assertRaises(ValueError):self.store.freeze_parlays('double','two',changed,independence_scenario=True)
        p=self.store.parlay_report('double')
        self.assertFalse(p['actual_wagers'])
        self.assertEqual(p['graded_candidates'][0]['paper_outcome'],'PENDING')

    def test_parlay_one_loss_is_visible_before_other_leg_finishes(self):
        self.store.freeze('two',inputs(two=True),source_reference='synthetic')
        q=[dict(event_id=str(e),side='home',book='Test',american_odds=-200,
                quoted_at='2026-11-01T11:50Z',source='synthetic') for e in [900,901]]
        self.store.freeze_parlays('double','two',q,independence_scenario=True)
        self.now='2026-11-02T23:00:00Z'
        self.store.observe('two','900',source(h=90,a=100))
        p=self.store.parlay_report('double')
        self.assertEqual(p['graded_candidates'][0]['paper_outcome'],'LOST')

    def test_board_missing_risk_is_not_silently_accepted(self):
        s=self.selections();del s[0]['risk']
        with self.assertRaises(ValueError):self.store.freeze_board('bad','run-one',s,source_reference='synthetic')

    def test_board_cannot_be_backdated_before_its_forecast(self):
        self.now='2026-11-01T11:00:00Z'
        with self.assertRaises(ValueError):
            self.store.freeze_board('backdated','run-one',self.selections(),source_reference='synthetic')

    def test_board_honors_existing_price_cap(self):
        s=self.selections();s[0]['american_odds']=-701
        with self.assertRaises(ValueError):
            self.store.freeze_board('over-cap','run-one',s,source_reference='synthetic')


def report():
    return {'run_id':'frozen','frozen_at':'2026-11-01T12:00:00Z','forecasts':[
        {'event_id':str(i),'starts_at':'2026-11-02T20:00:00Z','home':f'h{i}','away':f'a{i}',
         'winner':f'h{i}','home_win_probability':.8,'away_win_probability':.2,'unseen_teams':[]} for i in range(3)]}


def offers():
    return [dict(event_id=str(i),side='home',book='Test',american_odds=-200,
                 quoted_at='2026-11-02T11:50:00Z',source='SYNTHETIC') for i in range(3)]


class ParlayTargetTests(unittest.TestCase):
    def calc(self,r=None,q=None,**kw):
        return compare_tickets(r or report(),q if q is not None else offers(),
                               decision_at='2026-11-02T12:00:00Z',**kw)
    def test_double_is_total_return_not_double_profit(self):
        r=self.calc(independence_scenario=True)
        c=r['candidates'][0]
        self.assertEqual(c['leg_count'],2)
        self.assertEqual(c['indicative_total_return_per_unit'],2.25)
        self.assertEqual(c['indicative_net_if_win'],1.25)
        self.assertAlmostEqual(c['scenario_joint_probability'],.64)
        self.assertAlmostEqual(c['scenario_ev_per_unit'],.44)
        self.assertFalse(c['actual_combined_price_verified'])

    def test_no_implicit_probability_product(self):
        c=self.calc()['candidates'][0]
        self.assertIsNone(c['scenario_joint_probability'])
        self.assertIsNone(c['scenario_ev_per_unit'])
        self.assertAlmostEqual(c['joint_bounds']['lower'],.6)
        self.assertEqual(c['joint_bounds']['upper'],.8)

    def test_no_ticket_is_forced_to_reach_target(self):
        q=offers()
        for x in q:x['american_odds']=-500
        self.assertEqual(self.calc(q=q)['candidate_count'],0)

    def test_underdog_is_allowed_when_model_picks_it(self):
        r=report();r['forecasts'][0].update(winner='a0',home_win_probability=.3,away_win_probability=.7)
        q=offers()[:1];q[0].update(side='away',american_odds=250)
        c=self.calc(r=r,q=q,independence_scenario=True)['candidates'][0]
        self.assertEqual(c['leg_count'],1)
        self.assertEqual(c['indicative_total_return_per_unit'],3.5)

    def test_opposite_sides_cannot_form_a_ticket(self):
        q=offers();q.append(q[0]|{'side':'away'})
        r=self.calc(q=q)
        self.assertTrue(all(len({x['event_id'] for x in c['legs']})==c['leg_count'] for c in r['candidates']))

    def test_cross_book_combination_rejected(self):
        q=offers()[:2];q[1]['book']='Other'
        self.assertEqual(self.calc(q=q)['candidate_count'],0)

    def test_duplicate_quotes_and_future_quotes_rejected(self):
        q=offers()
        with self.assertRaises(ValueError):self.calc(q=q+[q[0]])
        q[0]['quoted_at']='2026-11-02T12:01:00Z'
        with self.assertRaises(ValueError):self.calc(q=q)

    def test_stale_quotes_are_excluded(self):
        q=offers()
        for x in q:x['quoted_at']='2026-11-01T12:00:00Z'
        r=self.calc(q=q)
        self.assertEqual(r['candidate_count'],0)
        self.assertEqual(len(r['excluded_offers']),3)

    def test_user_price_cap_is_not_removed_to_fill_a_ticket(self):
        q=offers()
        for x in q:x['american_odds']=-701
        r=self.calc(q=q)
        self.assertEqual(r['candidate_count'],0)
        self.assertEqual(r['excluded_offers'][0]['reason'],'EXCEEDS_USER_MINUS_700_CAP')

    def test_negative_ev_does_not_become_an_edge(self):
        r=report()
        for f in r['forecasts']:f['home_win_probability']=.55;f['away_win_probability']=.45
        c=self.calc(r=r,independence_scenario=True)['candidates'][0]
        self.assertFalse(c['scenario_positive_ev'])
        self.assertLess(c['scenario_ev_per_unit'],0)
