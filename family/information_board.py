"""Source-labelled information board. It never fabricates a FAMILY forecast."""
import argparse,datetime as dt,json,math
from pathlib import Path
from family_edge.provisional_market_reference import implied

def grade_market(row):
    if row.get('family_probability') is not None or row.get('family_edge') is not None:
        raise ValueError('This external-reference board cannot relabel FAMILY probabilities')
    p=row.get('external_espn_win_probability')
    price=implied(row['favorite_moneyline'])
    if p is None:
        market=row['market_no_vig_win_probability']
        if not isinstance(market,(int,float)) or not math.isfinite(market) or not 0<=market<=1:
            raise ValueError('Invalid market probability')
        return {'grade':'C','color':'YELLOW','percentage':market,'percentage_source':'MARKET_NO_VIG',
                'price_break_even':price,'external_price_gap_pp':None,'action':'WATCH; no independent team forecast'}
    if not isinstance(p,(int,float)) or not math.isfinite(p) or not 0<=p<=1:
        raise ValueError('Invalid external probability')
    gap=p-price
    grade='D' if gap<0 else 'B+' if gap>=.02 else 'B' if gap>=.01 else 'C+'
    return {'grade':grade,'color':'RED' if gap<0 else 'YELLOW','percentage':p,
            'percentage_source':'EXTERNAL_ESPN','price_break_even':price,'external_price_gap_pp':100*gap,
            'action':'PASS AT CAPTURED ML PRICE' if gap<0 else 'WATCH; external estimate only'}

def build(root):
    root=Path(root)
    vault=json.loads((root/'vault/GOLD_VAULT_12_MARKET_REFERENCES.json').read_text())
    extras=json.loads((root/'vault/TONIGHT_CFB_2_PLUS_THURSDAY_NFL.json').read_text())
    if len(vault)!=12 or len({r['event_id'] for r in vault})!=12:
        raise ValueError('Require 12 distinct preserved vault events')
    rows=[dict(r,assessment=grade_market(r)) for r in vault]
    football=[dict(r,assessment=grade_market(r)) for r in extras]
    return {'created_at':dt.datetime.now(dt.timezone.utc).isoformat(),'sports':['CFB','NFL','NBA','NHL'],
            'gold_vault':rows,'tonight_and_next_football':football,
            'player_quote_checks':json.loads((root/'props/QUOTE_CHECKS.json').read_text()),
            'Bam_recent_counterevidence':json.loads((root/'BAM_RECENT_COUNTEREVIDENCE.json').read_text()),
            'Roman_Gagliano':json.loads((root/'roman/WORKING_PROP_BOARD.json').read_text()) if (root/'roman/WORKING_PROP_BOARD.json').exists() else None,
            'grade_policy':json.loads((root/'GRADE_POLICY.json').read_text()),
            'forecast_scope':'Seven unchanged FAMILY player estimates only; no FAMILY team forecasts',
            'Diamond':None,'green_promotions':0,'release':'HOLD',
            'limitations':['Moneyline win estimates do not estimate spread-cover or total probability',
                           'External estimates and no-vig references never become FAMILY confidence',
                           'Book update clocks and user-account quote availability unknown',
                           'Model/role transport remains uncertain; grades are editorial watch/pass assessments']}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True);a=parser.parse_args()
    board=build(a.root);out=Path(a.root)/'INFORMATION_BOARD.json'
    out.write_text(json.dumps(board,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'vault_rows':len(board['gold_vault']),'football_rows':len(board['tonight_and_next_football']),
                      'green_promotions':board['green_promotions'],'Diamond':board['Diamond']}))
if __name__=='__main__':main()
