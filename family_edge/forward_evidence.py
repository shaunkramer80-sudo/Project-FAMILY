"""FL329.4: source-bound research-input checks, never a release authority.
A valid local extraction is not independent proof of the publisher's claim.
"""
import json, math
from datetime import timedelta
from .availability_guard import moment, _bytes, assess_availability

REQUIRED=('features','current_strength','validation')

def evaluate(row, as_of, root):
    reasons=[]; artifacts={}; now=moment(as_of); start=moment(row['starts_at'])
    event=row.get('game_id'); league=row.get('league')
    if not isinstance(event,str) or not event:raise ValueError('Game identity required')
    if league!='NFL':reasons.append('NFL_ONLY_PARTITION')
    cutoff=start-timedelta(minutes=60)
    if now>=cutoff:reasons.append('CUTOFF_PASSED')
    refs=row.get('evidence',{})
    if not isinstance(refs,dict):refs={};reasons.append('EVIDENCE_MAPPING_REQUIRED')
    for kind in REQUIRED:
        ref=refs.get(kind)
        if not isinstance(ref,dict):reasons.append(kind.upper()+'_ARTIFACT_MISSING');continue
        try:
            doc=json.loads(_bytes(root,ref.get('path'),ref.get('sha256')))
            if not isinstance(doc,dict):raise ValueError('Object required')
            if doc.get('schema')!='FAMILY_FORWARD_EXTRACTION_01' or doc.get('kind')!=kind:raise ValueError('Wrong artifact schema')
            if doc.get('event_id')!=event or doc.get('league')!=league:raise ValueError('Wrong event or league')
            captured=moment(doc['captured_at']); observed=moment(doc['observed_at']);expires=moment(doc['expires_at'])
            if not observed<=captured<=now<expires or captured>=cutoff:raise ValueError('Stale, future or post-cutoff input')
            if now-observed>timedelta(minutes=60):raise ValueError('Input older than60minutes')
            # Bind actual retained source bytes, not only a caller VERIFIED label.
            src=doc['source'];raw=_bytes(root,src['path'],src['sha256'])
            text=raw.decode('utf-8');quote=doc['supporting_excerpt']
            if not isinstance(quote,str) or len(quote.strip())<12 or quote not in text:raise ValueError('Unsupported extraction')
            values=doc['values']
            if not isinstance(values,dict) or not values:raise ValueError('Values absent')
            if kind=='features':
                if not isinstance(row.get('forecast_recipe_id'),str) or not row['forecast_recipe_id'] or values.get('feature_recipe_id')!=row['forecast_recipe_id']:raise ValueError('Recipe missing or mismatched')
                if not isinstance(values.get('inputs'),dict) or not values['inputs']:raise ValueError('Inputs missing')
                if any(type(x) not in (int,float) or not math.isfinite(x) for x in values['inputs'].values()):raise ValueError('Finite numeric inputs required')
            elif kind=='current_strength':
                if values.get('team_ids')!=row.get('team_ids') or len(set(values['team_ids']))!=2:raise ValueError('Two team strengths required')
                if not isinstance(values.get('recipe_id'),str) or not values['recipe_id']:raise ValueError('Strength recipe missing')
                ratings=values.get('ratings')
                if not isinstance(ratings,dict) or set(ratings)!=set(row['team_ids']) or any(type(x) not in (int,float) or not math.isfinite(x) for x in ratings.values()):raise ValueError('Finite strength values required for both teams')
            else:
                if values.get('forecast_recipe_id')!=row.get('forecast_recipe_id'):raise ValueError('Validation recipe mismatch')
                if values.get('lane')!='INDEPENDENT_FORWARD_TEST' or values.get('status')!='VALIDATED':raise ValueError('Research not confirmation')
                # Extracted claims still need existing independent review/release controls.
                if type(values.get('cohort_n')) is not int or values['cohort_n']<=0:raise ValueError('Validation cohort absent')
            artifacts[kind]={'path':ref['path'],'sha256':ref['sha256'],'source_sha256':src['sha256'],'status':'SOURCE_BOUND_EXTRACTION_ONLY'}
        except (ValueError,TypeError,KeyError,UnicodeError,OSError):reasons.append(kind.upper()+'_ARTIFACT_INVALID')
    availability=assess_availability(row,as_of,root)
    if availability['status']!='PASS_AVAILABILITY_ONLY':reasons.append('AVAILABILITY_HOLD')
    # No local string or JSON claim can confer BILL/NOAH/FORTRESS authority.
    return {'event_id':event,'as_of':as_of,'cutoff':cutoff.isoformat(),'input_status':'SOURCE_BOUND_INPUTS_PRESENT' if not reasons else 'HOLD',
            'reasons':reasons,'artifacts':artifacts,'availability':availability,'independent_review':'REQUIRED_NOT_GRANTED_HERE',
            'prediction':None,'release':False,'external_actions':0}
