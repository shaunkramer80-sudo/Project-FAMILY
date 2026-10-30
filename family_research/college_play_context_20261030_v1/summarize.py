import json,collections,pathlib
r=pathlib.Path(__file__).parent
rows=[json.loads(x) for x in (r/'plays.jsonl').read_text().splitlines()]
assert len(rows)==len({(x['game_id'],x['play_id']) for x in rows})
assert all(x['game_date']<'2026-10-30T00:00:00Z' for x in rows)
groups={}
for p in rows:
 k=(p['game_id'],p['offense_team_id'],p['period']);g=groups.setdefault(k,{'game_id':k[0],'offense_team_id':k[1],'period':k[2],'plays':0,'pass_plays':0,'rush_plays':0,'explosive_pass_plays':0,'explosive_rush_plays':0,'red_zone_plays':0,'third_down_plays':0})
 g['plays']+=1;g['pass_plays']+=p['kind']=='pass';g['rush_plays']+=p['kind']=='rush';y=p['yards'];g['explosive_pass_plays']+=p['kind']=='pass' and isinstance(y,(int,float)) and y>=20;g['explosive_rush_plays']+=p['kind']=='rush' and isinstance(y,(int,float)) and y>=10;z=p['yards_to_endzone'];g['red_zone_plays']+=isinstance(z,(int,float)) and 0<=z<=20;g['third_down_plays']+=p['down']==3
out={'status':'DESCRIPTIVE_INPUT_NOT_PREDICTION','definitions':{'pass_plays':'ESPN play type contains pass; not calibrated dropback count','rush_plays':'play type contains rush/run/scramble','explosive_pass':'pass play net yardage >=20','explosive_rush':'rush play net yardage >=10','red_zone':'play starts with 0..20 yards to endzone','overtime':'period >4; retained separately'},'rows':list(groups.values())}
(r/'PATTERN_INPUTS.json').write_text(json.dumps(out,indent=2))
c=json.loads((r/'COVERAGE.json').read_text());brief={k:v for k,v in c.items() if k!='games'};brief['next_tests']=['Does a recent increase in pass-play share persist after score-state and opponent adjustment?','Do explosive-play rates persist in later games after accounting for small samples?','Do red-zone opportunities increase with an independently verified role change?'];brief['required_before_forecast']=['Player targets, routes and snap participation with coverage reported.','Pre-game availability and forecast snapshot timestamps.','Chronological evaluation on games not used to choose patterns.'];brief['not_done']=['Remote SHOTIME ingestion or training','Calibrated player-prop probability model','Live market join'];(r/'EXPANSION_SUMMARY.json').write_text(json.dumps(brief,indent=2))
print(json.dumps(brief))
