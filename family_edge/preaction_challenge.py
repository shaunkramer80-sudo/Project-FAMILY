"""FL328: counterexample/cohort bookkeeping. Text is not watched film."""
from .preaction_evidence import assess,record as record_preaction
from .domain import digest
from .exact_market_replay import write_once,read_seal
from pathlib import Path

def challenge(packet,evidence_root):
    if packet['lane']!='EXPLORATORY_RECONSTRUCTION':raise ValueError('Explicit reconstruction lane required')
    base=assess(packet['evidence'],evidence_root)
    claims={x['id']:x for x in base['claims']};original={x['id']:x for x in packet['evidence']['claims']}
    hypotheses={}
    for h in packet['hypotheses']:
        if set(h)!={'id','claim_id','falsifier','cohort_frame','all_eligible_plays','cohort_complete'}:raise ValueError('Explicit hypothesis/cohort schema required')
        if h['id'] in hypotheses:raise ValueError('Duplicate hypothesis')
        if h['claim_id'] not in claims or not h['falsifier'].strip() or not h['cohort_frame'].strip():raise ValueError('Source claim and falsifier required')
        if type(h['cohort_complete']) is not bool:raise ValueError('Explicit cohort completeness required')
        n=h['all_eligible_plays']
        if n is not None and (type(n) is not int or n<0):raise ValueError('Cohort size UNKNOWN or nonnegative integer')
        if h['cohort_complete'] and n is None:raise ValueError('Unknown denominator cannot be complete')
        hypotheses[h['id']]=h
    cases=[];seen=set();plays=set()
    for c in packet['cases']:
        if set(c)!={'id','hypothesis_id','claim_id','condition','outcome','unit'}:raise ValueError('Explicit case schema required')
        if c['id'] in seen:raise ValueError('Duplicate case')
        seen.add(c['id'])
        if c['hypothesis_id'] not in hypotheses or c['claim_id'] not in claims:raise ValueError('Missing hypothesis/source claim')
        if any(x is not None and type(x) is not bool for x in [c['condition'],c['outcome']]):raise ValueError('Typed condition/outcome or UNKNOWN required')
        r=claims[c['claim_id']];raw=original[c['claim_id']]
        if c['unit'] not in {'GAME_TEXT_SHORTCUT','PLAY_MECHANISM'}:raise ValueError('Explicit observation unit required')
        qualified=c['unit']=='PLAY_MECHANISM' and r['film_verified'] and r['complete_chain']
        if qualified:
            key=(r['observed_event_id'],raw['play_id'],c['hypothesis_id'])
            if key in plays:raise ValueError('Duplicate play within hypothesis')
            plays.add(key)
        falsifies=c['condition'] is True and c['outcome'] is False
        status=('TIMED_PLAY_COUNTEREXAMPLE' if qualified else 'TEXT_LOGICAL_COUNTEREXAMPLE') if falsifies and (qualified or c['unit']=='GAME_TEXT_SHORTCUT') else 'TIMED_PLAY_SUPPORT' if qualified and c['condition'] is True and c['outcome'] is True else 'UNRESOLVED_NO_QUALIFIED_PLAY'
        cases.append(dict(c,source_id=r['source_id'],observed_event_id=r['observed_event_id'],status=status,qualified_play=qualified,eligibility_lane=r['eligibility_lane'],interpretation='Rejects an absolute only; no accuracy, causal or predictive lift' if status.endswith('COUNTEREXAMPLE') else 'No predictive promotion'))
    summaries=[]
    for hid,h in hypotheses.items():
        rs=[c for c in cases if c['hypothesis_id']==hid];eligible=[c for c in rs if c['qualified_play'] and c['condition'] is not None and c['outcome'] is not None]
        if h['cohort_complete'] and len(eligible)!=h['all_eligible_plays']:raise ValueError('Claimed complete cohort differs from qualified labeled plays')
        summaries.append(dict(id=hid,cohort_frame=h['cohort_frame'],all_eligible_plays=h['all_eligible_plays'],cohort_complete=h['cohort_complete'],qualified_labeled_plays=len(eligible),text_counterexamples=sum(c['status']=='TEXT_LOGICAL_COUNTEREXAMPLE' for c in rs),falsifier=h['falsifier'],effect_estimate=None,status='RESEARCH_ONLY_NO_COMPLETE_COHORT',release=False))
    groups={}
    for s in packet['evidence']['sources']:groups.setdefault(s['sha256'],[]).append(s['id'])
    return dict(input_sha256=digest(packet),lane=packet['lane'],hypotheses=summaries,cases=cases,source_alias_groups=list(groups.values()),distinct_retained_byte_objects=len(groups),source_ids=len(packet['evidence']['sources']),unique_text_counterexample_games=len({c['observed_event_id'] for c in cases if c['status']=='TEXT_LOGICAL_COUNTEREXAMPLE'}),qualified_plays=sum(c['qualified_play'] for c in cases),validated_improvements=0,release=False,external_actions=0)

def record(root,run_id,packet,evidence_root):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run ID required')
    result=challenge(packet,evidence_root);p=Path(root)/run_id
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=packet or read_seal(p/'RESULT.json')['body']!=result:raise ValueError('Immutable challenge changed')
        return result
    write_once(p/'INPUT.json',packet);write_once(p/'RESULT.json',result);return result
