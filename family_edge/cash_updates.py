"""FL322: snapshot/claim/deposit revisions. No bank access or money control."""
import copy
from pathlib import Path
from .domain import digest,moment
from .shay_weekly import assess,cents
from .exact_market_replay import read_seal,write_once

KINDS={'ACCOUNT':'accounts','INCOME_CLAIM':'income_claims','DEPOSIT':'transactions'}
FIELDS={'ACCOUNT':{'id','source_id','status','liquid','balance_cents','balance_at'},
        'INCOME_CLAIM':{'id','source_id','status','amount_cents','due_at','economic_key','settlement'},
        'DEPOSIT':{'id','source_id','status','account_id','amount_cents','external_ref','posted_at','settled','income_key','economic_receipt_key'}}


def update(intake,revision):
    out=copy.deepcopy(intake);p=out['packet'];kind=revision['kind'];section=KINDS[kind]
    row=copy.deepcopy(revision['row']);s=copy.deepcopy(revision['source'])
    if set(row)!=FIELDS[kind]:raise ValueError('Complete typed cash row required')
    if not isinstance(row['id'],str) or not row['id'].strip():raise ValueError('Row ID required')
    old=next((x for x in p[section] if x['id']==row['id']),None)
    if revision['expected_row_sha256']!=(digest(old) if old is not None else None):raise ValueError('Stale revision; reload latest row')
    if revision['operation']!=('REPLACE' if old is not None else 'ADD'):raise ValueError('Explicit add/replace required')
    if moment(revision['as_of'])<moment(p['as_of']):raise ValueError('Review cannot move backward')
    p['as_of']=revision['as_of']
    if s['id'] in {x['id'] for x in p['sources']} or row['source_id']!=s['id']:raise ValueError('New matching source identity required')
    if s['observed_at'] is None or moment(s['observed_at'])>moment(p['as_of']):raise ValueError('Dated available source required')
    if kind=='ACCOUNT':
        if row['balance_at'] is not None:
            if moment(row['balance_at'])>moment(s['observed_at']):raise ValueError('Balance exceeds source observation')
            if old and old['balance_at'] and moment(row['balance_at'])<moment(old['balance_at']):raise ValueError('Snapshot cannot move backward')
        if old and row['liquid']!=old['liquid']:raise ValueError('Liquidity reclassification requires separate reconciliation')
    if kind=='INCOME_CLAIM':
        if not row['economic_key']:raise ValueError('Income identity required')
        if old and row['economic_key']!=old['economic_key']:raise ValueError('Cannot rename an income identity')
        if row['due_at'] is not None:moment(row['due_at'])
    if kind=='DEPOSIT':
        cents(row['amount_cents'])
        if row['amount_cents']==0:raise ValueError('Positive deposit required')
        if row['settled'] and row['status']!='VERIFIED':raise ValueError('Received posting requires verified source attestation')
        if row['posted_at'] is not None and moment(row['posted_at'])>moment(s['observed_at']):raise ValueError('Posting exceeds source observation')
        if not isinstance(row['economic_receipt_key'],str) or not row['economic_receipt_key'].strip():raise ValueError('Economic receipt identity required')
        if row['income_key'] not in {x['economic_key'] for x in p['income_claims']}:raise ValueError('Deposit needs existing income identity')
        for x in p['transactions']:
            if x['id']!=row['id'] and x.get('economic_receipt_key')==row['economic_receipt_key']:raise ValueError('Duplicate economic receipt')
        if old:
            for k in ['account_id','external_ref','income_key','economic_receipt_key']:
                if old.get(k)!=row[k]:raise ValueError('Receipt identity cannot be renamed')
            if old['settled'] and not row['settled']:raise ValueError('Use a separately reconciled reversal, not an unsettled rewrite')
    p['sources'].append(s)
    p[section]=[row if x['id']==row['id'] else x for x in p[section]] if old else p[section]+[row]
    finance=assess(p)
    claim_only=kind=='INCOME_CLAIM'
    return {'intake':out,'kind':kind,'old_row':old,'new_row':row,'before_sha256':digest(intake),'after_sha256':digest(out),
            'cash_result':finance,'income_claim_only':claim_only,'claim_added_to_cash_cents':0,
            'receipt_rule':'Only verified settled postings after an eligible snapshot affect cash; earlier postings are already reflected',
            'balance_inventory_completion_changed':False,'external_actions':0,'operational_release':False}


def record(root,run_id,intake,revision):
    if not run_id or not run_id.replace('_','').isalnum():raise ValueError('Simple run identity required')
    p=Path(root)/run_id;i={'intake':intake,'revision':revision};r=update(intake,revision)
    if p.exists():
        if read_seal(p/'INPUT.json')['body']!=i:raise ValueError('Run immutable; use new ID')
        if read_seal(p/'RESULT.json')['body']!=r:raise ValueError('Replay differs')
        return r
    write_once(p/'INPUT.json',i);write_once(p/'RESULT.json',r);return r


def status(intake):
    p=intake['packet'];r=assess(p)
    return {'as_of':p['as_of'],'available_cash_cents':r['verified_attested_liquid_cash_cents'],
            'income_claims':[{'id':x['id'],'amount_cents':x['amount_cents'],'due_at':x['due_at'],'reported_status':x['settlement'],'included_in_cash':False} for x in p['income_claims']],
            'deposits':[{'id':x['id'],'settled':x['settled'],'status':x['status'],'account_id':x['account_id'],'posted_at':x['posted_at']} for x in p['transactions'] if x.get('economic_receipt_key')],
            'decision':r['decision'],'independent_review':'PENDING','external_actions':0}
