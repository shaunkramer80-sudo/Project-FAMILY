"""COA presentation rules: maximum capacities, explicit watch states, no invented edge."""
from math import isfinite
from .availability_guard import assert_sheet_publishable

REQUIREMENTS_VERSION='COA_PRESENTATION_B33_V1'
def alternatives(row):
 """Three research-line alternatives, same frozen model probability mass.

 Over/under lean chooses the more probable modeled side. This does not prove
 value or convert a research threshold into an available sportsbook contract.
 """
 if len(row['thresholds'])!=3:raise ValueError('Exactly three thresholds per player')
 output=[]
 for t in row['thresholds']:
  f=t['forecast'];over=float(f['estimated_win_probability']);push=float(f.get('estimated_push_probability',0));under=1-over-push
  if not all(isfinite(x) and 0<=x<=1 for x in [over,push,under]):raise ValueError('Invalid probability mass')
  side='over' if over>=under else 'under'
  output.append(dict(line=t['line'],side=side,estimated_win_probability=over if side=='over' else under,over_estimate=over,under_estimate=under,push_estimate=push,status='WATCH',line_type='RESEARCH_THRESHOLD_NOT_VERIFIED_BOOK_QUOTE',calibrated=False,appearance_confirmed=False,expected_minutes_verified=False,source_forecast_seal=f.get('seal_hash')))
 return output

def validate_sheet(sheet, *, as_of=None, evidence_root=None):
 explicit_off_day=(set(sheet)=={'locks','gems','player_props','football_daily'} and all(sheet[k]==[] for k in ('locks','gems','player_props')) and sheet['football_daily']=={'status':'NO_GAMES'})
 if explicit_off_day:
  return dict(exact_counts=False,capacity_only=True,distinct_players=0,alternatives=0,daily_football=True,college_player_props=False,no_forced_bets=True,readiness='EMPTY_INFORMATION_ONLY',publishable_recommendations=False,injury_gate_status='HOLD')
 assert_sheet_publishable(sheet, as_of, evidence_root)
 for name,count in [('locks',10),('gems',10),('player_props',20)]:
  if len(sheet[name])>count:raise ValueError(f'{name} exceeds capacity {count}')
 if len({r['player'] for r in sheet['player_props']})!=len(sheet['player_props']):raise ValueError('Duplicate players')
 for r in sheet['player_props']:
  if r['league']=='CFB':raise ValueError('College player props excluded')
  if len(r['alternatives'])!=3:raise ValueError('Three alternatives required')
  for a in r['alternatives']:
   if abs(a['over_estimate']+a['under_estimate']+a['push_estimate']-1)>1e-9:raise ValueError('Probability mass changed')
 if not sheet.get('football_daily'):raise ValueError('Daily football module required even on off-days')
 if any(r['status'] not in ('WATCH','PENDING','VERIFIED_PLAY') for key in ('locks','gems','player_props') for r in sheet[key]):raise ValueError('Explicit readiness status required')
 # A label alone cannot confer evidence readiness or approval.
 for key in ('locks','gems','player_props'):
  for r in sheet[key]:
   if r['status']=='VERIFIED_PLAY':raise ValueError('Automatic VERIFIED_PLAY unsupported; use release review')
 return dict(exact_counts=False,capacity_only=True,distinct_players=len(sheet['player_props']),alternatives=sum(len(r['alternatives']) for r in sheet['player_props']),daily_football=True,college_player_props=False,no_forced_bets=True)

# FL03 is an additive structured-output interface. Legacy historical schemas and
# their counts remain untouched; callers opt into the new version explicitly.
def validate_output_contract(board, manifest, evidence_root, **options):
 from .coa_contract import validate_board
 return validate_board(board, manifest, evidence_root, **options)

def render_output_contract(board, manifest, evidence_root, reference, registry, output, **options):
 from .coa_renderer import render
 return render(board, manifest, evidence_root, reference, registry, output, **options)
