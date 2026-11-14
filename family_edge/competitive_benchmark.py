"""FAST LIGHT33: append-only comparable forecast intake, never a wager engine.
Custody assertions do not prove publication, model validity, or independence.
"""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,hashlib,math
from .availability_guard import moment,_bytes,digest
from .exact_market_replay import write_once,read_seal

PARTICIPANTS=('FAMILY','GROK','GEMINI')

def exact(obj,keys,name):
    if type(obj) is not dict or set(obj)!=set(keys):raise ValueError(name+' exact schema required')

def named(value):
    if type(value) is not str or not value.strip():raise ValueError('Nonempty label required')

def refs(values,root,by):
    if type(values) is not list:raise ValueError('Source list required')
    seen=set()
    for r in values:
        exact(r,['path','sha256','published_at','captured_at'],'source')
        if r['path'] in seen:raise ValueError('Duplicate source reference')
        seen.add(r['path']);_bytes(root,r['path'],r['sha256'])
        if not moment(r['published_at'])<=moment(r['captured_at'])<=by:raise ValueError('Evidence chronology invalid')

class CompetitiveBenchmark:
    def __init__(self,protocol_path,cohort_path,records_root,evidence_root):
        self.protocol_path=Path(protocol_path);self.cohort_path=Path(cohort_path)
        self.protocol=json.loads(self.protocol_path.read_text());self.cohort=json.loads(self.cohort_path.read_text())
        self.protocol_hash=hashlib.sha256(self.protocol_path.read_bytes()).hexdigest();self.cohort_hash=hashlib.sha256(self.cohort_path.read_bytes()).hexdigest()
        if self.protocol.get('event_cutoff_minutes')!=60 or set(self.protocol.get('participants',[]))!=set(PARTICIPANTS):raise ValueError('Frozen60minute three-participant protocol required')
        events=self.cohort.get('events')
        if type(events) is not list or len(events)!=14:raise ValueError('Exactly14 frozen NFL events required')
        self.events={}
        if self.cohort.get('league')!='NFL':raise ValueError('NFL partition required')
        for e in events:
            named(e['event_id']);moment(e['starts_at'])
            if e['event_id'] in self.events:raise ValueError('Duplicate cohort identity')
            if e.get('draw_label')!=0 or type(e.get('draw_label')) is not int or e.get('target')!='HOME_TEAM_WINS_FULL_GAME_INCLUDING_OVERTIME':raise ValueError('Exact home-win binary research target required')
            self.events[e['event_id']]=e
        self.root=Path(records_root);self.evidence_root=Path(evidence_root)
    def inspect(self,entry,received_at):
        exact(entry,['participant','protocol_hash','cohort_hash','rows'],'entry')
        if entry['participant'] not in PARTICIPANTS:raise ValueError('Unknown participant')
        if entry['protocol_hash']!=self.protocol_hash or entry['cohort_hash']!=self.cohort_hash:raise ValueError('Frozen protocol/cohort conflict')
        received=moment(received_at);rows=entry['rows'];seen=set()
        if type(rows) is not list or len(rows)!=14:raise ValueError('All14 rows required, including explicit abstentions')
        for r in rows:
            exact(r,['event_id','status','probability','issued_at','source_refs','reason','model_id'],'row')
            eid=r['event_id']
            if eid not in self.events or eid in seen:raise ValueError('Unknown or duplicate event')
            seen.add(eid);issued=moment(r['issued_at']);cutoff=moment(self.events[eid]['starts_at'])-timedelta(minutes=60)
            if not issued<=received<=cutoff:raise ValueError('Issue/receipt/cutoff chronology invalid')
            named(r['reason']);named(r['model_id']);refs(r['source_refs'],self.evidence_root,issued)
            if r['status']=='FORECAST':
                p=r['probability']
                if type(p) not in (int,float) or not math.isfinite(p) or not 0<p<1:raise ValueError('Strict finite probability in(0,1) required')
                if not r['source_refs']:raise ValueError('Forecast evidence required')
            elif r['status']=='ABSTAIN':
                if r['probability'] is not None:raise ValueError('Abstention probability must be null')
            else:raise ValueError('FORECAST or ABSTAIN required')
        return {'participant':entry['participant'],'forecasts':sum(r['status']=='FORECAST' for r in rows),'abstentions':sum(r['status']=='ABSTAIN' for r in rows),'total':14,'custody_checks':'ARCHIVED_METADATA_ONLY_NOT_ADMISSION;LIVE_ADMISSION_REQUIRES_INTERNAL_CAPTURE','release':False}
    def _capture_check(self,entry,received_at,recorded_at):
        received=moment(received_at);recorded=moment(recorded_at)
        if received>recorded:raise ValueError('Claimed receipt cannot follow actual intake capture')
        for row in entry['rows']:
            cutoff=moment(self.events[row['event_id']]['starts_at'])-timedelta(minutes=60)
            if not moment(row['issued_at'])<=received<=recorded<=cutoff:
                raise ValueError('Actual intake capture after event cutoff or before issue/receipt')
    def submit(self,entry,received_at):
        recorded_at=datetime.now(timezone.utc).isoformat()
        check=self.inspect(entry,received_at);self._capture_check(entry,received_at,recorded_at)
        body={'entry':entry,'received_at':received_at,'intake_summary':check,'recorded_at':recorded_at,'source_independence':'LOCAL_CLOCK_AND_CALLER_CUSTODY_NOT_EXTERNAL_AUTHENTICATION','release':False}
        return write_once(self.root/(entry['participant']+'.entry.json'),body)
    def loaded(self):
        result={}
        for participant in PARTICIPANTS:
            path=self.root/(participant+'.entry.json')
            if path.exists():
                b=read_seal(path)['body'];self.inspect(b['entry'],b['received_at'])
                self._capture_check(b['entry'],b['received_at'],b['recorded_at'])
                if b['entry']['participant']!=participant:raise ValueError('Stored participant mismatch')
                result[participant]=b['entry']
        return result
    def score(self,outcomes=None,assessed_at=None):
        entries=self.loaded();lookup={p:{r['event_id']:r for r in e['rows']} for p,e in entries.items()}
        labels={};at=moment(assessed_at or datetime.now(timezone.utc).isoformat())
        if outcomes is not None:
            if type(outcomes) is not list:raise ValueError('Outcome list required')
            for o in outcomes:
                exact(o,['event_id','home_win','settled_at','source_refs'],'outcome')
                eid=o['event_id']
                if eid not in self.events or eid in labels:raise ValueError('Unknown or duplicate outcome')
                if type(o['home_win']) is not int or o['home_win'] not in (0,1):raise ValueError('Binary integer outcome required')
                settled=moment(o['settled_at'])
                if not moment(self.events[eid]['starts_at'])<=settled<=at:raise ValueError('Outcome chronology invalid')
                if not o['source_refs']:raise ValueError('Outcome evidence required')
                refs(o['source_refs'],self.evidence_root,at)
                if any(moment(s['published_at'])<settled for s in o['source_refs']):raise ValueError('Outcome source predates settlement')
                labels[eid]=o['home_win']
        matched=[]
        if set(entries)==set(PARTICIPANTS):
            matched=sorted(eid for eid in self.events if eid in labels and all(lookup[p][eid]['status']=='FORECAST' for p in PARTICIPANTS))
        def metric(p):
            if not matched:return {'n':0,'brier':None,'log_loss':None}
            pairs=[(lookup[p][eid]['probability'],labels[eid]) for eid in matched]
            return {'n':len(pairs),'brier':sum((p-y)**2 for p,y in pairs)/len(pairs),'log_loss':-sum(y*math.log(p)+(1-y)*math.log(1-p) for p,y in pairs)/len(pairs)}
        return {'protocol_hash':self.protocol_hash,'cohort_hash':self.cohort_hash,'cohort_size':14,
                'participants':{p:({'status':'RECEIVED','forecast_count':sum(r['status']=='FORECAST' for r in lookup[p].values()),'abstention_count':sum(r['status']=='ABSTAIN' for r in lookup[p].values()),'forecast_coverage':sum(r['status']=='FORECAST' for r in lookup[p].values())/14,'paired_metrics':metric(p)} if p in entries else {'status':'NOT_RECEIVED','forecast_count':None,'abstention_count':None,'forecast_coverage':None,'paired_metrics':{'n':0,'brier':None,'log_loss':None}}) for p in PARTICIPANTS},
                'matched_game_ids':matched,'matched_games':len(matched),'outcomes_received':len(labels),
                'neutral_0_5_paired_brier':0.25 if matched else None,'market_baseline':None,
                'overall_winner':None,'winner_reason':'No superiority claim from14 events; independent adjudication and later preregistered confirmation remain required.',
                'outcome_custody':'LOCAL_SOURCE_ASSERTIONS_NOT_INDEPENDENT_AUTHENTICATION','intake_capture':'INTERNAL_LOCAL_CLOCK_ENFORCED;NOT_TRUSTED_EXTERNAL_TIMESTAMP','release':False,'financial_actions':0}
