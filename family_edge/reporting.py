"""Plain-English GENESIS research records and prospective comparison summaries."""
from __future__ import annotations
from statistics import mean
from .domain import FamilyError, now
from .statistics import block_interval
from .storage import Repository
from . import BUILD_STATUS

ROSTER = [
 ('Shaun','COMMAND CENTER','Direct the mission and resolve genuinely human decisions.'),
 ('Sean Calinawan','NED / HUMAN CONTEXT','Discover unconventional public/consented human-context signals; no private personal inference.'),
 ('Paula','LENS','Keep future information out of old information envelopes.'),
 ('Ned','PATTERN SCIENCE','Generate and test cross-sport hypotheses; preserve evidence and failures.'),
 ('Dan','EDGE','Lead unconventional discovery, retaining prior adversarial knowledge and negative findings.'),
 ('Vernon','ORACLE / EDGE FORECASTER','Forecast independently using EDGE/War Room intelligence; blind to Jonny forecast until both seal.'),
 ('Bill','CHIEF VALIDATOR / INTELLIGENCE INTEGRATOR','Reconcile cross-system evidence, calibration, contradictions and routing without overriding independent forecasts.'),
 ('Jonny Benton','ORACLE / RED FORECASTER','Forecast independently using RED TEAM intelligence; blind to Vernon forecast until both seal; Bill adjudicates.'),
 ('Noah','AUDIT','Own a read-only challenge; no review executed in this delivery.'),
 ('Jerry','RED TEAM / TECHNICAL INVESTIGATION','Reproduce failures and stress interfaces; preserve original findings and disclose code authorship.'),
 ('Reiley','GREAT LIBRARY','Retain original source archives and reproducible research records.'),
 ('Clint','SENTINEL / SECURITY','Retain independent security veto; no permission granted by code.'),
 ('JO','RED TEAM WAR ROOM DIRECTOR','Coordinate adversarial workflow; no HEARTH ethics-signature authority.'),
 ('Nando','FORTRESS','Keep research release on HOLD.'),
 ('Brandon','VAULT','Keep unconfirmed candidates out of certified discovery storage.'),
 ('Shay','STRATEGY','Prioritize unresolved predictive questions over routine version bumps.'),
 ('Aya','NED / EXPERIMENTAL INNOVATION','Develop experiments under Ned; no implied FORTRESS access.'),
 ('Preston','NED / HUMAN BENEFIT SCOUT','Lead consent-centered individual-help research under Ned; no unauthorized contact or spending.'),
 ('Kestrel','AYA RESEARCH ROUTE','Preserve Aya -> Preston -> Kestrel -> Aya routing as an assignment, not a running bird.'),
 ('Josh','EDGE WAR ROOM / DAN','Develop unconventional research questions with Dan.'),
 ('Avery','COMMUNICATIONS','Translate case and pattern records into readable briefs.'),
 ('Lorlie','ADVISORY','Preserve advisory assignment; no human action claimed.'),
 ('Jira','ADVISORY / WELLBEING','Preserve advisory assignment; no human action claimed.'),
 ('AP','ADVISORY','Preserve advisory assignment; no human action claimed.'),
 ('SCOUT','NED / PRESTON HUMAN BENEFIT','Find verified public/consented individual-help opportunities; protect dignity and privacy.'),
 ('CONVERGENCE','EVIDENCE RECONCILIATION','Keep baselines, hypotheses and result evidence distinguishable.'),
 ('Six FOBs','REGIONAL RESPONSIBILITIES','Existing regional architecture retained; not deployed by this package.'),
]
COMPANIONS = ['Ruby','Chili','Ponyo','Goya','Hop','Grey','Eagle','Stan','Rocky','Ziggy','Lulu','Lucy','Rex','Oakley','Leilani']

def personnel() -> list[dict]:
    rows=[{'name':name,'role':role,'mission':mission,'status':'CODE_WRITTEN_UNTESTED' if name in
           {'Sean Calinawan','Paula','Ned','Bill','Vernon','Dan','Jerry','Reiley','Avery'} else
           'HOLD' if name in {'Clint','JO','Nando','Brandon'} else 'ASSIGNMENT_RETAINED',
           'human_review':False,'autonomous_agent_deployed':False} for name,role,mission in ROSTER]
    rows += [{'name':name,'role':'Existing specialized/companion assignment','mission':'Preserve prior assignment.',
              'status':'UNCHANGED','human_review':False,'autonomous_agent_deployed':False} for name in COMPANIONS]
    return rows

def status(repo: Repository) -> dict:
    counts={c:len(repo.rows(c)) for c in ('public','predictions','outcomes','cases','patterns','film','genesis')}
    return {'build':BUILD_STATUS,'record_counts':counts,'personnel':personnel(),
            'story':'Public evidence, hidden results, sealed predictions and learned cases have separate stores. Candidate patterns are distinct from certified discoveries.',
            'fortress':'HOLD','vault':'NO_PROMOTION','human_approvals':{'HEARTH_SIGNOFF_PENDING':False,'CLINT':False},'ethics_authority':'AP/JIRA/MOM; procedure pending; JO is not signer'}

def run_report(repo: Repository, run_id: str) -> dict:
    plan=repo.get('genesis','plan:'+run_id)
    if plan is None: raise FamilyError('Unknown run.')
    cases=[c for c in repo.rows('cases','case') if c['run_id']==run_id]
    expected=plan['specification']['event_ids']
    actual={c['event']['id'] for c in cases}
    engines=set.intersection(*(set(c['metrics']) for c in cases)) if cases else set()
    summaries={}
    for engine in sorted(engines):
        rows=[c['metrics'][engine] for c in cases]
        binary=[r['binary_brier'] for r in rows if 'binary_brier' in r]
        log=[r['log_loss'] for r in rows if 'log_loss' in r]
        summaries[engine]={'games':len(rows),'mean_margin_absolute_error':mean(r['absolute_margin_error'] for r in rows),
                           'binary_brier':mean(binary) if binary else None,
                           'log_loss':'Infinity' if 'Infinity' in log else mean(log) if log else None,
                           'binary_scored_games':len(binary)}
    pairs={}
    baseline=plan['specification'].get('primary_baseline','MARKET_REFERENCE_V1')
    if baseline in engines:
        for engine in sorted(engines-{baseline}):
            diffs=[(c['event']['starts_at'][:10],c['metrics'][engine]['absolute_margin_error']-
                    c['metrics'][baseline]['absolute_margin_error']) for c in cases]
            pairs[engine]=block_interval(diffs)
    return {'run_id':run_id,'mode':plan['specification']['mode'],'cases_scored':len(cases),
            'registered_games':len(expected),'missing_games':sorted(set(expected)-actual),
            'complete_cohort':actual==set(expected),'scores':summaries,'paired_margin_error_vs_baseline':pairs,
            'discovery_count':len([p for p in repo.rows('patterns','candidate') if p['run_id']==run_id]),
            'limitations':['No automatic causal inference','Conditional uncertainty is not a prospective guarantee',
                           'Source identity and timestamps may be supplied rather than externally witnessed',
                           'Original frozen play-level models are not silently relabeled game predictors'],
            'created_at':now(),'fortress':'HOLD','vault':'NO_PROMOTION'}

def markdown(report: dict) -> str:
    lines=['# FAMILY research record','',f"Run: {report['run_id']}",
           f"Mode: {report['mode']}",f"Games scored: {report['cases_scored']} / {report['registered_games']}",
           '', '## What happened',
           'The public baseline and separate research forecasts were retained before their result-reveal step.',
           'A replay is not a claim that a forecast was actually published on its simulated historical date.',
           '', '| Forecast track | Games | Average margin error | Binary Brier | Log loss |',
           '|---|---:|---:|---:|---:|']
    for engine,row in report['scores'].items():
        lines.append(f"| {engine} | {row['games']} | {row['mean_margin_absolute_error']} | {row['binary_brier']} | {row['log_loss']} |")
    lines += ['', '## Limits']+[str(x) for x in report['limitations']]
    lines += ['', '**FORTRESS HOLD. VAULT: no promotion.**','']
    return '\n'.join(lines)
