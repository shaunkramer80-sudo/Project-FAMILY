"""Ticket-level results and shared exposure from existing saved receipts.

Sport results and confirmed cash settlement are separate. No leg win rate is
substituted for a ticket win rate, and no hit-rate power is called a joint model.
"""
from collections import defaultdict
from decimal import Decimal
from .tickets import amount


def audit_tickets(snapshot):
    tickets = snapshot.get("tickets")
    if not isinstance(tickets, list):
        raise ValueError("Expected a ticket-store snapshot")
    ids, records, games, labels = set(), [], defaultdict(list), defaultdict(list)
    statuses = defaultdict(int)
    cash, staked_settled = Decimal(0), Decimal(0)
    binary_legs, won_legs = 0, 0
    for t in tickets:
        if not isinstance(t, dict) or not t.get("id") or t["id"] in ids:
            raise ValueError("Unique ticket IDs required")
        ids.add(t["id"])
        legs = t.get("legs")
        if not isinstance(legs, list) or not legs:
            raise ValueError("Ticket legs required")
        stake = Decimal(amount(t["stake"]))
        states = [leg.get("status", "UNKNOWN") for leg in legs]
        if any(s not in {"WON","LOST","VOID","OPEN","LIVE","UNKNOWN","CASHED_OUT"} for s in states):
            raise ValueError("Invalid leg state")
        if "LOST" in states:
            sport = "LOST"
        elif all(s == "VOID" for s in states):
            sport = "VOID"
        elif all(s in {"WON","VOID"} for s in states):
            sport = "WON"
        else:
            sport = "PENDING"
        book = t.get('status', 'UNKNOWN')
        result = book if book in {'WON', 'LOST', 'VOID', 'CASHED_OUT'} else sport
        statuses[result] += 1
        actual_cash = t.get("cash_returned")
        if actual_cash is not None:
            if t.get("status") not in {"WON", "LOST", "VOID", "CASHED_OUT"}:
                raise ValueError("Cash on a pending ticket is not settlement")
            cash += Decimal(amount(actual_cash))
            staked_settled += stake
        event_ids, contracts = set(), set()
        for leg in legs:
            if leg.get("status") in {"WON", "LOST"}:
                binary_legs += 1
                won_legs += leg["status"] == "WON"
            event = leg.get("event_id") or leg.get("game_id") or leg.get("game")
            if event:
                event_ids.add(str(event))
            # This is only declared-label grouping unless a source-bound ID is supplied.
            key = (str(event or ""), str(leg.get("name", "")),
                   str(leg.get("market", "")), str(leg.get("period", "")),
                   str(leg.get("line", "")), str(leg.get("side", "")))
            contracts.add(key)
        for event in event_ids:
            games[event].append((t["id"], stake, sport))
        for contract in contracts:
            labels[contract].append((t["id"], stake, sport))
        records.append({"ticket_id": t["id"], "leg_count": len(legs),
                        "sport_result": sport, "recorded_book_status": book,
                        "counted_result": result,
                        "result_basis": 'RECORDED_BOOK_STATUS' if result == book and book in {'WON','LOST','VOID','CASHED_OUT'} else 'RECORDED_LEG_RESULTS',
                        "book_leg_disagreement": book in {'WON','LOST','VOID'} and sport != 'PENDING' and book != sport,
                        "cash_returned": actual_cash, "stake": amount(stake),
                        "needs_cash_settlement": actual_cash is None,
                        "more_than_two_legs": len(legs) > 2,
                        "same_event_legs": len([l for l in legs if l.get("event_id") or l.get("game_id") or l.get("game")]) > len(event_ids)})
    def groups(mapping):
        return [{"key": list(key) if isinstance(key, tuple) else key,
                 "ticket_ids": [v[0] for v in values],
                 "original_stake": amount(sum((v[1] for v in values), Decimal(0))),
                 "unresolved_sport_stake": amount(sum((v[1] for v in values if v[2]=="PENDING"), Decimal(0)))}
                for key, values in sorted(mapping.items()) if len(values)>1]
    n = statuses["WON"]+statuses["LOST"]
    return {"scope": "PROVIDED_TICKETS_ONLY", "ticket_count": len(tickets),
            "sport_results": dict(statuses),
            "ticket_win_rate": statuses["WON"]/n if n else None,
            "decided_ticket_count": n,
            "leg_occurrence_win_rate": won_legs/binary_legs if binary_legs else None,
            "graded_leg_occurrences": binary_legs,
            "leg_occurrences_are_not_independent": True,
            "confirmed_cash_returned": amount(cash),
            "confirmed_settled_stake": amount(staked_settled),
            "confirmed_net_profit": format(cash-staked_settled, ".2f"),
            "confirmed_roi": float((cash-staked_settled)/staked_settled) if staked_settled else None,
            "shared_events": groups(games), "repeated_declared_legs": groups(labels),
            "records": records,
            "limitations": ["Reported labels do not authenticate exact contract identity.",
                            "A losing leg resolves the ordinary parlay sport result, not bookmaker cash settlement.",
                            "Pending, missing cash and changed settlement terms are not inferred.",
                            "Incomplete receipt history cannot establish overall performance.",
                            "These are observed records, not future probabilities or an edge estimate."]}
