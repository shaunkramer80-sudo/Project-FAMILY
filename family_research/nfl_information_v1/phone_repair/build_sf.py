import argparse,csv,gzip,json,statistics,sys
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument('--source-dir', required=True, type=Path, help='Extracted raw/ directory from the source archive')
parser.add_argument('--output-dir', type=Path, default=Path('.'))
parser.add_argument('--features-dir', type=Path, default=Path(__file__).resolve().parent.parent)
args=parser.parse_args()
sys.path.insert(0,str(args.features_dir.resolve()))
args.output_dir.mkdir(parents=True,exist_ok=True)
from features import build_examples
rows=[]
for y in (2023,2024):
 with gzip.open(args.source_dir/f'player_stats_{y}.csv.gz','rt') as f: rows.extend(csv.DictReader(f))
ex,excluded=build_examples(rows)
lookup={(int(r['season']),int(r['week']),r['recent_team'],r['player_id']):r for r in rows if r['season_type']=='REG'}
fields=['season','week','opponent','player','player_id','position','prior_weeks','prior3_targets','previous3_targets','target_change','prior3_receiving_yards','previous3_receiving_yards','yard_change','next_game_receiving_yards','prior6_yard_baseline','target_rise_without_yard_rise','snap_count','routes_run','first_quarter_targets']
out=[]
for e in ex:
 if e['team']!='SF':continue
 r=lookup[(e['season'],e['week'],'SF',e['player_id'])]
 p=[lookup[(e['season'],w,'SF',e['player_id'])] for w in e['prior_weeks']]
 avg=lambda z,k:statistics.fmean(float(t[k]) for t in z)
 t0,t1=avg(p[:3],'targets'),avg(p[3:],'targets');y0,y1=avg(p[:3],'receiving_yards'),avg(p[3:],'receiving_yards')
 out.append(dict(zip(fields,[e['season'],e['week'],r['opponent_team'],r['player_display_name'],e['player_id'],e['position'],','.join(map(str,e['prior_weeks'])),round(t1,4),round(t0,4),round(t1-t0,4),round(y1,4),round(y0,4),round(y1-y0,4),e['outcome'],round(e['x'][0],4),t1-t0>=1 and y1<=y0,'','',''])))
p=args.output_dir/'SF_USAGE_TREND_2023_2024.csv'
with p.open('w') as f:
 w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(out)
flags=[r for r in out if r['target_rise_without_yard_rise']]
result={'eligible_rows':len(out),'flagged_rows':len(flags),'rows':flags,'source':'2023/2024 reused development data; exploratory, not validated','missing':['snap_count','routes_run','first_quarter_targets'],'summary_counts':{'eligible_player_games':len(out),'flagged_player_games':len(flags),'flagged_above_six_game_yard_baseline':sum(x['next_game_receiving_yards']>x['prior6_yard_baseline'] for x in flags),'flagged_not_above_six_game_yard_baseline':sum(x['next_game_receiving_yards']<=x['prior6_yard_baseline'] for x in flags)}}
(args.output_dir/'SF_USAGE_RESULT.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
