"""FL306: pin source context to model requirements and reject reused forecasts."""
from .domain import digest,moment
from .oracle_nfl_short import PROTOCOL,implementation_pin
from .role_model_gate import model_preflight

def existing_model_requirements(role_context):
 rows=[]
 for event in role_context['events']:
  reports={t:[{'name':c['participant'],'reported_status':c['reported_status']} for c in event['claims'] if c['team_id']==t and c['reported_status']!='CONFLICTING'] for t in event['team_ids']}
  p=model_preflight(event['depths'],reports,event['status_disagreements'],PROTOCOL['forecast_scope'],False,None)
  rows.append({'event_id':event['event_id'],'availability_context_sha256':event['availability_context_sha256'],'model_implementation_pin':implementation_pin(),'model_scope':PROTOCOL['forecast_scope'],'eligibility':p,'forecast_invoked':False})
 return {'events':rows,'fresh_forecasts':0,'validated_improvements':0}

def bind_new_forecast(forecast,event,as_of):
 # This verifies identity/chronology only; neither a self-attested model capability
 # nor matching hashes establishes scientific validity or release.
 if forecast.get('event_id')!=event['event_id'] or forecast.get('availability_context_sha256')!=event['availability_context_sha256']:raise ValueError('Changed event availability requires new forecast')
 issued=moment(forecast['issued_at']);now=moment(as_of);start=moment(event['starts_at'])
 latest=max(moment(s['captured_at']) for s in event['sources'].values())
 if not latest<=issued<=now or (start-issued).total_seconds()<3600:raise ValueError('Fresh source-bound pre-cutoff forecast required')
 if forecast.get('model_implementation_pin')!=implementation_pin():raise ValueError('Model implementation changed')
 return {'identity_and_chronology_match':True,'forecast_sha256':digest(forecast),'predictive_validity_established':False,'independent_release':False}
