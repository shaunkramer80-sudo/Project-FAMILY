"""Current FAMILY guardian roster and executable value-evidence gap checks.

These are software diagnostics, not independent release signatures. Existing
core guardian routes are deliberately not invoked or modified.
"""
from __future__ import annotations

import json


ROSTER = (
    ("ROCKY", "Gap Analyzer Commander", "SHAUN_AND_CLINT"),
    ("STAN", "Guardian", "SHAUN_AND_CLINT"),
    ("LULU", "Guardian", "SHAUN_AND_CLINT"),
    ("RUBY", "Air Wing Commander", "SHAUN_AND_CLINT"),
    ("CHILI", "Gap Analyzer Deputy", "CLINT_SUPPORT"),
    ("PONYO", "Guardian support", "SHAUN_SUPPORT"),
    ("GOYA", "Guardian support", "SHAUN_SUPPORT"),
    ("HOP", "Guardian support", "CLINT_SUPPORT"),
)


def guardian_report(*, signal_report=None, parlay_reports=None):
    """Inspect declared value outputs, retain gaps and preserve direct reporting.

ROCKY identifies gaps. CHILI groups those same gaps for triage; this is not a
second independent audit. Other roster entries retain their current command
relationship without inventing a completed service or a new assignment.
"""
    if signal_report is not None and not isinstance(signal_report, dict):
        raise ValueError("signal_report must be an object or null")
    if parlay_reports is None:
        parlay_reports = []
    if not isinstance(parlay_reports, list) or any(not isinstance(x, dict) for x in parlay_reports):
        raise ValueError("parlay_reports must be a list of objects")
    try:
        json.dumps([signal_report, parlay_reports], allow_nan=False)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Finite JSON value reports required") from exc

    gaps = []

    def add(scope, code, detail):
        gaps.append({"scope": scope, "code": code, "detail": detail})

    if signal_report is None and not parlay_reports:
        add("INPUT", "NO_VALUE_REPORTS", "No evidence outputs supplied")
    if signal_report is not None:
        add("SIGNAL", "SOURCE_AUTHENTICATION_NOT_ESTABLISHED",
            "Scoring an input does not authenticate its source or publication clocks")
        add("SIGNAL", "ACCEPTED_TICKET_OUTCOME_NOT_ESTABLISHED",
            "A role-outcome improvement is not an exact accepted-ticket outcome probability")
        if signal_report.get("release") != "HOLD" or signal_report.get("automatic_clearance") is not False:
            add("SIGNAL", "UNEXPECTED_RELEASE_DECLARATION", "Value diagnostics cannot provide release approval")
        rows = signal_report.get("rows")
        if not isinstance(rows, list):
            add("SIGNAL", "ROW_AUDIT_MISSING", "Per-input evidence rows were not supplied")
        else:
            for i, row in enumerate(rows):
                if not isinstance(row, dict):
                    add(f"SIGNAL_ROW:{i}", "MALFORMED_ROW_AUDIT", "Expected an audit object")
                elif row.get("status") not in {"TRAINED", "SCORED", "OTHER_SEASON"}:
                    add(f"SIGNAL_ROW:{i}", "UNSCORED_OR_REJECTED_ROW", str(row.get("status", "UNKNOWN")))
    for i, report in enumerate(parlay_reports):
        scope = f"PARLAY:{i}"
        add(scope, "JOINT_PROBABILITY_NOT_VALIDATED",
            "A dependency assumption or supplied joint probability is a scenario input")
        if report.get("outcome_scope") != "EXACT_TICKET_LEG_OUTCOME":
            add(scope, "OUTCOME_SCOPE_NOT_ACCEPTED_TICKET_LEG", "Source outcome has no accepted-leg win binding")
        if report.get("decimal_odds") is None:
            add(scope, "QUOTED_ODDS_UNKNOWN", "Expected return cannot be established without a quote")
        if report.get("stake") is None:
            add(scope, "STAKE_UNKNOWN", "Absolute exposure and profit remain unknown")
        declared_gaps = report.get("gaps", [])
        if not isinstance(declared_gaps, list):
            raise ValueError("Parlay gaps must be a list")
        for gap in declared_gaps:
            code = gap.get("code") if isinstance(gap, dict) else str(gap)
            add(scope, "DECLARED_GAP", str(code))
        if report.get("release") != "HOLD" or report.get("automatic_clearance") is not False:
            add(scope, "UNEXPECTED_RELEASE_DECLARATION", "Value diagnostics cannot provide release approval")
    counts = {}
    for gap in gaps:
        counts[gap["code"]] = counts.get(gap["code"], 0) + 1
    roster = [{"name": name, "role": role, "support_lane": lane,
               "direct_reporting": ["SHAUN", "CLINT"],
               "execution": "SOFTWARE_GAP_CHECK_COMPLETE" if name == "ROCKY" else
                            "SOFTWARE_TRIAGE_COMPLETE" if name == "CHILI" else "ROSTER_RETAINED"}
              for name, role, lane in ROSTER]
    return {"schema": "FAMILY_VALUE_GUARDIANS_V1", "roster": roster,
            "gaps": gaps, "gap_counts": counts,
            "triage": {"owner": "CHILI", "source": "ROCKY_SAME_DIAGNOSTIC", "open_gap_count": len(gaps)},
            "independent_signoff": "NOT_ESTABLISHED", "release": "HOLD", "automatic_clearance": False}
