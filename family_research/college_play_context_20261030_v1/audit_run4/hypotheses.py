"""Frozen college hypotheses. Longest gain is not explosive-play frequency."""
import collections
import statistics as stats
from college_history import normalize,timestamp

FREEZE='2026-10-31T20:20:36.305627+00:00'


def forecasts(history):
    rows=normalize(history,FREEZE)['rows']
    groups=collections.defaultdict(list)
    for r in rows:
        if r['category'] in ('rushing','receiving'):
            groups[(r['player_id'],r['category'])].append(r)
    out=[]
    for (pid,cat),hist in sorted(groups.items()):
        if len(hist)<5:continue
        recent=hist[-5:]
        opportunities=[r['values']['opportunities'] for r in recent]
        yards=[r['values']['YDS'] for r in recent]
        longs=[r['values']['LONG'] for r in recent]
        item=dict(player_id=pid,category=cat,team_id=recent[-1]['team_id'],
                  prior_game_ids=[r['game_id'] for r in recent],history_latest=recent[-1]['game_date'],
                  history_count=len(hist),hypotheses={})
        if all(x is not None for x in opportunities):
            mean2=stats.mean(opportunities[-2:]);prev3=stats.mean(opportunities[:3])
            item['hypotheses']['H1']=dict(signal=prev3>0 and mean2>=1.5*prev3,
               prediction=mean2,baseline=stats.mean(opportunities[-3:]),outcome_field='opportunities')
            if all(y is not None for y in yards) and sum(opportunities)>0:
                item['hypotheses']['H3']=dict(prediction=mean2*sum(yards)/sum(opportunities),
                     baseline=stats.mean(yards[-3:]),outcome_field='YDS')
        if all(x is not None for x in longs[-3:]):
            threshold=10 if cat=='rushing' else 20
            signal=sum(x>=threshold for x in longs[-3:])>=2
            item['hypotheses']['H2']=dict(signal=signal,prediction=int(signal),
                baseline=int(longs[-1]>=threshold),threshold=threshold,outcome_field='LONG')
        out.append(item)
    return out


def evaluate(history,new_rows):
    oldids={r['game_id'] for r in history}
    rejected=[];eligible=[]
    for row in new_rows:
        reason=('before_or_at_protocol_freeze' if timestamp(row['game_date'])<=timestamp(FREEZE)
                else 'already_in_training' if row['game_id'] in oldids else None)
        if reason:rejected.append(dict(game_id=row['game_id'],player_id=row['player_id'],reason=reason))
        else:eligible.append(row)
    future=normalize(eligible,'9999-01-01T00:00:00Z')['rows']
    by_subject=collections.defaultdict(list)
    for row in future:by_subject[(row['player_id'],row['category'])].append(row)
    graded=[];ungraded=[];predictions=forecasts(history)
    for f in predictions:
        rows=by_subject.get((f['player_id'],f['category']),[])
        if not rows:
            ungraded.append(dict(player_id=f['player_id'],category=f['category'],reason='no_later_observed_outcome'))
            continue
        r=rows[0] # First later OBSERVED row only; no invented absent appearances.
        for h,values in f['hypotheses'].items():
            actual=r['values'][values['outcome_field']]
            if actual is None:
                ungraded.append(dict(player_id=f['player_id'],category=f['category'],hypothesis=h,reason='missing_outcome'))
                continue
            if h=='H2':actual=int(actual>=values['threshold'])
            a=abs(actual-values['prediction']);b=abs(actual-values['baseline'])
            graded.append(dict(hypothesis=h,player_id=f['player_id'],category=f['category'],
                 game_id=r['game_id'],signal=values.get('signal'),actual=actual,
                 prediction=values['prediction'],baseline=values['baseline'],
                 error=a,baseline_error=b,difference=a-b))
    summary={}
    for h in ('H1','H2','H3'):
        rows=[r for r in graded if r['hypothesis']==h]
        if h=='H1':rows=[r for r in rows if r['signal']]
        summary[h]=dict(n=len(rows),mae=stats.mean(r['error'] for r in rows) if rows else None,
           baseline_mae=stats.mean(r['baseline_error'] for r in rows) if rows else None,
           wins=sum(r['difference']<0 for r in rows),ties=sum(r['difference']==0 for r in rows),
           losses=sum(r['difference']>0 for r in rows))
    binary=[r for r in graded if r['hypothesis']=='H2']
    summary['H2']['confusion']={key:sum(r['prediction']==p and r['actual']==a for r in binary)
        for key,p,a in [('tp',1,1),('fp',1,0),('tn',0,0),('fn',0,1)]}
    summary['H2']['signal_positive']=sum(r['signal'] is True for r in binary)
    summary['H2']['signal_negative']=sum(r['signal'] is False for r in binary)
    return dict(protocol_freeze=FREEZE,forecasts=predictions,rejected=rejected,
                ungraded=ungraded,graded=graded,summary=summary,
                note='Supplied new rows must be verified final results with source receipts. No calibration, role-causality or betting claims.')
