"""Strict source-specific adapters with unresolved records retained in audits."""
from collections import Counter,defaultdict
from datetime import datetime
import csv,gzip,io
from zoneinfo import ZoneInfo
from .domain import FamilyError
from .multisport_patterns import num,part


def csv_rows(path):
    raw=path.read_bytes()
    if raw[:2]==b'\x1f\x8b':raw=gzip.decompress(raw)
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))


def cfb(rows,season):
    part('CFB',season);games=[];audit=Counter();quarantine=[];groups=defaultdict(list)
    for i,r in enumerate(rows,2):
        audit['source_rows']+=1
        if r['season']!=str(season):raise FamilyError('CFB season disagreement.')
        if r['season_type']!='2':audit['other_stage_retained']+=1;continue
        groups[r['game_id']].append((i,r))
    for gid,vs in groups.items():
        keys={tuple(sorted(r.items())) for i,r in vs}
        if not gid or len(keys)!=1:
            quarantine.append(dict(id=gid,rows=[i for i,r in vs],reason='MISSING_ID_OR_CONFLICTING_VERSIONS'));continue
        r=vs[0][1]
        try:
            day=datetime.fromisoformat(r['game_date'].replace('Z','+00:00')).astimezone(ZoneInfo('America/New_York')).date().isoformat()
            if int(day[:4]) not in (season,season+1):raise ValueError()
        except ValueError:quarantine.append(dict(id=gid,reason='INVALID_DATE'));continue
        hs=num(r['home_score'],nonnegative=True);avs=num(r['away_score'],nonnegative=True)
        if r['status']!='STATUS_FINAL':hs=None;avs=None;audit['not_final_retained']+=1
        if not r['home_id'] or not r['away_id'] or r['home_id']==r['away_id']:
            quarantine.append(dict(id=gid,reason='INVALID_TEAMS'));continue
        games.append(dict(id=gid,season=season,day=day,home=r['home_id'],away=r['away_id'],hs=hs,**{'as':avs},neutral=r['neutral_site']=='true',source_rows=[i for i,r in vs]))
    return games,dict(counts=dict(audit),quarantine=quarantine)


def mlb(rows,season):
    part('MLB',season);games=[];audit=Counter();quarantine=[];seen=set()
    for i,r in enumerate(rows,2):
        audit['source_rows']+=1
        if r['gametype']!='regular':audit['other_stage_retained']+=1;continue
        if r['season']!=str(season):raise FamilyError('MLB season disagreement.')
        gid=r['gid']
        if gid in seen:raise FamilyError('Duplicate MLB game requires explicit reconciliation.')
        seen.add(gid)
        try:
            day=datetime.strptime(r['date'],'%Y%m%d').date().isoformat()
            if int(day[:4])!=season:raise ValueError()
        except ValueError:quarantine.append(dict(id=gid,reason='INVALID_DATE',source_row=i));continue
        hs=num(r['hruns'],nonnegative=True);avs=num(r['vruns'],nonnegative=True)
        if r['suspend'] not in ('','(none)'):
            quarantine.append(dict(id=gid,reason='SUSPENDED_COMPLETION_TIMING_INVESTIGATION',original_date=day,completion_date_claim=r['suspend'],
                                   source_final_home=hs,source_final_away=avs,source_row=i,candidate_retained=True))
            hs=None;avs=None;audit['suspended_games_retained_without_premature_result_updates']+=1
        if r['forfeit'] not in ('','(none)'):hs=None;avs=None;audit['forfeit_result_unresolved']+=1
        if not r['hometeam'] or not r['visteam'] or r['hometeam']==r['visteam']:
            quarantine.append(dict(id=gid,reason='INVALID_TEAMS',source_row=i));continue
        games.append(dict(id=gid,season=season,day=day,home=r['hometeam'],away=r['visteam'],hs=hs,**{'as':avs},source_rows=[i]))
    return games,dict(counts=dict(audit),quarantine=quarantine)


def nhl(rows):
    audit=Counter();quarantine=[];groups=defaultdict(list);games=[]
    for i,r in enumerate(rows,2):
        audit['source_rows']+=1
        if r['situation']!='all':audit['other_situations_retained']+=1;continue
        season=int(r['season'])
        if season not in range(2008,2026):audit['outside_frozen_seasons_retained']+=1;continue
        if num(r['playoffGame'])!=0:audit['playoffs_retained_separately']+=1;continue
        groups[(season,r['gameId'])].append((i,r))
    for (season,gid),vs in groups.items():
        hs=[(i,r) for i,r in vs if r['home_or_away']=='HOME'];aws=[(i,r) for i,r in vs if r['home_or_away']=='AWAY']
        if len(vs)!=2 or len(hs)!=1 or len(aws)!=1:
            quarantine.append(dict(id=gid,rows=[i for i,r in vs],reason='HOME_AWAY_CARDINALITY'));continue
        hi,h=hs[0];ai,a=aws[0]
        scores=[num(r[k],nonnegative=True) for r in (h,a) for k in ('goalsFor','goalsAgainst')]
        if (h['team']!=a['opposingTeam'] or a['team']!=h['opposingTeam'] or h['gameDate']!=a['gameDate'] or h['team']==a['team'] or
            any(v is None or v!=int(v) for v in scores) or scores[0]!=scores[3] or scores[1]!=scores[2]):
            quarantine.append(dict(id=gid,rows=[hi,ai],reason='RECIPROCAL_ID_DATE_SCORE_DISAGREEMENT'));continue
        try:
            day=datetime.strptime(h['gameDate'],'%Y%m%d').date().isoformat()
            if int(day[:4]) not in (season,season+1):raise ValueError()
        except ValueError:quarantine.append(dict(id=gid,reason='INVALID_DATE'));continue
        qh=[num(h[k],nonnegative=True) for k in ('xGoalsFor','xGoalsAgainst')];qa=[num(a[k],nonnegative=True) for k in ('xGoalsFor','xGoalsAgainst')]
        games.append(dict(id=gid,season=season,day=day,home=h['team'],away=a['team'],hs=scores[0],**{'as':scores[1]},
                          hq=[x if x is not None else float('nan') for x in qh],aq=[x if x is not None else float('nan') for x in qa],source_rows=[hi,ai]))
    return games,dict(counts=dict(audit),quarantine=quarantine)
