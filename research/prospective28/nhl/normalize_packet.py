from pathlib import Path
import json,datetime,hashlib
p=Path(__file__).resolve().parent
spec=json.loads((p/'SELECTION_PREREGISTRATION.json').read_text()); cut=spec['history_cutoff_date']; out=[];excluded=[]
for player in spec['players']:
 rows={}
 for season in [2026,2027]:
  path=p/f'espn_log_{player["provider_player_id"]}_{season}.json'; d=json.loads(path.read_text()); names=d['names']; i=names.index('shotsTotal'); j=names.index('timeOnIcePerGame')
  for typ in d.get('seasonTypes',[]):
   if 'Regular Season' not in typ['displayName']:continue
   for cat in typ.get('categories',[]):
    if cat.get('type')!='event':continue
    for r in cat.get('events',[]):
     eid=r['eventId'];ev=d['events'][eid];date=ev['gameDate'][:10]; team=ev.get('team',{}).get('id');reason=None
     if team!='124292':reason='HISTORICAL_TEAM_NOT_SEA'
     if date>cut:reason='AFTER_BUFFERED_CUTOFF'
     try:
      shots=int(r['stats'][i]);mm,ss=r['stats'][j].split(':');mins=int(mm)+int(ss)/60
      if shots<0 or mins<=0:reason='INVALID_TARGET_OR_MINUTES'
     except Exception:reason='MISSING_OR_INVALID_STATS'
     if reason:excluded.append({'player_id':player['provider_player_id'],'event_id':eid,'source':path.name,'reason':reason});continue
     row={'league':'NHL','provider':'ESPN','player_id':player['provider_player_id'],'player_name':player['name'],'team':'SEA','provider_team_id':team,'event_id':eid,'date':date,'start_utc':ev['gameDate'],'stat':shots,'minutes':mins,'threshold':3,'source_capture':path.name,'team_evidence':'per-event team.id; not current roster substitution','game_result':ev.get('gameResult')}
     if eid in rows and row!=rows[eid]:raise ValueError('Conflicting duplicate')
     rows[eid]=row
 prior=sorted(rows.values(),key=lambda r:(r['date'],r['event_id']))[-20:]
 out.append({'player':player,'prior_n':len(prior),'status':'ELIGIBLE_CONDITIONAL_ON_PLAYING' if len(prior)>=10 else 'ABSTAIN_INSUFFICIENT_PRIORS','current_availability':'UNKNOWN','confirmed_lineup':'UNKNOWN','prior_rows':prior})
packet={'generated_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'specification':spec,'provider':'ESPN; official NHL API inaccessible403','event_status':'SCHEDULED from captured scoreboard','selected_players':out,'exclusions':excluded,'frozen_model':'build72/NHL_MODEL_FREEZE.json; unchanged','limitations':['Current roster is ESPN, official roster corroborated only through indexed official page names, not raw API','No confirmed game-day playing status or line/powerplay role','No opponent-strength adjustment','Target game local dateOct28 used; UTCstartOct29; conservative two-date bufferOct26','No sportsbook consulted; source payload contains navigation URLs only','No forecasts generated in this acquisition task']}
(p/'CURRENT_NHL_PACKET.json').write_text(json.dumps(packet,indent=2)+'\n')
for receipt in p.glob('*.receipt.json'):
 r=json.loads(receipt.read_text()); raw=p/(r.get('file') or receipt.name.replace('.receipt.json','.json'))
 if raw.exists():
  r['request_started_at_utc']=r['retrieved_at'];r['retrieved_at']=datetime.datetime.fromtimestamp(raw.stat().st_mtime,datetime.timezone.utc).isoformat();r['retrieved_clock_method']='raw file write completion mtime, after HTTP response fully read';receipt.write_text(json.dumps(r,indent=2)+'\n')
print([(r['player']['name'],r['prior_n'],r['prior_rows'][-1]['date'] if r['prior_rows'] else None) for r in out])
