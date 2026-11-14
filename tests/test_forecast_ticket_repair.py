"""Synthetic software tests: these are not evidence of betting accuracy."""
import copy
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from family.game_model import fit, forecast, normalize, probability, replay, solve
from family.ticket_audit import audit_tickets
from family.__main__ import read_json, game_scope


def games():
    rows=[]
    for day in range(1,23):
        for match,(home,away,score) in enumerate([("a","b",110),("b","c",100),("c","a",90)]):
            rows.append(dict(id=f"{day}-{match}",date=f"2026-10-{day:02}T19:00:00Z",
                             home=home,away=away,home_points=score,away_points=100 if score!=100 else 94))
    return rows


def ticket(ident,states,**kw):
    return dict(id=ident,stake="100.00",potential_return="9999.00",status="OPEN",
                cash_returned=None,legs=[dict(name=f"player-{i}",market="10+ PTS",status=s,
                                             game=f"game-{i}") for i,s in enumerate(states)],**kw)


class GameModelTests(unittest.TestCase):
    def test_same_day_forecasts_reuse_replay_without_changing_outputs(self):
        from family import game_model
        events = [dict(id='first', date='2026-10-25T00:00Z', home='a', away='b'),
                  dict(id='second', date='2026-10-25T02:00Z', home='c', away='a')]
        expected = [forecast(games(), [event], as_of='2026-10-24T12:00Z')['forecasts'][0]
                    for event in events]
        with patch.object(game_model, 'replay', wraps=game_model.replay) as replay_spy:
            actual = forecast(games(), events, as_of='2026-10-24T12:00Z')
        self.assertEqual(actual['forecasts'], expected)
        self.assertEqual(replay_spy.call_count, 1)

    def test_different_target_days_keep_separate_histories(self):
        from family import game_model
        events = [dict(id='first', date='2026-10-22T20:00Z', home='a', away='b'),
                  dict(id='second', date='2026-10-23T20:00Z', home='c', away='a')]
        history = games() + [dict(id='early-game', date='2026-10-22T10:00Z',
                                  home='a', away='c', home_points=100, away_points=90)]
        with patch.object(game_model, 'replay', wraps=game_model.replay) as replay_spy:
            actual = forecast(history, events, as_of='2026-10-22T12:00Z')
        self.assertEqual(replay_spy.call_count, 2)
        self.assertEqual(actual['forecasts'][0]['training_max_day'], '2026-10-21')
        self.assertEqual(actual['forecasts'][1]['training_max_day'], '2026-10-22')

    def test_cli_requires_one_declared_league(self):
        with self.assertRaises(ValueError):game_scope({'games':[]})
        with self.assertRaises(ValueError):game_scope({'league':'NBA','games':[{'league':'CFB'}]})
        self.assertEqual(game_scope({'league':'NBA','games':[]}), 'NBA')

    def test_solver(self):
        self.assertEqual(solve([[2.,0.],[0.,4.]],[6.,20.]),[3.,5.])

    def test_better_team_can_be_away(self):
        m=fit(normalize(games()))
        self.assertGreater(m["ratings"]["a"],m["ratings"]["c"])
        r=forecast(games(),[dict(id="future",date="2026-10-25T00:00Z",home="c",away="a")],
                   as_of="2026-10-24T12:00Z")
        self.assertEqual(r["forecasts"][0]["winner"],"a")
        self.assertFalse(r["forecasts"][0]["bet_recommended"])

    def test_same_day_actuals_cannot_change_same_day_forecasts(self):
        original=games()
        changed=copy.deepcopy(original)
        for r in changed:
            if r["id"].startswith("22-"):r["home_points"]+=90
        a,b=replay(original),replay(changed)
        for ra,rb in zip(a["forecasts"],b["forecasts"]):
            self.assertEqual(ra["predicted_home_margin"],rb["predicted_home_margin"])
            self.assertEqual(ra["home_win_probability"],rb["home_win_probability"])

    def test_later_results_do_not_change_earlier_forecasts(self):
        a=replay(games())
        later=dict(id="extra",date="2026-10-26T00:00Z",home="a",away="b",home_points=400,away_points=1)
        b=replay(games()+[later])
        self.assertEqual(a["forecasts"],b["forecasts"][:-1])

    def test_training_day_is_strictly_earlier(self):
        for r in replay(games())["forecasts"]:
            self.assertLess(r["training_max_day"],r["day"])

    def test_probability_needs_actual_prior_residuals(self):
        self.assertIsNone(probability(1000,[1]*19))
        self.assertLess(probability(1000,[1]*20),1)
        self.assertGreater(probability(-1000,[1]*20),0)

    def test_invalid_inputs(self):
        for edit in [{"home_points":True},{"date":"2026-10-01"},{"neutral":"false"},
                     {"away":"a"},{"away_points":110}]:
            row=games()[0]|edit
            with self.assertRaises(ValueError):normalize([row])
        with self.assertRaises(ValueError):normalize([games()[0],games()[0]])

    def test_target_result_rejected(self):
        with self.assertRaises(ValueError):
            forecast(games(),[games()[0]],as_of="2026-10-24T12:00Z")

    def test_started_target_rejected(self):
        with self.assertRaises(ValueError):
            forecast(games(),[dict(id="new",date="2026-10-23T00:00Z",home="a",away="b")],
                     as_of="2026-10-24T12:00Z")

    def test_quotes_do_not_change_forecast(self):
        e=dict(id="new",date="2026-10-25T00:00Z",home="a",away="b")
        a=forecast(games(),[e],as_of="2026-10-24T12:00Z")
        b=forecast(games(),[e|{"home_moneyline":900}],as_of="2026-10-24T12:00Z")
        self.assertEqual(a["forecasts"],b["forecasts"])

    def test_insufficient_history(self):
        with self.assertRaises(ValueError):
            forecast(games()[:2],[dict(id="new",date="2026-10-25T00:00Z",home="a",away="b")],
                     as_of="2026-10-24T12:00Z")

    def test_unknown_opponent_is_visible(self):
        r=forecast(games(),[dict(id="new",date="2026-10-25T00:00Z",home="unknown",away="b")],
                   as_of="2026-10-24T12:00Z")
        self.assertEqual(r["forecasts"][0]["unseen_teams"],["unknown"])

    def test_prices_and_probability_numbers_are_json_finite(self):
        json.dumps(replay(games()),allow_nan=False)


class TicketAuditTests(unittest.TestCase):
    def test_recorded_book_settlement_controls_when_legs_missing(self):
        a=ticket('one',['UNKNOWN']);a.update(status='WON',cash_returned='160.00')
        r=audit_tickets({'tickets':[a]})
        self.assertEqual(r['ticket_win_rate'],1)
        self.assertEqual(r['records'][0]['sport_result'],'PENDING')
        self.assertEqual(r['records'][0]['result_basis'],'RECORDED_BOOK_STATUS')

    def test_cashout_is_not_a_binary_win(self):
        a=ticket('one',['WON']);a.update(status='CASHED_OUT',cash_returned='80.00')
        r=audit_tickets({'tickets':[a]})
        self.assertIsNone(r['ticket_win_rate'])
        self.assertEqual(r['confirmed_net_profit'],'-20.00')

    def test_book_leg_conflict_stays_visible(self):
        a=ticket('one',['LOST']);a.update(status='VOID',cash_returned='100.00')
        r=audit_tickets({'tickets':[a]})
        self.assertTrue(r['records'][0]['book_leg_disagreement'])
        self.assertIsNone(r['ticket_win_rate'])

    def test_leg_success_not_ticket_success(self):
        r=audit_tickets({"tickets":[ticket("one",["WON"]*3),ticket("two",["WON","WON","LOST"])]})
        self.assertEqual(r["ticket_win_rate"],.5)
        self.assertEqual(r["leg_occurrence_win_rate"],5/6)

    def test_known_loss_closes_sport_not_cash(self):
        r=audit_tickets({"tickets":[ticket("one",["LOST","LIVE"])]})
        self.assertEqual(r["sport_results"]["LOST"],1)
        self.assertTrue(r["records"][0]["needs_cash_settlement"])
        self.assertIsNone(r["confirmed_roi"])
        self.assertEqual(r["confirmed_cash_returned"],"0.00")

    def test_pending_wins_not_final(self):
        r=audit_tickets({"tickets":[ticket("one",["WON","LIVE"])]})
        self.assertEqual(r["sport_results"]["PENDING"],1)
        self.assertIsNone(r["ticket_win_rate"])

    def test_shared_game_and_label_exposure(self):
        r=audit_tickets({"tickets":[ticket("one",["OPEN"]),ticket("two",["OPEN"])]})
        self.assertEqual(r["shared_events"][0]["ticket_ids"],["one","two"])
        self.assertEqual(r["shared_events"][0]["unresolved_sport_stake"],"200.00")
        self.assertEqual(len(r["repeated_declared_legs"]),1)

    def test_only_actual_cash_enters_roi(self):
        a=ticket("one",["WON"]);a.update(status="WON",cash_returned="150.00")
        b=ticket("two",["OPEN"])
        r=audit_tickets({"tickets":[a,b]})
        self.assertEqual(r["confirmed_net_profit"],"50.00")
        self.assertEqual(r["confirmed_roi"],.5)

    def test_pending_cash_rejected(self):
        a=ticket("one",["LIVE"]);a["cash_returned"]="900.00"
        with self.assertRaises(ValueError):audit_tickets({"tickets":[a]})

    def test_voids_not_binary_losses(self):
        r=audit_tickets({"tickets":[ticket("one",["VOID"]),ticket("two",["VOID","WON"])]})
        self.assertEqual(r["sport_results"]["VOID"],1)
        self.assertEqual(r["ticket_win_rate"],1)

    def test_duplicate_ticket_cannot_inflate_record(self):
        a=ticket("one",["WON"])
        with self.assertRaises(ValueError):audit_tickets({"tickets":[a,a]})

    def test_no_fabricated_game_groups(self):
        a=ticket("one",["OPEN"]);b=ticket("two",["OPEN"])
        del a["legs"][0]["game"];del b["legs"][0]["game"]
        self.assertEqual(audit_tickets({"tickets":[a,b]})["shared_events"],[])

    def test_duplicate_and_nonfinite_json_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"input.json"
            for body in ['{"x":1,"x":2}','{"x":NaN}','{"x":1e999}']:
                p.write_text(body)
                with self.assertRaises(ValueError):read_json(p)
