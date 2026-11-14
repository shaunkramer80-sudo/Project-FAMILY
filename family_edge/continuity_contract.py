"""Resolve current startup contracts without rewriting archived profile receipts."""
import copy
import json
import re
from pathlib import Path

HANDOFF_ID = 'libfile_46c019745fa881919acf2c89566146ea'

def current_design(path=None):
    p = Path(path) if path else Path(__file__).with_name('current_design_v2.json')
    d = json.loads(p.read_text())
    if d.get('mission') != 'PROJECT_DIAMOND_COA_V2_DESIGN_LOCK' or d.get('status') != 'DESIGN_APPROVED' or d.get('visual_design') != 'LOCKED_V2':
        raise ValueError('Approved current design registry required')
    if not re.fullmatch(r'[0-9a-f]{64}', d.get('reference', {}).get('sha256', '')):
        raise ValueError('Exact master hash required')
    if d.get('gold_vault', {}).get('count') != 12 or d.get('platinum_picks', {}).get('count') != 3 or d.get('player_prop_board', {}).get('player_count') != 20 or d.get('parlay_builder', {}).get('leg_counts') != [5,6,7,8,9,10]:
        raise ValueError('Current approved layout differs')
    return d

def apply_current_contract(profile, design_path=None):
    p = copy.deepcopy(profile)
    d = current_design(design_path)
    doc = p['document_contract']
    prior = doc.setdefault('prior_reference_records', {})
    prior.setdefault('pre_continuity_active_reference', copy.deepcopy(doc['local_registered_reference']))
    doc['local_registered_reference'] = {
        'version': d['version'], 'reference_library_file_id': d['reference']['library_file_id'],
        'sha256': d['reference']['sha256'], 'registry_library_file_id': 'libfile_bfa47ccfa41481918a554ad60612040b',
        'file': None, 'asset_status': 'RETRIEVE_AND_VERIFY_EXACT_MASTER_BEFORE_RENDERING',
        'layout': {'diamond':1,'gold_vault':12,'platinum':3,'unique_player_rows':20,
                   'tiers':['SILVER','GOLD','PLATINUM'],'parlay_panels':[5,6,7,8,9,10]},
        'renderer_status': 'NOT_CERTIFIED_BY_STARTUP_LOAD'}
    doc['canonical_master_note'] = {'library_file_id':d['reference']['library_file_id'], 'status':'CURRENT_V2; originals retained'}
    doc['current_v2_contract'] = d
    doc['summary'] = ('Use SHAUN on documents. In chat rotate naturally among Shaun, Kramer and SHOTIME. Readable iPhone-width full portrait pages, clear headings, compact spacing and meaningful bold graphics. '
        'Preserve approved COA V2: 1 Diamond,12 Gold,3 Platinum,20 unique three-tier player rows with data-driven projection markers;5/6/7/8/9/10-leg panels,10=MOONSHOT. '
        'Retrieve and hash-check master '+d['reference']['library_file_id']+' SHA256 '+d['reference']['sha256']+'. '
        'Do not use archived V1 as active output. Preserve Soul Tree lock. Current handoff supplies later approvals and changes.')
    p['profile']['preferred_address'] = 'SHOTIME'
    p['profile']['chat_addresses'] = ['Shaun', 'Kramer', 'SHOTIME']
    p['profile']['document_name'] = 'SHAUN'
    rule = ('For each newly receiving FAMILY session, read the latest Library version of FAMILY_MODE_HANDOFF_START_HERE.md ('+HANDOFF_ID+'), '
            'then load the actual checkpoint and organization/design registries it names. Treat saved memory and old starters as historical when they conflict. '
            'Record retrieved source versions; do not claim remote chat delivery or account setting changes from a local receipt.')
    if rule not in p['working_rules']:
        p['working_rules'].append(rule)
    p['version'] = 'FAMILY_CONTINUITY_REPAIR_01'
    return p
