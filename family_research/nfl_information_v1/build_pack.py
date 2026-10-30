"""Build compact source-grounded knowledge cards and a reproducible diagnostic."""
import collections
import csv
import gzip
import io
import json
from pathlib import Path
import statistics
from features import build_examples, evaluate, number


def read_csv(path):
    content = path.read_bytes()
    if path.name.endswith('.gz'):
        content = gzip.decompress(content)
    return list(csv.DictReader(io.StringIO(content.decode('utf-8-sig'))))


def build(raw, out):
    out.mkdir(parents=True, exist_ok=True)
    cards = out / 'team_cards'
    cards.mkdir(exist_ok=True)
    rows = sum((read_csv(raw / f'player_stats_{season}.csv.gz') for season in (2023, 2024)), [])
    examples, rejected = build_examples(rows)
    report = evaluate(examples)
    report['excluded_count'] = len(rejected)
    report['excluded_reasons'] = dict(collections.Counter(r['reason'] for r in rejected))
    (out / 'model_diagnostic.json').write_text(json.dumps(report, indent=2)+'\n')
    runtime = raw.parent
    (runtime/'feature_rows.json').write_text(json.dumps(examples))
    (runtime/'excluded_rows.json').write_text(json.dumps(rejected))
    coverage = []
    ngs = {}
    for season in (2023, 2024):
        for kind in ('passing','receiving','rushing'):
            items = read_csv(raw / f'ngs_{season}_{kind}.csv.gz')
            weekly = [r for r in items if r['season_type']=='REG' and int(r['week'])>0]
            coverage.append({'season':season,'kind':kind,'total_rows':len(items),'regular_week_rows':len(weekly),
                             'weeks':sorted({int(r['week']) for r in weekly}),
                             'players':len({r['player_gsis_id'] for r in weekly})})
            for r in weekly:
                ngs.setdefault((season, r['team_abbr'],r['player_gsis_id']),[]).append(r)
    groups = collections.defaultdict(list)
    for r in rows:
        if r['season_type']=='REG' and r['position'] in ('RB','WR','TE','QB'):
            groups[(r['season'],r['recent_team'],r['player_id'])].append(r)
    by_team = collections.defaultdict(list)
    for (season,team,pid), items in sorted(groups.items()):
        if season != '2024':
            continue
        items.sort(key=lambda r:int(r['week']))
        last=items[-6:]
        mean=lambda field: round(statistics.fmean(float(r[field]) for r in last if number(r[field]) is not None),2) if any(number(r[field]) is not None for r in last) else None
        by_team[team].append([items[-1]['player_display_name'],pid,items[-1]['position'],len(items),
                              ','.join(r['week'] for r in last),mean('targets'),mean('receiving_yards'),
                              mean('carries'),mean('rushing_yards'),mean('passing_yards'),
                              len(ngs.get((2024,team,pid),[]))])
    for team,items in sorted(by_team.items()):
        lines=[f'# {team} — historical 2024 player information', '',
               'FAMILY_NFL_INFORMATION_V1. Development history, NOT current roster or current projection.',
               'Captured October29/30 2026UTC from nflverse; publication clocks UNKNOWN. NFL2025+ untouched.',
               'Means use the final up-to-six observed regular-season rows on this exact team. Missing appearances are not zeroes; a traded player has separate team histories.',
               'NGS column counts matching 2024 regular-week records. Zero means NO matching record, not zero ability.', '',
               '| Player | GSIS ID | Pos | Games observed | Last weeks | Targets/game | Rec yards/game | Carries/game | Rush yards/game | Pass yards/game | NGS weeks |',
               '|---|---|---|---|---|---|---|---|---|---|---|']
        lines += ['| '+' | '.join(map(str,r))+' |' for r in items]
        lines += ['', 'Source: https://github.com/nflverse/nflverse-data/releases/tag/player_stats',
                  'NextGen source: https://github.com/nflverse/nflverse-data/releases/tag/nextgen_stats',
                  'A full 2024 next-gen season is NOT present in this captured provider snapshot.',
                  'Raw hashes and cohort limits: source_receipts.json, coverage.json and PROTOCOL.md.']
        (cards/f'{team}_2024.md').write_text('\n'.join(lines)+'\n')
    participation = []
    for season in (2023,2024):
        path=raw/f'pbp_participation_{season}.csv'
        if not path.exists():
            continue
        data=read_csv(path)
        fields=list(data[0]) if data else []
        counts={field:dict(collections.Counter(r.get(field) or 'UNKNOWN' for r in data))
                for field in ('defense_man_zone_type','defense_coverage_type','offense_formation','route','was_pressure') if field in fields}
        participation.append({'season':season,'rows':len(data),'fields':fields,'counts':counts,
                              'attribution':'FTN Data via nflverse','license':'CC-BY-SA-4.0',
                              'publication_limitation':'Released after postseason; not a verified pregame-available feed.',
                              'route_limitation':'Primary receiver route label only; NOT all-player routes run or complete XY trajectories.'})
    summary={'schema':'FAMILY_NFL_INFORMATION_V1','allowed_seasons':[2023,2024],
             'player_stat_rows':len(rows),'regular_season_rows':sum(r['season_type']=='REG' for r in rows),
             'player_season_team_groups':len(groups),'team_cards':len(by_team),
             'ngs':coverage,'participation':participation,
             'current_rosters':False,'live_market_quotes':False,'protected_holdouts_opened':False,
             'claimed_profitable_edge':False,'raw_sources_republished_in_git':False}
    (out/'coverage.json').write_text(json.dumps(summary,indent=2)+'\n')
    receipt=json.loads((raw.parent/'source_receipts.json').read_text())
    (out/'source_receipts.json').write_text(json.dumps(receipt,indent=2)+'\n')
    brief=['# FAMILY NFL — acquired information and next research task','',
           f'Actual source rows: {len(rows):,} player-stat rows; {sum(x["total_rows"] for x in coverage):,} next-gen rows; {sum(x["rows"] for x in participation):,} participation rows.',
           f'Prepared {len(by_team)} historical team cards. 2023 training cases {report["train_count"]}; reused 2024 diagnostic cases {report["test_count"]}; excluded {len(rejected)} retained.',
           f'Baseline mean absolute error {report["baseline_mae_yards"]:.4f} receiving yards; candidate {report["candidate_mae_yards"]:.4f}; gain {report["mae_gain_yards"]:.4f}.',
           'This is an actual retrospective mean-yardage diagnostic, NOT a touchdown model, win rate, validated probability, current player ranking or profitable betting edge.',
           '2024 NextGen data are sparse: do not call the year complete. Participation is postseason-published: do not use it as if available before those historical games.',
           'Current injuries/roles, sportsbook quotes, full route counts, player XY tracking and live pregame timestamps are NOT acquired by this pack.',
           'Preserve current FAMILY combined/five-band workload baselines and failed experiments. New code is additive.',
           'Source hashes, source URLs, column names and coverage are retained. Missing observations stay UNKNOWN.',
           'Next tasks: implement an inspectable opportunity decomposition; challenge data gaps and leakage before any live predictions.',
           'Ask what changes opportunity (team plays, routes, target share, role), efficiency (catch/YAC, pressure, coverage), and price independently. Avoid arbitrary giant stat projections.']
    (out/'DATA_BRIEF.md').write_text('\n\n'.join(brief)+'\n')
    return summary,report


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--raw-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();s,r=build(a.raw_dir,a.output)
    print(json.dumps({'player_stat_rows':s['player_stat_rows'],'participation_rows':sum(p['rows'] for p in s['participation']),
                      'team_cards':s['team_cards'],'train_cases':r['train_count'],'diagnostic_cases':r['test_count'],
                      'baseline_mae':r['baseline_mae_yards'],'candidate_mae':r['candidate_mae_yards']}))
