"""Run collect.py, then summarize.py, then this file; no network requests here."""
import collections,json,pathlib
R=pathlib.Path(__file__).parent
coverage=json.loads((R/'COVERAGE.json').read_text())
games={x['game_id']:x for x in coverage['games']}; seen=set();players=[]
for path in (R/'raw').glob('*.json'):
 d=json.loads(path.read_text()); game=d.get('header',{}).get('id')
 if game not in games or game in seen:continue
 seen.add(game)
 for team in d.get('boxscore',{}).get('players',[]):
  for category in team.get('statistics',[]):
   for row in category.get('athletes',[]):
    athlete=row.get('athlete',{}); labels=category.get('labels',[]); stats=row.get('stats',[])
    if athlete.get('id') and len(labels)==len(stats):
     players.append(dict(game_id=game,game_date=games[game]['date'],team_id=team.get('team',{}).get('id'),team=team.get('team',{}).get('displayName'),player_id=athlete['id'],player=athlete.get('displayName'),category=category.get('name'),statistics=dict(zip(labels,stats))))
assert len(players)==len({(p['game_id'],p['team_id'],p['player_id'],p['category']) for p in players})
(R/'player_games.jsonl').write_text(''.join(json.dumps(p)+'\n' for p in players))
summary=json.loads((R/'EXPANSION_SUMMARY.json').read_text()); summary.update(player_category_game_rows=len(players),unique_players=len({p['player_id'] for p in players}),participant_coverage_note='No per-play participants. Separate full-game boxscores.')
offense=[p for p in players if p['category'] in ('passing','rushing','receiving')]
summary.update(published_player_rows=len(offense),published_categories=['passing','rushing','receiving'])
(R/'EXPANSION_SUMMARY.json').write_text(json.dumps(summary,indent=2))
(R/'COLLEGE_PATTERN_PACK.json').write_text(json.dumps(dict(summary=summary,player_boxscores=offense,play_context=json.loads((R/'PATTERN_INPUTS.json').read_text())),separators=(',',':')))
print(len(offense),'offensive rows; duplicate checks passed')
